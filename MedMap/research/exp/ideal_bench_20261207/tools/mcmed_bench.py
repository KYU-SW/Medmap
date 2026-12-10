"""MC-MED 실제 관측 숨김 벤치(트랙 A 판단 검증 · B 질문 선택 · C 실제 순서 비교군). 제한 자료 — safe_run 으로만 실행.

판정 엔진 = 범주형 나이브 베이즈(STATS 분할 실제 관측 통계, 라플라스 1) — 모든 방법이 같은 엔진·같은 응답 확률(실제 통계, 임의 확률 없음).
  초기 입력: 트리아지 범주 9개(나이·성별·HR·RR·SpO2·체온·SBP·중증도·CC). 질문 = 그 방문에서 실제 결과가 있는 검사(상위 40 중).
  응답 = 실제 첫 결과 범주(L/N/H/A). P(응답|진단) = STATS 에서 '그 검사를 한 방문' 조건부 빈도.
모의 판단 H(모의 — 실제 의료진 판단 아님): CSN 해시 50% CORRECT(ED 진단군) / WRONG = 트리아지만의 사후확률 최고 오답.
s = log P(최선 대안) − log P(H). 문턱 = DEV_R CORRECT 10% 반박. 질문 예산 3. 사례 = 결과 있는 검사 ≥4 방문.
방법: RANDOM · ORDER_REAL(실제 결과 확인 순서 — 의료진 실제 경로, Track C) · IG_ALL · IG_HALT · DISC · MEDMAP_R(BASE-15 점수의 범주형 일반화,
      '설명 안 되는 근거' 단계 없음) · MEDMAP_NOHYP · HBIN(H 이진 정보이득) · LOOK2(HBIN 2단계 정확 기대값, 1단계 상위 10) ·
      LEARN_LIN/LEARN_GBM(LTRAIN 실제 응답으로 학습) · ORACLE1(실제 답·정답 방향 탐욕 상한, 참고)
출력: 사례별 = local_protected/mcmed/pred_*.jsonl · 집계 = outputs/mcmed/score.json · docs/MCMED_TABLES.md
"""
from __future__ import annotations

import hashlib
import json
import math
import pickle
import random
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected" / "mcmed"
OUT = HERE / "outputs" / "mcmed"
FEATS = ["f_age", "f_sex", "f_hr", "f_rr", "f_o2", "f_temp", "f_sbp", "f_acu", "f_cc"]
ANS = ["L", "N", "H", "A"]
QMAX = 3
SEED = 20261207
POLS = ["RANDOM", "ORDER_REAL", "IG_ALL", "IG_HALT", "DISC", "MEDMAP_R", "MEDMAP_NOHYP", "HBIN", "LOOK2", "LEARN_LIN", "LEARN_GBM", "ORACLE1"]
LFEATS = ["pa_h_ent", "tv_h_alt1", "ig_all", "ig_halt", "hbin", "medmap", "p_h", "s_now", "q", "n_left", "p_abn_h", "p_abn_alt1"]


def hk(x, salt):
    return int(hashlib.sha256(f"{salt}|{x}".encode()).hexdigest()[:8], 16)


class Engine:
    def __init__(self, cases, answers, vocab):
        self.dx = vocab["dx"]
        self.lab = vocab["lab"]
        self.di = {d: i for i, d in enumerate(self.dx)}
        self.li = {l: i for i, l in enumerate(self.lab)}
        st = cases.filter(pl.col("split") == "STATS")
        nd = len(self.dx)
        cnt = np.ones(nd)
        for d, c in st.group_by("dx3").len().iter_rows():
            cnt[self.di[d]] += c
        self.logprior = np.log(cnt / cnt.sum())
        self.flog = {}
        for f in FEATS:
            vals = sorted(set(cases[f].to_list()))
            m = np.ones((len(vals), nd))
            vi = {v: i for i, v in enumerate(vals)}
            for d, v, c in st.group_by(["dx3", f]).len().iter_rows():
                m[vi[v], self.di[d]] += c
            m = m / m.sum(0, keepdims=True)
            self.flog[f] = (vi, np.log(m))
        a = answers.join(st.select(["CSN", "dx3"]), on="CSN")
        L = np.ones((len(self.lab), len(ANS), nd))
        for lab, ans, d, c in a.group_by(["Component_name", "ans", "dx3"]).len().iter_rows():
            L[self.li[lab], ANS.index(ans), self.di[d]] += c
        self.P = L / L.sum(1, keepdims=True)           # P(응답 | 진단, 검사 시행)
        self.logP = np.log(self.P)

    def init_logp(self, row):
        lp = self.logprior.copy()
        for f in FEATS:
            vi, lm = self.flog[f]
            if row[f] in vi:
                lp = lp + lm[vi[row[f]]]
        return lp

    @staticmethod
    def norm(lp):
        p = np.exp(lp - lp.max())
        return p / p.sum()

    def s_of(self, p, h):
        q = p.copy()
        q[h] = -1
        alt = int(np.argmax(q))
        return float(math.log(max(p[alt], 1e-300)) - math.log(max(p[h], 1e-300))), alt

    # 점수
    def pans(self, p, l):
        return self.P[l] @ p                       # (4,) 응답 확률

    def ig(self, p, cand, restrict=None):
        q = p.copy()
        if restrict is not None:
            m = np.zeros_like(q)
            m[restrict] = 1
            q = q * m
            q = q / q.sum()
        H0 = -(q[q > 0] * np.log2(q[q > 0])).sum()
        out = {}
        for l in cand:
            pa = self.P[l] @ q
            h = 0.0
            for a in range(4):
                if pa[a] <= 0:
                    continue
                c = q * self.P[l, a] / pa[a]
                c = c[c > 0]
                h += pa[a] * -(c * np.log2(c)).sum()
            out[l] = float(H0 - h)
        return out

    @staticmethod
    def hb(x):
        x = min(max(x, 1e-12), 1 - 1e-12)
        return -(x * math.log2(x) + (1 - x) * math.log2(1 - x))

    def hbin(self, p, cand, h):
        out = {}
        for l in cand:
            pa = self.P[l] @ p
            v = self.hb(p[h])
            for a in range(4):
                if pa[a] > 0:
                    v -= pa[a] * self.hb(p[h] * self.P[l, a, h] / pa[a])
            out[l] = float(v)
        return out

    def medmap(self, p, cand, h):
        order = [i for i in np.argsort(-p) if i != h][:3]
        w = np.array([p[i] for i in order])
        w = w / w.sum()
        out = {}
        for l in cand:
            ph = self.P[l, :, h]
            s = 0.0
            for wi, i in zip(w, order):
                pa = self.P[l, :, i]
                s += wi * float((0.5 * (ph + pa) * np.abs(np.log(ph / pa))).sum())
            out[l] = s
        return out

    def update(self, lp, l, a):
        return lp + self.logP[l, a]

    def look2(self, p, lp, cand, h, k1=10):
        hb1 = self.hbin(p, cand, h)
        top = sorted(cand, key=lambda l: (-round(hb1[l], 12), l))[:k1]
        out = {}
        for l in top:
            pa = self.P[l] @ p
            e = 0.0
            for a in range(4):
                if pa[a] <= 0:
                    continue
                lp1 = self.update(lp, l, a)
                p1 = self.norm(lp1)
                rest = [x for x in cand if x != l]
                if rest:
                    h2 = self.hbin(p1, rest, h)
                    e += pa[a] * (self.hb(p1[h]) - max(h2.values()))
                else:
                    e += pa[a] * self.hb(p1[h])
            out[l] = self.hb(p[h]) - e
        return out

    def lfeat(self, p, cand, h, q):
        s0, a1 = self.s_of(p, h)
        order = [i for i in np.argsort(-p) if i != h][:3]
        iga, igh, hbn, mm = self.ig(p, cand), self.ig(p, cand, restrict=[h] + order), self.hbin(p, cand, h), self.medmap(p, cand, h)
        X = []
        for l in cand:
            ph = self.P[l, :, h]
            X.append([float(-(ph * np.log2(ph)).sum()), float(0.5 * np.abs(ph - self.P[l, :, a1]).sum()), iga[l], igh[l], hbn[l], mm[l], p[h], s0, q,
                      len(cand), float(1 - ph[1]), float(1 - self.P[l, 1, a1])])
        return np.array(X)


def hyp(E, row, lp0):
    t = E.di[row["dx3"]]
    if hk(row["CSN"], "MCMED_HYP") % 2 == 0:
        return "CORRECT", t
    p = E.norm(lp0)
    p[t] = -1
    return "WRONG", int(np.argmax(p))


def run_case(E, row, labs, pol, models):
    """labs: {lab_index: (ans_index, rorder)} — 실제 결과가 있는 검사만."""
    lp = E.init_logp(row)
    kind, h = hyp(E, row, lp)
    truth = E.di[row["dx3"]]
    tdir = 1.0 if kind == "WRONG" else -1.0
    rnd = random.Random(SEED + hk(row["CSN"], "RND"))
    left = sorted(labs)
    s_tr, alt_tr, asked = [], [], []
    for q in range(QMAX + 1):
        p = E.norm(lp)
        s, alt = E.s_of(p, h)
        s_tr.append(round(s, 6))
        alt_tr.append(alt)
        if q == QMAX or not left:
            break
        tie = lambda d: max(d, key=lambda x: (round(d[x], 12), -x))
        if pol == "RANDOM":
            l = rnd.choice(left)
        elif pol == "ORDER_REAL":
            l = min(left, key=lambda x: (labs[x][1], E.lab[x]))
        elif pol == "IG_ALL":
            l = tie(E.ig(p, left))
        elif pol == "IG_HALT":
            order = [i for i in np.argsort(-p) if i != h][:3]
            l = tie(E.ig(p, left, restrict=[h] + order))
        elif pol == "DISC":
            l = tie({x: float(0.5 * np.abs(E.P[x, :, h] - E.P[x, :, alt]).sum()) for x in left})
        elif pol == "MEDMAP_R":
            l = tie(E.medmap(p, left, h))
        elif pol == "MEDMAP_NOHYP":
            l = tie(E.medmap(p, left, int(np.argmax(p))))
        elif pol == "HBIN":
            l = tie(E.hbin(p, left, h))
        elif pol == "LOOK2":
            l = tie(E.look2(p, lp, left, h))
        elif pol.startswith("LEARN_"):
            sc = models[pol].predict(E.lfeat(p, left, h, q))
            l = tie(dict(zip(left, [float(v) for v in sc])))
        elif pol == "ORACLE1":
            l = tie({x: tdir * (E.s_of(E.norm(E.update(lp, x, labs[x][0])), h)[0] - s) for x in left})
        else:
            raise ValueError(pol)
        lp = E.update(lp, l, labs[l][0])
        left.remove(l)
        asked.append(l)
    return {"kind": kind, "s": s_tr, "alt_is_truth": [int(a == truth) for a in alt_tr], "n_labs": len(labs)}


def load():
    cases = pl.read_parquet(LP / "cases.parquet")
    ans = pl.read_parquet(LP / "lab_answers.parquet")
    vocab = json.loads((LP / "vocab.json").read_text())
    return cases, ans, vocab


def labs_by_csn(E, ans, csns):
    out = {}
    a = ans.filter(pl.col("CSN").is_in(list(csns)))
    for csn, lab, an, ro in a.select(["CSN", "Component_name", "ans", "rorder"]).iter_rows():
        out.setdefault(csn, {})[E.li[lab]] = (ANS.index(an), ro)
    return out


def gen_learn(E, cases, ans, n_max=6000):
    lt = cases.filter(pl.col("split") == "LTRAIN")
    lb = labs_by_csn(E, ans, set(lt["CSN"].to_list()))
    rows = [r for r in lt.iter_rows(named=True) if len(lb.get(r["CSN"], {})) >= 4]
    rows = sorted(rows, key=lambda r: hk(r["CSN"], "LSAMP"))[:n_max]
    X, y, g = [], [], []
    for r in rows:
        labs = lb[r["CSN"]]
        lp = E.init_logp(r)
        kind, h = hyp(E, r, lp)
        tdir = 1.0 if kind == "WRONG" else -1.0
        rnd = random.Random(hk(r["CSN"], "BEH"))
        beh = ["IG_HALT", "RANDOM", "MEDMAP_R"][hk(r["CSN"], "BEHP") % 3]
        left = sorted(labs)
        for q in range(QMAX):
            p = E.norm(lp)
            s0, _ = E.s_of(p, h)
            Xi = E.lfeat(p, left, h, q)
            for x in left:
                y.append(tdir * (E.s_of(E.norm(E.update(lp, x, labs[x][0])), h)[0] - s0))
            X.append(Xi)
            g.append(len(left))
            if beh == "RANDOM":
                l = rnd.choice(left)
            elif beh == "IG_HALT":
                order = [i for i in np.argsort(-p) if i != h][:3]
                d = E.ig(p, left, restrict=[h] + order)
                l = max(d, key=lambda x: (round(d[x], 12), -x))
            else:
                d = E.medmap(p, left, h)
                l = max(d, key=lambda x: (round(d[x], 12), -x))
            lp = E.update(lp, l, labs[l][0])
            left.remove(l)
    return np.vstack(X), np.array(y), np.array(g), len(rows)


def train_models(E, cases, ans, rep):
    import lightgbm as lgb
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    t = time.time()
    X, y, g, n = gen_learn(E, cases, ans)
    rep["learn"] = {"cases": n, "rows": int(len(y)), "gen_sec": round(time.time() - t, 1)}
    # 사례 단위 9:1 로 내부 검증(조기 종료)
    cut = int(np.cumsum(g)[int(len(g) * 0.9) - 1])
    models = {"LEARN_LIN": make_pipeline(StandardScaler(), Ridge(alpha=1.0)).fit(X[:cut], y[:cut])}
    models["LEARN_GBM"] = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=100, n_jobs=4, random_state=0,
                                            verbose=-1).fit(X[:cut], y[:cut], eval_set=[(X[cut:], y[cut:])],
                                                            callbacks=[lgb.early_stopping(30, verbose=False)])
    rep["learn"]["train_sec"] = round(time.time() - t, 1)
    rep["learn"]["gbm_gain"] = dict(zip(LFEATS, [int(v) for v in models["LEARN_GBM"].booster_.feature_importance("gain")]))
    (LP / "models.pkl").write_bytes(pickle.dumps(models))
    return models


def auc(s, w):
    from scipy.stats import rankdata
    r = rankdata(s)
    n1, n0 = w.sum(), (~w).sum()
    return float((r[w].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def main():
    t0 = time.time()
    cases, ans, vocab = load()
    E = Engine(cases, ans, vocab)
    rep = {}
    models = train_models(E, cases, ans, rep)
    res = {}
    for split in ("DEV_R", "EVAL_R"):
        cs = cases.filter(pl.col("split") == split)
        lb = labs_by_csn(E, ans, set(cs["CSN"].to_list()))
        rows = [r for r in cs.iter_rows(named=True) if len(lb.get(r["CSN"], {})) >= 4]
        rep[f"n_{split}"] = len(rows)
        rep[f"patients_{split}"] = len({r["pid"] for r in rows})
        res[split] = {}
        for pol in POLS:
            t = time.time()
            out = []
            for r in rows:
                o = run_case(E, r, lb[r["CSN"]], pol, models)
                o["pid"] = r["pid"]
                out.append(o)
            res[split][pol] = out
            with (LP / f"pred_{split}_{pol}.jsonl").open("w") as fh:
                for o in out:
                    fh.write(json.dumps(o) + "\n")
            rep.setdefault("sec", {})[f"{split}_{pol}"] = round(time.time() - t, 1)
    # 채점
    rng = np.random.default_rng(SEED)
    sc = {}
    raw = {}
    for pol in POLS:
        sc[pol] = {}
        raw[pol] = {}
        for q in range(QMAX + 1):
            dv = res["DEV_R"][pol]
            sd = np.array([o["s"][min(q, len(o["s"]) - 1)] for o in dv])
            wd = np.array([o["kind"] == "WRONG" for o in dv])
            kap = float(np.quantile(sd[~wd], 0.9))
            ev = res["EVAL_R"][pol]
            s = np.array([o["s"][min(q, len(o["s"]) - 1)] for o in ev])
            w = np.array([o["kind"] == "WRONG" for o in ev])
            al = s > kap
            alt_ok = np.array([o["alt_is_truth"][min(q, len(o["alt_is_truth"]) - 1)] for o in ev]).astype(bool)
            k = int(round(0.3 * len(s)))
            bm = np.zeros(len(s), bool)
            bm[np.argsort(-s, kind="stable")[:k]] = True
            sc[pol][q] = {"det": float(al[w].mean()), "fa": float(al[~w].mean()), "auc": auc(s, w), "det@30": float(bm[w].mean()),
                          "alt": float((al & alt_ok)[w].mean()), "kappa_dev": kap}
            raw[pol][q] = (s, w, al)
    pids = np.array([o["pid"] for o in res["EVAL_R"]["RANDOM"]])
    up = np.unique(pids)
    idx_by = {p: np.where(pids == p)[0] for p in up}
    cmp = {}
    for base in ("MEDMAP_R", "IG_HALT", "ORDER_REAL"):
        cmp[base] = {}
        for pol in POLS:
            if pol == base:
                continue
            cmp[base][pol] = {}
            for q in (1, 2, 3):
                s1, w, a1 = raw[pol][q]
                s0, _, a0 = raw[base][q]
                dd, da = [], []
                for _ in range(1000):   # 환자 단위 부트스트랩
                    pick = rng.choice(up, len(up))
                    ii = np.concatenate([idx_by[p] for p in pick])
                    ww = w[ii]
                    dd.append(a1[ii][ww].mean() - a0[ii][ww].mean())
                    da.append(auc(s1[ii], ww) - auc(s0[ii], ww))
                cmp[base][pol][q] = {"d_det": sc[pol][q]["det"] - sc[base][q]["det"], "ci_det": [float(np.quantile(dd, .025)), float(np.quantile(dd, .975))],
                                     "d_auc": sc[pol][q]["auc"] - sc[base][q]["auc"], "ci_auc": [float(np.quantile(da, .025)), float(np.quantile(da, .975))]}
    rep["total_sec"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "score.json").write_text(json.dumps({"report": rep, "metrics_EVAL_R": sc, "paired": cmp}, indent=1))
    md = ["# MC-MED 실제 관측 숨김 벤치 — EVAL_R(val 분할 환자 절반, 내부 평가) · 모의 판단 · 문턱 DEV_R 반박 10%", "",
          f"사례: DEV_R {rep['n_DEV_R']}(환자 {rep['patients_DEV_R']}) · EVAL_R {rep['n_EVAL_R']}(환자 {rep['patients_EVAL_R']}) · 학습 LTRAIN {rep['learn']['cases']} 사례",
          "", "| 방법 | 질문 | 탐지 | 반박(실제) | AUROC | 탐지@경고30% | 정답 대안 제시 |", "|---|---|---|---|---|---|---|"]
    for pol in POLS:
        for q in range(QMAX + 1):
            m = sc[pol][q]
            md.append(f"| {pol} | {q} | {m['det']:.3f} | {m['fa']:.3f} | {m['auc']:.3f} | {m['det@30']:.3f} | {m['alt']:.3f} |")
    for base, d in cmp.items():
        md += ["", f"## 대응 비교(기준 {base}, 환자 단위 부트스트랩 1,000회 95%)", "", "| 방법 | 질문 | Δ탐지 [95%] | ΔAUROC [95%] |", "|---|---|---|---|"]
        for pol, dq in d.items():
            for q, v in dq.items():
                md.append(f"| {pol} | {q} | {v['d_det']:+.3f} [{v['ci_det'][0]:+.3f}, {v['ci_det'][1]:+.3f}] | {v['d_auc']:+.3f} [{v['ci_auc'][0]:+.3f}, {v['ci_auc'][1]:+.3f}] |")
    md += ["", "모의 판단(실제 의료진 판단 아님) · 정답 = ED 진단군(퇴실 시) · 후보 = 실제 시행된 검사만(의료진의 검사 선택 정보가 후보에 이미 들어 있음 — 모든 방법 공통) · ORACLE1 = 참고 상한."]
    (HERE / "docs" / "MCMED_TABLES.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main()

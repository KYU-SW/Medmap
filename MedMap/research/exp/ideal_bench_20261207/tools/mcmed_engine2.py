"""추가 실험 E2 — MC-MED 판정 엔진 교체: 나이브 베이즈 → LightGBM 다중분류(STATS 학습, 검사 무작위 가림 증강).
질문: 실제 자료에서 모든 방법이 낮은 이유가 판정 엔진(확률 모델)의 질인가?
- 같은 사례·같은 모의 판단 규칙(단, WRONG 가설 = 이 엔진의 트리아지만 사후 최고 오답)·같은 후보·같은 실제 응답·같은 예산 3.
- 응답 확률 P(응답|진단) 은 여전히 STATS 빈도표(나이브 베이즈와 같은 표) — 엔진(LGBM)과 다름(DDXPlus 와 같은 불일치 구조).
방법: RANDOM · ORDER_REAL · IG_ALL · MEDMAP_R · HBIN(우도표 근사) · SIM_HBIN(LGBM 엔진 가상 응답) · ORACLE1. 제한 자료 — safe_run.
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mcmed_bench as MB  # noqa: E402

HERE, LP, OUT = MB.HERE, MB.LP, MB.OUT
POLS = ["RANDOM", "ORDER_REAL", "IG_ALL", "MEDMAP_R", "HBIN", "SIM_HBIN", "ORACLE1"]


class Eng2:
    def __init__(self, E, cases, ans):
        import lightgbm as lgb
        self.E = E
        self.fcode = {f: {v: i for i, v in enumerate(sorted(set(cases[f].to_list())))} for f in MB.FEATS}
        st = cases.filter(pl.col("split") == "STATS")
        lb = MB.labs_by_csn(E, ans, set(st["CSN"].to_list()))
        rnd = np.random.RandomState(0)
        X, y = [], []
        for r in st.iter_rows(named=True):
            base = self.base_vec(r)
            labs = lb.get(r["CSN"], {})
            for keep in (0.0, 0.3, 0.7):
                v = base.copy()
                for l, (a, _) in labs.items():
                    if rnd.rand() < keep:
                        v[len(MB.FEATS) + l] = a
                X.append(v)
                y.append(E.di[r["dx3"]])
        X, y = np.array(X), np.array(y)
        t = time.time()
        self.m = lgb.LGBMClassifier(n_estimators=250, learning_rate=0.05, num_leaves=31, min_child_samples=50, subsample=0.8, subsample_freq=1,
                                    colsample_bytree=0.8, n_jobs=6, random_state=0, verbose=-1)
        cat = list(range(len(MB.FEATS)))
        self.m.fit(X, y, categorical_feature=cat)
        self.train_sec = time.time() - t
        self.n_train = len(y)
        assert list(self.m.classes_) == list(range(len(E.dx))), "질환 순서"

    def base_vec(self, r):
        v = np.full(len(MB.FEATS) + len(self.E.lab), np.nan)
        for j, f in enumerate(MB.FEATS):
            v[j] = self.fcode[f].get(r[f], np.nan)
        return v

    def post(self, V):
        return self.m.predict_proba(np.atleast_2d(V))


def run_case(G, row, labs, pol):
    E = G.E
    v = G.base_vec(row)
    p0 = G.post(v)[0]
    truth = E.di[row["dx3"]]
    if MB.hk(row["CSN"], "MCMED_HYP") % 2 == 0:
        kind, h = "CORRECT", truth
    else:
        q = p0.copy()
        q[truth] = -1
        kind, h = "WRONG", int(np.argmax(q))
    tdir = 1.0 if kind == "WRONG" else -1.0
    rnd = random.Random(MB.SEED + MB.hk(row["CSN"], "RND"))
    left = sorted(labs)
    s_tr, alt_tr = [], []
    for qn in range(MB.QMAX + 1):
        p = G.post(v)[0]
        s, alt = E.s_of(p, h)
        s_tr.append(round(s, 6))
        alt_tr.append(alt)
        if qn == MB.QMAX or not left:
            break
        tie = lambda d: max(d, key=lambda x: (round(d[x], 12), -x))
        if pol == "RANDOM":
            l = rnd.choice(left)
        elif pol == "ORDER_REAL":
            l = min(left, key=lambda x: (labs[x][1], E.lab[x]))
        elif pol == "IG_ALL":
            l = tie(E.ig(p, left))
        elif pol == "MEDMAP_R":
            l = tie(E.medmap(p, left, h))
        elif pol == "HBIN":
            l = tie(E.hbin(p, left, h))
        elif pol == "SIM_HBIN":
            rows, idx = [], []
            for x in left:
                for a in range(4):
                    w = v.copy()
                    w[len(MB.FEATS) + x] = a
                    rows.append(w)
                    idx.append((x, a))
            P2 = G.post(np.array(rows))
            sc = {x: E.hb(p[h]) for x in left}
            for (x, a), pp in zip(idx, P2):
                sc[x] -= float(E.P[x, a] @ p) * E.hb(pp[h])
            l = tie(sc)
        elif pol == "ORACLE1":
            rows = []
            for x in left:
                w = v.copy()
                w[len(MB.FEATS) + x] = labs[x][0]
                rows.append(w)
            P2 = G.post(np.array(rows))
            l = tie({x: tdir * (E.s_of(pp, h)[0] - s) for x, pp in zip(left, P2)})
        v[len(MB.FEATS) + l] = labs[l][0]
        left.remove(l)
    return {"kind": kind, "s": s_tr, "alt_is_truth": [int(a == truth) for a in alt_tr]}


def main():
    t0 = time.time()
    cases, ans, vocab = MB.load()
    E = MB.Engine(cases, ans, vocab)
    G = Eng2(E, cases, ans)
    rep = {"engine": "LGBM multiclass", "n_train_rows": G.n_train, "train_sec": round(G.train_sec, 1)}
    res = {}
    for split in ("DEV_R", "EVAL_R"):
        cs = cases.filter(pl.col("split") == split)
        lb = MB.labs_by_csn(E, ans, set(cs["CSN"].to_list()))
        rows = [r for r in cs.iter_rows(named=True) if len(lb.get(r["CSN"], {})) >= 4]
        rep[f"n_{split}"] = len(rows)
        res[split] = {}
        for pol in POLS:
            t = time.time()
            out = []
            for r in rows:
                o = run_case(G, r, lb[r["CSN"]], pol)
                o["pid"] = r["pid"]
                out.append(o)
            res[split][pol] = out
            rep.setdefault("sec", {})[f"{split}_{pol}"] = round(time.time() - t, 1)
    sc, raw = {}, {}
    for pol in POLS:
        sc[pol], raw[pol] = {}, {}
        for q in range(MB.QMAX + 1):
            g = lambda L: (np.array([o["s"][min(q, len(o["s"]) - 1)] for o in L]), np.array([o["kind"] == "WRONG" for o in L]))
            sd, wd = g(res["DEV_R"][pol])
            kap = float(np.quantile(sd[~wd], 0.9))
            s, w = g(res["EVAL_R"][pol])
            al = s > kap
            sc[pol][q] = {"det": float(al[w].mean()), "fa": float(al[~w].mean()), "auc": MB.auc(s, w)}
            raw[pol][q] = (s, w, al)
    rng = np.random.default_rng(MB.SEED)
    pids = np.array([o["pid"] for o in res["EVAL_R"]["RANDOM"]])
    up = np.unique(pids)
    idx_by = {p: np.where(pids == p)[0] for p in up}
    cmp = {}
    for pol in POLS:
        if pol == "MEDMAP_R":
            continue
        s1, w, a1 = raw[pol][3]
        s0, _, a0 = raw["MEDMAP_R"][3]
        dd, da = [], []
        for _ in range(1000):
            ii = np.concatenate([idx_by[p] for p in rng.choice(up, len(up))])
            ww = w[ii]
            dd.append(a1[ii][ww].mean() - a0[ii][ww].mean())
            da.append(MB.auc(s1[ii], ww) - MB.auc(s0[ii], ww))
        cmp[pol] = {"d_det_q3": sc[pol][3]["det"] - sc["MEDMAP_R"][3]["det"], "ci_det": [float(np.quantile(dd, .025)), float(np.quantile(dd, .975))],
                    "d_auc_q3": sc[pol][3]["auc"] - sc["MEDMAP_R"][3]["auc"], "ci_auc": [float(np.quantile(da, .025)), float(np.quantile(da, .975))]}
    rep["total_sec"] = round(time.time() - t0, 1)
    (OUT / "score_engine2.json").write_text(json.dumps({"report": rep, "metrics_EVAL_R": sc, "paired_vs_MEDMAP_R_q3": cmp}, indent=1))
    md = ["# 추가 실험 E2 — MC-MED 판정 엔진 LightGBM(나이브 베이즈 대신), EVAL_R · 모의 판단 · 문턱 DEV_R 반박 10%", "",
          f"사례 DEV_R {rep['n_DEV_R']} · EVAL_R {rep['n_EVAL_R']} · 엔진 학습 행 {rep['n_train_rows']}(STATS × 가림 3종) · 학습 {rep['train_sec']}초", "",
          "| 방법 | 탐지 q1 | q3 | 반박 q3 | AUROC q0 | q1 | q3 | Δ탐지 q3 vs MEDMAP_R [95%] | ΔAUROC q3 [95%] |", "|---|---|---|---|---|---|---|---|---|"]
    for pol in POLS:
        m = sc[pol]
        c = cmp.get(pol)
        md.append(f"| {pol} | {m[1]['det']:.3f} | {m[3]['det']:.3f} | {m[3]['fa']:.3f} | {m[0]['auc']:.3f} | {m[1]['auc']:.3f} | {m[3]['auc']:.3f} | "
                  + (f"{c['d_det_q3']:+.3f} [{c['ci_det'][0]:+.3f}, {c['ci_det'][1]:+.3f}] | {c['d_auc_q3']:+.3f} [{c['ci_auc'][0]:+.3f}, {c['ci_auc'][1]:+.3f}] |" if c else "기준 | 기준 |"))
    md += ["", "WRONG 가설은 이 엔진 기준으로 다시 고름(나이브 베이즈 실험과 가설 집합이 일부 다름 — 엔진 간 직접 수치 비교는 같은 가설이 아님)."]
    (HERE / "docs" / "MCMED_ENGINE2_TABLES.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main()

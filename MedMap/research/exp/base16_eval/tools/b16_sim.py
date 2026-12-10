"""BASE-16 트랙 B·F — 질문 목적 전환 · 의료 지식 기반 질문 우선순위 · 의사 판단 제거 조건 · 질문 10개까지 (DDXPlus 합성, 2026-12-04, 77회차).

핵심 기술: 1(판단 검증) · 3(질문 효율). 2(실시간)는 단계별 기록으로 사후 분석(b16_score.py).
BASE-15 f1(tools/f1_doctor_review.py) 의 Sim·모의 의사 판단(hyp_for)·질문 공간·답 규칙을 그대로 재사용(수정 없음, import).
자료: DEV = BASE-15 DEV(holdout A 1,500, 개발 — 문턱·전환·종료 기준 결정) · EVAL16 = holdout B 에서 BASE-14/15 사용분을 모두 뺀 **새 표본** 2,000
      (BASE-15 EVAL 결과를 보고 설계를 바꿨으므로 같은 EVAL 재사용을 피함).
질문 방식(모두 같은 진단 모델·같은 우도표·같은 질문 후보·같은 답 규칙):
  RANDOM · IG_ALL(전체 정보이득, 의사 판단 미사용) · IG_HALT(의사 판단+상위 대안 3 정보이득) · DISC(단순 감별) · DISC_K(같은 지식 사용 단순 감별)
  MEDMAP(BASE-15 그대로) · MEDMAP_K(BASE-15 지식 대안 추가) · MEDMAP_KQ(지식 기반 질문 우선순위 — 새)
  SW_FIX2(처음 2개 MEDMAP → 이후 대안 구별 정보이득) · SW_SOFT(연속 전환: r = P(대안)/(P(대안)+P(H)))
  SW_ADAPT(MEDMAP 경고 상태(s > κ_q, DEV 문턱)가 되면 대안 구별로 전환) · M16(SW_ADAPT + 지식 질문 우선순위)
  MEDMAP_NOHYP(같은 알고리즘이지만 의사 판단 대신 모델 1위를 가설로 — 의사 판단 정보 효과 분리)
  IG_ALT(대안 구별 정보이득 = 전환 후 단계 단독)
단계별 기록(질문 0~10): s=log P(최선 대안)−log P(H) · 대안 · 모델 top5 · 정답 순위 · 질문 점수 · 질문·답.
"""
from __future__ import annotations

import ast
import json
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base15_eval" / "tools"))
import f1_doctor_review as F1  # noqa: E402  (BASE-15 원본 재사용)

EXT = F1.EXT
OUTD = HERE / "outputs" / "b16"
QMAX = 10
SEED = 20261205
PH1 = ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "DISC_K", "MEDMAP", "MEDMAP_K", "MEDMAP_KQ", "SW_FIX2", "SW_SOFT", "MEDMAP_NOHYP", "IG_ALT"]
PH2 = ["SW_ADAPT", "M16"]
KQ_TOP = 5          # 지식 우선순위: MEDMAP 점수 상위 5개 안에서만(사전 고정 설계값, 평가 결과로 조정 안 함)


def make_sets(n_eval=2000):
    import pandas as pd
    OUTD.mkdir(parents=True, exist_ok=True)
    pool = pd.read_csv(EXT / "data" / "compare_pool_holdoutB.csv")
    used = set(pd.read_csv(EXT / "data" / "compare_sample.csv").ROW)
    for s in ("S7", "SN"):
        used |= set(pd.read_csv(EXP / "base14_eval" / "outputs" / "e1" / f"set_{s}.csv").ROW)
    used |= set(pd.read_csv(EXP / "base14_eval" / "outputs" / "e2" / "cases_EVAL.csv").query("kind==kind")["src"])
    used |= set(pd.read_csv(EXP / "base15_eval" / "outputs" / "f1" / "set_EVAL.csv").ROW)
    pool = pool[~pool.ROW.isin(used)]
    rnd = random.Random(SEED)
    ev = pool.loc[rnd.sample(sorted(pool.index), n_eval)].reset_index(drop=True)
    cols = ["AGE", "DIFFERENTIAL_DIAGNOSIS", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]
    ev.to_csv(OUTD / "set_EVAL16.csv", index=False)
    ev[cols].to_csv(EXT / "data" / "b16_EVAL16.zip", index=False, compression={"method": "zip", "archive_name": "release_test_patients.csv"})
    dv = pd.read_csv(EXP / "base15_eval" / "outputs" / "f1" / "set_DEV.csv")
    dv.to_csv(OUTD / "set_DEV.csv", index=False)
    print("EVAL16", len(ev), "pool_left", len(pool), "DEV", len(dv))


class Sim16(F1.Sim):
    def __init__(self, kappa=None):
        super().__init__()
        kt = json.loads((HERE / "outputs" / "k16" / "k16_table.json").read_text(encoding="utf-8"))
        # 알려진 관계(모든 종류, 관계 미확인 제외) — 질문 우선순위용
        self.krel = {self.ci[d]: {e for e, v in es.items() if v} for d, es in kt.items() if d in self.ci}
        self.kknown = {i for i, v in self.krel.items() if v}
        self.kappa = kappa or {}

    def kdisc(self, e, h, alts):
        """지식이 H 와 대안 중 하나를 가르는 증거인가 — 두 질환 모두 지식이 있을 때만(한쪽 미확인 = 판단 안 함)."""
        if h not in self.kknown:
            return False
        return any(a in self.kknown and ((e in self.krel[h]) != (e in self.krel[a])) for a in alts)

    def medmap_scores(self, cand, p, h, observed_pos, use_k=False):
        order = np.argsort(-p)
        alts = [i for i in order if i != h][:3]
        tgt = set()
        unexpl = [e for e in observed_pos if e in self.pyes and self.pyes[e][h] < 0.05]
        for e in unexpl:
            tgt |= {i for i in range(len(self.cls)) if i != h and self.pyes[e][i] >= 0.3}
        if use_k and h in self.khas:
            for e in observed_pos:
                if e not in self.klink[h]:
                    tgt |= {i for i, v in self.klink.items() if i != h and e in v}
        tgt = sorted(tgt, key=lambda i: -p[i])[:5] or alts
        w = np.array([p[i] for i in tgt])
        w = w / w.sum() if w.sum() > 0 else np.ones(len(tgt)) / len(tgt)
        eps = 1e-4
        ph = np.clip(np.array([self.pyes[e][h] for e in cand]), eps, 1 - eps)
        s = np.zeros(len(cand))
        for wi, i in zip(w, tgt):
            pa = np.clip(np.array([self.pyes[e][i] for e in cand]), eps, 1 - eps)
            s += wi * 0.5 * ((ph + pa) * np.abs(np.log(ph / pa)) + ((1 - ph) + (1 - pa)) * np.abs(np.log((1 - ph) / (1 - pa))))
        return dict(zip(cand, s.tolist())), tgt

    def ig_alt(self, p, cand, h):
        order = [i for i in np.argsort(-p) if i != h][:5]
        return self.ig(p, cand, restrict=order)

    def pick16(self, policy, st, p, H, observed_pos, rnd, q):
        cand = [e for e in self.binq if not st.is_asked(e)]
        if not cand:
            return None, 0.0
        h = self.ci[H]
        tie = lambda d: max(d, key=lambda e: (round(d[e], 12), -int(e[2:])))
        alts = [i for i in np.argsort(-p) if i != h][:3]
        s_now = float(np.log(max(p[alts[0]], 1e-12)) - np.log(max(p[h], 1e-12)))
        if policy in ("RANDOM", "IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_K"):
            if policy in ("IG_ALL", "IG_HALT"):
                d = self.ig(p, cand) if policy == "IG_ALL" else self.ig(p, cand, restrict=[h] + alts)
                e = tie(d)
                return e, d[e]
            if policy == "DISC":
                d = {e: abs(self.pyes[e][h] - self.pyes[e][alts[0]]) for e in cand}
                e = tie(d)
                return e, d[e]
            if policy == "RANDOM":
                return rnd.choice(cand), 0.0
            d, _ = self.medmap_scores(cand, p, h, observed_pos, use_k=(policy == "MEDMAP_K"))
            e = tie(d)
            return e, d[e]
        if policy == "DISC_K":
            d = {e: abs(self.pyes[e][h] - self.pyes[e][alts[0]]) for e in cand}
            kc = [e for e in cand if self.kdisc(e, h, alts[:1])]
            top = sorted(d, key=lambda e: (-round(d[e], 12), int(e[2:])))[:KQ_TOP]
            kk = [e for e in top if e in kc]
            e = kk[0] if kk else top[0]
            return e, d[e]
        if policy == "IG_ALT":
            d = self.ig_alt(p, cand, h)
            e = tie(d)
            return e, d[e]
        if policy == "MEDMAP_NOHYP":
            h2 = int(np.argmax(p))
            d, _ = self.medmap_scores(cand, p, h2, observed_pos)
            e = tie(d)
            return e, d[e]
        if policy in ("MEDMAP_KQ", "SW_FIX2", "SW_SOFT", "SW_ADAPT", "M16"):
            switched = False
            if policy == "SW_FIX2":
                switched = q >= 2
            elif policy in ("SW_ADAPT", "M16"):
                k = self.kappa.get(str(q))
                switched = k is not None and s_now > k
            if policy == "SW_SOFT":
                d1, _ = self.medmap_scores(cand, p, h, observed_pos)
                d2 = self.ig_alt(p, cand, h)
                m1, m2 = max(d1.values()) or 1.0, max(d2.values()) or 1.0
                r = 1.0 / (1.0 + np.exp(-s_now))
                d = {e: (1 - r) * d1[e] / m1 + r * d2[e] / m2 for e in cand}
                e = tie(d)
                return e, d[e]
            if switched:
                d = self.ig_alt(p, cand, h)
                e = tie(d)
                return e, d[e]
            d, tgt = self.medmap_scores(cand, p, h, observed_pos)
            if policy in ("MEDMAP_KQ", "M16"):
                top = sorted(d, key=lambda e: (-round(d[e], 12), int(e[2:])))[:KQ_TOP]
                kk = [e for e in top if self.kdisc(e, h, tgt)]
                self.kuse["K_calls"] += 1
                if kk and kk[0] != top[0]:
                    self.kuse["K_cases_target_changed"] += 1
                e = kk[0] if kk else top[0]
                return e, d[e]
            e = tie(d)
            return e, d[e]
        raise ValueError(policy)

    def run16(self, r, H, policy, seed):
        toks = ast.literal_eval(r.EVIDENCES)
        codes = {t.split("_@_")[0] for t in toks}
        init = r.INITIAL_EVIDENCE
        st = self.PS.new(int(r.AGE), r.SEX, initial_evidence=init)
        rnd = random.Random(seed)
        obs = [init]
        steps = []
        h = self.ci[H]
        ti = self.ci[r.PATHOLOGY]
        for q in range(QMAX + 1):
            p = self.post(st)
            alt = max((i for i in range(len(self.cls)) if i != h), key=lambda i: p[i])
            top5 = [int(i) for i in np.argsort(-p)[:5]]
            rec = {"s": round(float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), 5), "alt": int(alt), "top5": top5,
                   "trank": int((p > p[ti]).sum()) + 1, "pH": round(float(p[h]), 5)}
            if q < QMAX:
                e, sc = self.pick16(policy, st, p, H, obs, rnd, q)
                if e is None:
                    steps.append(rec)
                    break
                yes = e in codes
                st = st.with_answer(e, self.pos() if yes else self.neg())
                if yes:
                    obs.append(e)
                rec.update({"e": e, "y": int(yes), "qs": round(float(sc), 6)})
            steps.append(rec)
        return steps


_SIM = None


def _init(kappa):
    global _SIM
    _SIM = Sim16(kappa)


def _work(args):
    name, idx, policies = args
    import pandas as pd
    df = pd.read_csv(OUTD / f"set_{name}.csv")
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        typ, H = F1.hyp_for(r)
        if H not in _SIM.ci:
            continue
        o = {"i": int(i), "type": typ, "H": H, "Hi": _SIM.ci[H], "truth": r.PATHOLOGY, "ti": _SIM.ci[r.PATHOLOGY]}
        for pol in policies:
            o[pol] = _SIM.run16(r, H, pol, SEED + int(i))
        out.append(o)
    return out, dict(_SIM.kuse)


def predict(name, phase, nproc=6):
    import pandas as pd
    n = len(pd.read_csv(OUTD / f"set_{name}.csv"))
    pols = PH1 if phase == "1" else PH2
    kappa = None
    if phase == "2":
        kappa = json.loads((OUTD / "kappa_MEDMAP_DEV.json").read_text())
    chunks = [list(range(k, n, nproc * 4)) for k in range(nproc * 4)]
    t0 = time.time()
    res, kuse = [], {"K_calls": 0, "K_cases_target_changed": 0}
    with Pool(nproc, initializer=_init, initargs=(kappa,)) as pool:
        for k, (o, ku) in enumerate(pool.imap_unordered(_work, [(name, c, pols) for c in chunks])):
            res += o
            for a in kuse:
                kuse[a] += ku[a]
            print(name, phase, f"chunk {k + 1}/{len(chunks)}", round(time.time() - t0), flush=True)
    res.sort(key=lambda x: x["i"])
    (OUTD / f"pred_{name}_P{phase}.jsonl").write_text("\n".join(json.dumps(x) for x in res) + "\n", encoding="utf-8")
    (OUTD / f"kuse_{name}_P{phase}.json").write_text(json.dumps(kuse), encoding="utf-8")
    print("written", len(res), round(time.time() - t0))


def kappa_dev(target=0.10):
    """MEDMAP 의 DEV 경고 문턱(질문 수별, 맞는 판단 반박 10%) → SW_ADAPT/M16 전환 기준(정답 미사용: 실행 시 s 만 비교)."""
    rows = [json.loads(x) for x in (OUTD / "pred_DEV_P1.jsonl").read_text().splitlines()]
    kap = {}
    for q in range(QMAX + 1):
        cor = [r["MEDMAP"][q]["s"] for r in rows if r["type"] == "CORRECT" and len(r["MEDMAP"]) > q]
        kap[str(q)] = float(np.quantile(cor, 1 - target))
    (OUTD / "kappa_MEDMAP_DEV.json").write_text(json.dumps(kap, indent=1))
    print(kap)


if __name__ == "__main__":
    m = sys.argv[1]
    if m == "make-sets":
        make_sets()
    elif m == "predict":
        predict(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 6)
    elif m == "kappa":
        kappa_dev()
    elif m == "smoke":
        import pandas as pd
        _init(None)
        df = pd.read_csv(OUTD / "set_DEV.csv")
        t0 = time.time()
        for r in df.head(3).itertuples():
            typ, H = F1.hyp_for(r)
            for pol in PH1:
                st = _SIM.run16(r, H, pol, 1)
                print(pol, typ, len(st), [x.get("e") for x in st][:4], st[-1]["s"])
        _SIM.kappa = {str(q): 0.0 for q in range(11)}
        for pol in PH2:
            print(pol, [x.get("e") for x in _SIM.run16(r, H, pol, 1)][:4])
        print("sec", round(time.time() - t0, 1), _SIM.kuse)

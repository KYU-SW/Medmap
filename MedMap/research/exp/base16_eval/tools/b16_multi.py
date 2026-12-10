"""BASE-16 트랙 B — (1) 기존 질환 + 새 질환(복합질환, §27) (2) 여러 후보를 감별 중인 의사 판단(§28). DDXPlus 합성, 2026-12-04.

(1) COMBO: BASE-14 e2 합성 v2 사례 재사용(COPD·심부전 기존 질환). 의사 판단 H = 기존 질환 악화형(모의).
    POS = 기존 질환 + 새 질환 N(정답 집합 {K, N}) · NEG_EXAC = 기존 질환 악화만(정답 집합 {K}).
    출력 방식 비교: REPLACE(경고 시 대안으로 교체 — BASE-15 방식) vs KEEP_ADD(기존 질환 유지 + 대안 추가 — H3 가설).
    지표: 추가 질환 탐지 · 새 질환 제시 · 기존 질환 유지율 · 기존 질환만 있는 사례 오경고 · 다중 질환 정밀도·재현율·F1.
(2) MULTI: 의사 감별 목록 D = 독립 모델(첫 증상·나이·성별만)의 상위 2 질환 — 정답 미사용으로 생성(모의 판단).
    IN = 정답 ∈ D(감별 목록 적절) / OUT = 정답 ∉ D(빠진 후보). 판단 점수 s = log P(D 밖 최선) − log max_{d∈D} P(d).
    질문 방식: MEDMAP_SET(D 전체 대 D 밖 상위 대안 기대 |log 우도비|, D 사후확률 가중) · SET_SW(경고 상태면 대안 구별로 전환)
              · IG_ALL · IG_HALT_SET(D + 상위 대안 3 한정 정보이득) · DISC_SET(D 최상위 대 D 밖 최선의 예 확률 차).
    지표: 빠진 후보 탐지(OUT 경고) · 감별 목록 적절 시 무경고(IN) · 빠진 정답 제시 · D 안 감별(모델 1위 = 정답, IN 사례).
κ: DEV 에서 적절 사례(NEG_EXAC / IN) 경고 10%.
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
sys.path.insert(0, str(HERE / "tools"))
import b16_sim as B  # noqa: E402

E2 = HERE.parent / "base14_eval" / "outputs" / "e2"
OUTD = HERE / "outputs" / "b16m"
QMAX = 10
ACUTE = {"MM:COPD": "Acute COPD exacerbation / infection", "MM:HEART_FAILURE": "Acute pulmonary edema"}
HX = {"MM:COPD": "E_123", "MM:HEART_FAILURE": "E_106"}
CPOL = ["IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_KQ", "SW_FIX2", "SW_ADAPT", "M16"]
MPOL = ["IG_ALL", "IG_HALT_SET", "DISC_SET", "MEDMAP_SET", "SET_SW"]


class SimM(B.Sim16):
    def pick_set(self, policy, st, p, D, obs, q):
        cand = [e for e in self.binq if not st.is_asked(e)]
        if not cand:
            return None
        tie = lambda d: max(d, key=lambda e: (round(d[e], 12), -int(e[2:])))
        out = [i for i in np.argsort(-p) if i not in D]
        alts = out[:3]
        s_now = float(np.log(max(p[out[0]], 1e-12)) - np.log(max(max(p[d] for d in D), 1e-12)))
        if policy == "IG_ALL":
            return tie(self.ig(p, cand))
        if policy == "IG_HALT_SET":
            return tie(self.ig(p, cand, restrict=list(D) + alts))
        if policy == "DISC_SET":
            h = max(D, key=lambda d: p[d])
            return tie({e: abs(self.pyes[e][h] - self.pyes[e][alts[0]]) for e in cand})
        if policy == "SET_SW":
            k = self.kappa.get(str(q))
            if k is not None and s_now > k:
                return tie(self.ig(p, cand, restrict=out[:5]))
        # MEDMAP_SET: D 의 각 질환 대 D 밖 상위 대안
        wd = np.array([p[d] for d in D])
        wd = wd / wd.sum() if wd.sum() > 0 else np.ones(len(D)) / len(D)
        tot = {e: 0.0 for e in cand}
        for wh, h in zip(wd, D):
            sc, _ = self.medmap_scores(cand, p, h, obs)
            for e in cand:
                tot[e] += wh * sc[e]
        return tie(tot)

    def run_set(self, r, D, policy, seed):
        codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
        st = self.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
        obs = [r.INITIAL_EVIDENCE]
        steps = []
        for q in range(QMAX + 1):
            p = self.post(st)
            out = [int(i) for i in np.argsort(-p) if i not in D]
            rec = {"s": round(float(np.log(max(p[out[0]], 1e-12)) - np.log(max(max(p[d] for d in D), 1e-12))), 5), "alt": out[0], "top5": [int(i) for i in np.argsort(-p)[:5]]}
            if q < QMAX:
                e = self.pick_set(policy, st, p, D, obs, q)
                if e is None:
                    steps.append(rec)
                    break
                yes = e in codes
                st = st.with_answer(e, self.pos() if yes else self.neg())
                if yes:
                    obs.append(e)
                rec.update({"e": e, "y": int(yes)})
            steps.append(rec)
        return steps

    def run_combo(self, r, H, policy, seed):
        codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
        st = self.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
        hx = HX[r.known]
        if not st.is_asked(hx) and hx in self.cat.answer_space:
            st = st.with_answer(hx, self.pos())
        obs = [r.INITIAL_EVIDENCE, hx]
        rnd = random.Random(seed)
        steps = []
        h = self.ci[H]
        for q in range(QMAX + 1):
            p = self.post(st)
            alt = max((i for i in range(len(self.cls)) if i != h), key=lambda i: p[i])
            rec = {"s": round(float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), 5), "alt": int(alt), "top5": [int(i) for i in np.argsort(-p)[:5]]}
            if q < QMAX:
                e, _ = self.pick16(policy, st, p, H, obs, rnd, q)
                if e is None:
                    steps.append(rec)
                    break
                yes = e in codes
                st = st.with_answer(e, self.pos() if yes else self.neg())
                if yes:
                    obs.append(e)
                rec.update({"e": e, "y": int(yes)})
            steps.append(rec)
        return steps


_S = None


def _init(kappa):
    global _S
    _S = SimM(kappa)


def _work(a):
    mode, name, idx, pols = a
    import pandas as pd
    out = []
    if mode == "combo":
        df = pd.read_csv(E2 / f"cases_{name}.csv")
        df = df[df.known.isin(list(ACUTE)) & df.kind.isin(["POS", "NEG_EXAC"])].reset_index(drop=True)
        for i in idx:
            r = next(df.iloc[[i]].itertuples())
            H = ACUTE[r.known]
            o = {"i": int(i), "kind": r.kind, "known": r.known, "Hi": _S.ci[H], "ti": _S.ci[r.truth] if r.truth in _S.ci else -1}
            for pol in pols:
                o[pol] = _S.run_combo(r, H, pol, B.SEED + int(i))
            out.append(o)
    else:
        df = pd.read_csv(B.OUTD / f"set_{name}.csv")
        for i in idx:
            r = next(df.iloc[[i]].itertuples())
            st = _S.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
            p0 = _S.post(st)
            D = [int(x) for x in np.argsort(-p0)[:2]]
            ti = _S.ci[r.PATHOLOGY]
            o = {"i": int(i), "kind": "IN" if ti in D else "OUT", "D": D, "ti": ti}
            for pol in pols:
                o[pol] = _S.run_set(r, D, pol, B.SEED + int(i))
            out.append(o)
    return out


def predict(mode, name, phase, nproc=6):
    import pandas as pd
    if mode == "combo":
        df = pd.read_csv(E2 / f"cases_{name}.csv")
        n = int((df.known.isin(list(ACUTE)) & df.kind.isin(["POS", "NEG_EXAC"])).sum())
        pols = [p for p in CPOL if p not in ("SW_ADAPT", "M16")] if phase == "1" else ["SW_ADAPT", "M16"]
        kappa = json.loads((B.OUTD / "kappa_MEDMAP_DEV.json").read_text()) if phase == "2" else None
    else:
        n = len(pd.read_csv(B.OUTD / f"set_{name}.csv"))
        pols = [p for p in MPOL if p != "SET_SW"] if phase == "1" else ["SET_SW"]
        kappa = json.loads((OUTD / "kappa_MEDMAP_SET_DEV.json").read_text()) if phase == "2" else None
    OUTD.mkdir(parents=True, exist_ok=True)
    chunks = [list(range(k, n, nproc * 4)) for k in range(nproc * 4)]
    t0 = time.time()
    res = []
    with Pool(nproc, initializer=_init, initargs=(kappa,)) as pool:
        for o in pool.imap_unordered(_work, [(mode, name, c, pols) for c in chunks]):
            res += o
    res.sort(key=lambda x: x["i"])
    (OUTD / f"pred_{mode}_{name}_P{phase}.jsonl").write_text("\n".join(json.dumps(x) for x in res) + "\n")
    print(mode, name, phase, len(res), round(time.time() - t0))


def kappa_set(target=0.10):
    rows = [json.loads(x) for x in (OUTD / "pred_multi_DEV_P1.jsonl").read_text().splitlines()]
    kap = {str(q): float(np.quantile([r["MEDMAP_SET"][min(q, len(r["MEDMAP_SET"]) - 1)]["s"] for r in rows if r["kind"] == "IN"], 1 - target)) for q in range(QMAX + 1)}
    (OUTD / "kappa_MEDMAP_SET_DEV.json").write_text(json.dumps(kap, indent=1))


def load(mode, name):
    rows = {}
    for ph in ("1", "2"):
        f = OUTD / f"pred_{mode}_{name}_P{ph}.jsonl"
        for x in f.read_text().splitlines():
            o = json.loads(x)
            rows.setdefault(o["i"], {}).update(o)
    return [rows[k] for k in sorted(rows)]


def boot(a, b, rng, n=2000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ii = rng.integers(0, len(a), (n, len(a)))
    d = (a[ii] - b[ii]).mean(1)
    return {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(d, .025)), float(np.quantile(d, .975))]}


def score():
    rng = np.random.default_rng(11)
    st = lambda r, p, q: r[p][min(q, len(r[p]) - 1)]
    res = {"combo": {}, "multi": {}}
    # COMBO
    dev, ev = load("combo", "DEV"), load("combo", "EVAL")
    res["combo"]["n"] = {"DEV": {k: sum(r["kind"] == k for r in dev) for k in ("POS", "NEG_EXAC")}, "EVAL": {k: sum(r["kind"] == k for r in ev) for k in ("POS", "NEG_EXAC")}}
    for pol in CPOL:
        res["combo"][pol] = {}
        for q in (0, 1, 3, 5, 10):
            k = float(np.quantile([st(r, pol, q)["s"] for r in dev if r["kind"] == "NEG_EXAC"], 0.9))
            pos = [r for r in ev if r["kind"] == "POS"]
            neg = [r for r in ev if r["kind"] == "NEG_EXAC"]
            al = lambda r: st(r, pol, q)["s"] > k

            def sets(r, keep):
                out = {r["Hi"]}
                if al(r):
                    out = ({r["Hi"], st(r, pol, q)["alt"]} if keep else {st(r, pol, q)["alt"]})
                truth = {r["Hi"], r["ti"]} if r["kind"] == "POS" else {r["Hi"]}
                return out, truth

            m = {}
            for keep, nm in ((False, "REPLACE"), (True, "KEEP_ADD")):
                tp = fp = fn = 0
                for r in ev:
                    o, t = sets(r, keep)
                    tp += len(o & t)
                    fp += len(o - t)
                    fn += len(t - o)
                pr, rc = tp / (tp + fp), tp / (tp + fn)
                m[nm] = {"multi_precision": pr, "multi_recall": rc, "multi_F1": 2 * pr * rc / (pr + rc),
                         "keep_existing_rate": float(np.mean([r["Hi"] in sets(r, keep)[0] for r in ev]))}
            res["combo"][pol][q] = {"kappa_DEV": k, "detect_additional": float(np.mean([al(r) for r in pos])),
                                    "suggest_new_disease": float(np.mean([al(r) and st(r, pol, q)["alt"] == r["ti"] for r in pos])),
                                    "false_alert_existing_only": float(np.mean([al(r) for r in neg])), **m}
    # MULTI
    dev, ev = load("multi", "DEV"), load("multi", "EVAL16")
    res["multi"]["n"] = {"DEV": {k: sum(r["kind"] == k for r in dev) for k in ("IN", "OUT")}, "EVAL16": {k: sum(r["kind"] == k for r in ev) for k in ("IN", "OUT")}}
    K = {}
    for pol in MPOL:
        res["multi"][pol] = {}
        K[pol] = {}
        for q in (0, 1, 3, 5, 10):
            k = float(np.quantile([st(r, pol, q)["s"] for r in dev if r["kind"] == "IN"], 0.9))
            K[pol][q] = k
            inn = [r for r in ev if r["kind"] == "IN"]
            out = [r for r in ev if r["kind"] == "OUT"]
            res["multi"][pol][q] = {"kappa_DEV": k, "detect_missing_candidate": float(np.mean([st(r, pol, q)["s"] > k for r in out])),
                                    "no_alert_when_list_ok": float(np.mean([st(r, pol, q)["s"] <= k for r in inn])),
                                    "suggest_missing_truth": float(np.mean([st(r, pol, q)["s"] > k and st(r, pol, q)["alt"] == r["ti"] for r in out])),
                                    "within_list_top1_correct(IN)": float(np.mean([st(r, pol, q)["top5"][0] == r["ti"] for r in inn]))}
    out = [r for r in ev if r["kind"] == "OUT"]
    res["multi"]["paired"] = {}
    for a in ("MEDMAP_SET", "SET_SW"):
        for b in ("IG_ALL", "IG_HALT_SET", "DISC_SET"):
            for q in (1, 3, 5):
                res["multi"]["paired"][f"{a}-{b}_q{q}"] = {
                    "detect": boot([st(r, a, q)["s"] > K[a][q] for r in out], [st(r, b, q)["s"] > K[b][q] for r in out], rng),
                    "suggest": boot([st(r, a, q)["s"] > K[a][q] and st(r, a, q)["alt"] == r["ti"] for r in out], [st(r, b, q)["s"] > K[b][q] and st(r, b, q)["alt"] == r["ti"] for r in out], rng)}
    (OUTD / "score_multi.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for pol in CPOL:
        print("COMBO", pol, {q: (round(v["detect_additional"], 3), round(v["suggest_new_disease"], 3), round(v["false_alert_existing_only"], 3), round(v["REPLACE"]["multi_F1"], 3), round(v["KEEP_ADD"]["multi_F1"], 3)) for q, v in res["combo"][pol].items()})
    print(res["multi"]["n"])
    for pol in MPOL:
        print("MULTI", pol, {q: tuple(round(x, 3) for x in list(v.values())[1:]) for q, v in res["multi"][pol].items()})


if __name__ == "__main__":
    m = sys.argv[1]
    if m == "predict":
        predict(sys.argv[2], sys.argv[3], sys.argv[4])
    elif m == "kappa":
        kappa_set()
    else:
        score()

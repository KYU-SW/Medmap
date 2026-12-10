"""BASE-15 — 기존 질환에 가려진 새 질환: 의사 판단 = '기존 질환 악화'(모의), 실제 = 새 질환(DDXPlus 합성 v2, 2026-12-04).

사례: BASE-14 e2 합성 v2(cases_DEV/EVAL — 기존 질환 병력 + 평소 증상(K 급성형 환자 증상) + 새 질환 환자 증거). 그대로 재사용, 재생성 없음.
대상: 기존 질환 K ∈ {COPD, 심부전}만(악화형 라벨이 DDXPlus 에 있음).
  POS(새 질환 있음): 의사 판단 H = K 의 악화형(COPD 악화 / 급성 폐부종) — 기존 질환으로 모두 설명했다는 모의 판단, 정답 = 새 질환 N.
  NEG_EXAC(새 질환 없음): H = K 악화형 = 정답(적절한 판단).
시작 정보 = 첫 증상 + 기존 질환 병력(양성). 질문·판단 규칙·κ 결정 방식 = f1 과 같음(κ: DEV NEG_EXAC 경고율 10%).
지표: 새 질환 누락 탐지율(POS 경고) · 새 질환 제시율(제안 = N) · 적절한 판단 유지율(NEG_EXAC 무경고).
"""
from __future__ import annotations

import ast
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import f1_doctor_review as F  # noqa: E402

E2 = HERE.parent / "base14_eval" / "outputs" / "e2"
OUTD = HERE / "outputs" / "f2"
ACUTE = {"MM:COPD": "Acute COPD exacerbation / infection", "MM:HEART_FAILURE": "Acute pulmonary edema"}
HX = {"MM:COPD": "E_123", "MM:HEART_FAILURE": "E_106"}
POL = ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_K"]


def run(sim, r, H, policy, seed):
    toks = ast.literal_eval(r.EVIDENCES)
    codes = {t.split("_@_")[0] for t in toks}
    st = sim.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
    hx = HX[r.known]
    if not st.is_asked(hx) and hx in sim.cat.answer_space:
        st = st.with_answer(hx, sim.pos())
    rnd = random.Random(seed)
    obs = [r.INITIAL_EVIDENCE, hx]
    res = {}
    for q in range(max(F.BUDGETS) + 1):
        p = sim.post(st)
        if q in F.BUDGETS:
            h = sim.ci[H]
            alt = max((i for i in range(len(sim.cls)) if i != h), key=lambda i: p[i])
            res[q] = {"s": float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), "alt": sim.cls[alt]}
        if q == max(F.BUDGETS):
            break
        e = sim.pick(policy, st, p, H, obs, rnd)
        if e is None:
            break
        yes = e in codes
        st = st.with_answer(e, sim.pos() if yes else sim.neg())
        if yes:
            obs.append(e)
    return res


def predict(name):
    import pandas as pd
    sim = F.Sim()
    df = pd.read_csv(E2 / f"cases_{name}.csv")
    df = df[df.known.isin(list(ACUTE)) & df.kind.isin(["POS", "NEG_EXAC"])].reset_index(drop=True)
    out = []
    for i, r in enumerate(df.itertuples()):
        H = ACUTE[r.known]
        o = {"kind": r.kind, "known": r.known, "truth": r.truth, "H": H}
        for pol in POL:
            o[pol] = run(sim, r, H, pol, F.SEED + i)
        out.append(o)
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / f"pred_{name}.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print(name, len(out), {k: sum(x["kind"] == k for x in out) for k in ("POS", "NEG_EXAC")})


def score():
    dev = [json.loads(x) for x in (OUTD / "pred_DEV.jsonl").read_text().splitlines()]
    ev = [json.loads(x) for x in (OUTD / "pred_EVAL.jsonl").read_text().splitlines()]
    res = {"data": "DDXPlus 합성 v2(BASE-14 e2) — 기존 질환(COPD·심부전) + 새 질환, 모의 의사 판단 = 기존 질환 악화. 내부 개발 평가", "policies": {}}
    rng = np.random.default_rng(F.SEED)

    def ev_(rows, pol, q, k):
        pos = [r for r in rows if r["kind"] == "POS"]
        neg = [r for r in rows if r["kind"] == "NEG_EXAC"]
        return {"n_pos": len(pos), "n_neg": len(neg),
                "detect_missed_new": float(np.mean([r[pol][str(q)]["s"] > k for r in pos])),
                "suggest_new_disease": float(np.mean([(r[pol][str(q)]["s"] > k) and r[pol][str(q)]["alt"] == r["truth"] for r in pos])),
                "keep_appropriate": float(np.mean([r[pol][str(q)]["s"] <= k for r in neg]))}
    for pol in POL:
        res["policies"][pol] = {}
        for q in F.BUDGETS:
            k = float(np.quantile([r[pol][str(q)]["s"] for r in dev if r["kind"] == "NEG_EXAC"], 1 - F.TARGET_FA))
            res["policies"][pol][q] = {"kappa_DEV": k, "EVAL": ev_(ev, pol, q, k)}
    pos_i = [i for i, r in enumerate(ev) if r["kind"] == "POS"]
    res["paired_MEDMAP_minus"] = {}
    for q in (1, 3, 5):
        km = res["policies"]["MEDMAP"][q]["kappa_DEV"]
        a = np.array([ev[i]["MEDMAP"][str(q)]["s"] > km for i in pos_i], float)
        for pol in POL:
            if pol == "MEDMAP":
                continue
            kb = res["policies"][pol][q]["kappa_DEV"]
            b = np.array([ev[i][pol][str(q)]["s"] > kb for i in pos_i], float)
            ii = rng.integers(0, len(a), (2000, len(a)))
            d = (a[ii] - b[ii]).mean(1)
            res["paired_MEDMAP_minus"][f"{pol}_q{q}"] = {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(d, .025)), float(np.quantile(d, .975))]}
    (OUTD / "score_f2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for pol in POL:
        print(pol, {q: tuple(round(v, 3) for k2, v in res["policies"][pol][q]["EVAL"].items() if not k2.startswith("n_")) for q in F.BUDGETS})
    for k, v in res["paired_MEDMAP_minus"].items():
        print("  MEDMAP −", k, round(v["diff"], 3), [round(x, 3) for x in v["ci95"]])


if __name__ == "__main__":
    if sys.argv[1] == "predict":
        predict(sys.argv[2])
    else:
        score()

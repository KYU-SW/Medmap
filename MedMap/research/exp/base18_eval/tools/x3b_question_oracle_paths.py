"""BASE-18 — x3 보완: 공통 상태를 MedMap 경로와 일반 정보이득 경로 두 가지로(경로 편향 확인) + 동점 = 평균 순위(mid-rank)·낙관 순위 병기.
원본: BASE-17 추가 실험 3 — 핵심 감별 질문의 실제 최적성(평가용 상한선 대비, DDXPlus 합성, 2026-12-04).

공통 상태 = BASE-16 EVAL16 의 MedMap(BASE-15) 질문 경로에서 질문 0~4개 후 상태(같은 상태에서 모든 방법의 선택을 비교).
각 상태에서 아직 안 물은 예/아니오 문항 전부를 '실제 답(환자 기록)'으로 하나씩 가상 적용 → 효과 계산(평가용, 방법 선택에는 미사용):
  판단 검증 효과 = (잘못된 판단이면 +1, 맞는 판단이면 −1) × Δs   (s = log P(최선 대안) − log P(의사 판단))
  정답 순위 효과 = 정답 질환 순위 개선(이전 − 이후)
상한선 = 효과 최대 문항. 각 방법(미래 답·정답 미사용)이 그 상태에서 고른 문항의 효과 순위·차이(regret)·상위1/3 적중·효과 ≤0 비율.
BASD 는 다른 모델·질문 공간이라 같은 상태 비교 불가(표기). 출력: outputs/x3/oracle_b17.json
"""
from __future__ import annotations

import ast
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
PATH_POL = sys.argv[1] if len(sys.argv) > 1 else "IG_ALL"
import b16_sim as B  # noqa: E402

OUT = HERE / "outputs" / "x3b"
POLS = ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_KQ", "SW_ADAPT"]
N_CASES = 400
_S = None


def _init():
    global _S
    _S = B.Sim16(json.loads((B.OUTD / "kappa_MEDMAP_DEV.json").read_text()))


def _work(idx):
    import pandas as pd
    df = pd.read_csv(B.OUTD / "set_EVAL16.csv")
    pred = {}
    for x in (B.OUTD / "pred_EVAL16_P1.jsonl").read_text().splitlines():
        o = json.loads(x)
        pred[o["i"]] = o
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        o = pred.get(i)
        if o is None:
            continue
        H = o["H"]
        h = _S.ci[H]
        ti = _S.ci[r.PATHOLOGY]
        sign = 1.0 if o["type"] == "WRONG" else -1.0
        codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
        st = _S.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
        obs = [r.INITIAL_EVIDENCE]
        path = [s.get("e") for s in o[PATH_POL]]
        for q in range(5):
            p = _S.post(st)
            alt = max((k for k in range(len(_S.cls)) if k != h), key=lambda k: p[k])
            s0 = np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))
            rk0 = int((p > p[ti]).sum()) + 1
            cand = [e for e in _S.binq if not st.is_asked(e)]
            eff_j, eff_t = {}, {}
            for e in cand:
                st2 = st.with_answer(e, _S.pos() if e in codes else _S.neg())
                p2 = _S.post(st2)
                a2 = max((k for k in range(len(_S.cls)) if k != h), key=lambda k: p2[k])
                eff_j[e] = sign * ((np.log(max(p2[a2], 1e-12)) - np.log(max(p2[h], 1e-12))) - s0)
                eff_t[e] = rk0 - (int((p2 > p2[ti]).sum()) + 1)
            picks = {}
            for pol in POLS:
                if pol == "RANDOM":
                    picks[pol] = None
                    continue
                e, _ = _S.pick16(pol, st, p, H, obs, random.Random(1), q)
                picks[pol] = e
            vj = np.array(list(eff_j.values()))
            vt = np.array(list(eff_t.values()))
            rec = {"i": int(i), "type": o["type"], "q": q, "n_cand": len(cand), "oracle_j": float(vj.max()), "oracle_t": float(vt.max()),
                   "mean_j": float(vj.mean()), "mean_t": float(vt.mean()), "frac_pos_j": float((vj > 1e-9).mean()), "frac_pos_t": float((vt > 0).mean()), "pol": {}}
            for pol, e in picks.items():
                if e is None:
                    continue
                gj, ej = int((vj > eff_j[e] + 1e-12).sum()), int((np.abs(vj - eff_j[e]) <= 1e-12).sum())
                gt_, et_ = int((vt > eff_t[e]).sum()), int((vt == eff_t[e]).sum())
                rec["pol"][pol] = {"eff_j": float(eff_j[e]), "eff_t": float(eff_t[e]), "rank_j": gj + 1, "rank_t": gt_ + 1,
                                   "midrank_j": gj + (ej + 1) / 2, "midrank_t": gt_ + (et_ + 1) / 2, "ties_t": et_}
            out.append(rec)
            nxt = path[q] if q < len(path) else None
            if nxt is None:
                break
            yes = nxt in codes
            st = st.with_answer(nxt, _S.pos() if yes else _S.neg())
            if yes:
                obs.append(nxt)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    import pandas as pd
    n = len(pd.read_csv(B.OUTD / "set_EVAL16.csv"))
    rnd = random.Random(17)
    idx = sorted(rnd.sample(range(n), N_CASES))           # 결과 보기 전 무작위 표본 고정
    chunks = [idx[k::16] for k in range(16)]
    with Pool(2, initializer=_init) as p:
        rows = [x for part in p.map(_work, chunks) for x in part]
    (OUT / f"oracle_rows_{PATH_POL}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    res = {"path": PATH_POL, "doc": __doc__.split("출력:")[0].strip(), "n_cases": N_CASES, "n_states": len(rows), "by_type": {}}
    for typ in ("WRONG", "CORRECT", "ALL"):
        R = [r for r in rows if typ == "ALL" or r["type"] == typ]
        d = {"n_states": len(R), "oracle_mean_j": float(np.mean([r["oracle_j"] for r in R])), "oracle_mean_t": float(np.mean([r["oracle_t"] for r in R])),
             "RANDOM_expected_j": float(np.mean([r["mean_j"] for r in R])), "RANDOM_expected_t": float(np.mean([r["mean_t"] for r in R])),
             "RANDOM_frac_effect_pos_j": float(np.mean([r["frac_pos_j"] for r in R])), "policies": {}}
        for pol in POLS[1:]:
            P = [r["pol"][pol] for r in R if pol in r["pol"]]
            d["policies"][pol] = {
                "mean_eff_j": float(np.mean([x["eff_j"] for x in P])), "regret_j": float(np.mean([r["oracle_j"] - r["pol"][pol]["eff_j"] for r in R if pol in r["pol"]])),
                "top1_j": float(np.mean([x["rank_j"] == 1 for x in P])), "top3_j": float(np.mean([x["rank_j"] <= 3 for x in P])),
                "median_rank_j": float(np.median([x["rank_j"] for x in P])), "nonpositive_j": float(np.mean([x["eff_j"] <= 1e-9 for x in P])),
                "mean_eff_t": float(np.mean([x["eff_t"] for x in P])), "regret_t": float(np.mean([r["oracle_t"] - r["pol"][pol]["eff_t"] for r in R if pol in r["pol"]])),
                "top1_t": float(np.mean([x["rank_t"] == 1 for x in P])), "top3_t": float(np.mean([x["rank_t"] <= 3 for x in P])),
                "nonpositive_t": float(np.mean([x["eff_t"] <= 0 for x in P])),
                "median_midrank_j": float(np.median([x["midrank_j"] for x in P])), "median_midrank_t": float(np.median([x["midrank_t"] for x in P])),
                "top1_t_midrank(≤1)": float(np.mean([x["midrank_t"] <= 1 for x in P])), "mean_ties_t": float(np.mean([x["ties_t"] for x in P]))}
        res["by_type"][typ] = d
    (OUT / f"oracle_{PATH_POL}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for typ, d in res["by_type"].items():
        print(typ, "oracle", round(d["oracle_mean_j"], 3), round(d["oracle_mean_t"], 3), "random", round(d["RANDOM_expected_j"], 3), round(d["RANDOM_expected_t"], 3))
        for pol, v in d["policies"].items():
            print("  ", pol, {k: round(x, 3) for k, x in v.items()})


if __name__ == "__main__":
    main()

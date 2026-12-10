"""BASE-06 잔여 결함 재현(BASE-07A §1, 합성): 현재 코드로 실행해 결과 기록 → 인자 before|after 로 outputs/repro_b07a_<인자>.json.
E1 실제 체중이 있어도 소변량 시나리오가 70 kg 기준 · E2 AKI 7일 기저치 항목을 CKD 3개월 만성성에 사용 · E3 전해질 안전성이 판단 변화 없음으로 4등급
E4 근거·가설 혼합 검토 권고 누락 · E5 같은 등급에서 항목 id 순으로 상위 3개 선택."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import cases_b05 as C5  # noqa: E402
import cases_b06 as C6  # noqa: E402
import info_select_b06 as IS  # noqa: E402
import runner_b06 as RN  # noqa: E402


def main(tag):
    out = {}
    case = {"wd": [C6.wd("w1", "급성 신손상", 1)], "items": [C6.scr("c1", 1.0, h=30), C6.scr("c2", 1.2, h=4), C6.wt("wt", 50)]}
    v, r = RN.run_case(case, C6.T0)
    sc, why = IS.scenarios("URINE_OUTPUT", v, r, C6.T0)
    rows = []
    for name, extra in sc or []:
        v2, r2 = RN.run_case(case, C6.T0, extra_items=extra)
        rows.append({"scenario": name, "aki_uo_lt_0_5_6h": r2["extra_report"].literals.get("aki_uo_lt_0_5_6h", ("-",))[0],
                     "aki_uo_lt_0_3_24h": r2["extra_report"].literals.get("aki_uo_lt_0_3_24h", ("-",))[0]})
    out["E1_weight_50kg_uo_scenarios"] = {"expected": "'<0.5 mL/kg/h' 시나리오에서 aki_uo_lt_0_5_6h=PRESENT, '≥0.5' 에서 ABSENT", "rows": rows}
    s = IS.select(C6.CASES["S02"], C6.T0)
    out["E2_ckd_uses_past_scr_7d_item"] = [{"item": x["item"], "needs": [n["why"] for n in x["needs"] if n["wd"] == "w1"], "state": x["info_state"]} for x in s["all_candidates"] if x["item"] in ("PAST_SCR", "PAST_EGFR")]
    for cid in ("S05", "S12"):
        s = IS.select(C6.CASES[cid], C6.T0)
        out[f"E3_electrolytes_{cid}"] = [{"tier": x["tier"], "value": x["conditional_value"]["status"], "state": x["info_state"]["state"]} for x in s["all_candidates"] if x["item"] == "ELECTROLYTES_ACIDBASE"] \
            + [{"excluded": x["excluded_reason"]} for x in s["excluded"] if x["item"] == "ELECTROLYTES_ACIDBASE"]
    c = dict(C6.CASES["S15"], items=[C5.scr("c1", 1.0, h=3)])
    v, r = RN.run_case(c, C6.T0)
    out["E4_mixed_review"] = {"actions": sorted(a for a in r["final_actions"] if "mixed" in a), "expected": "do:CONSIDER:test_mixed_review_b07@HYP(근거 TQ + 가설 TX 혼합)"}
    s = IS.select(C6.CASES["S05"], C6.T0)
    out["E5_ties"] = {"top": [(x["item"], x["tier"], x["kind"]) for x in s["top"]], "all": [(x["item"], x["tier"], x["kind"]) for x in s["all_candidates"]],
                      "top_groups": s.get("top_groups")}
    p = HERE / "outputs" / f"repro_b07a_{tag}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, default=str)[:3000])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "before")

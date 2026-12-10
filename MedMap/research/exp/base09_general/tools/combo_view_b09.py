"""BASE-09 §9 복합질환 준비 — 우선 조합 5개를 같은 환자의 두 잠정 진단으로 실행해 질환별 공통 출력(combination_view)을 모은다(합성 사례, 판정 아님).
결과: outputs/combination_view_b09.json. 복합질환 알고리즘(상호작용 판정)은 만들지 않는다 — 두 질환이 상호 배타로 처리되지 않는지만 확인."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import b09paths  # noqa: E402,F401
import cases_b09 as CB  # noqa: E402
import service_b09 as S9  # noqa: E402

o, lab, OLD, D1, D1A = CB.o, CB.lab, CB.OLD, CB.D1, CB.D1A
COMBOS = {
    "COPD+PE": CB.req(["COPD 급성 악화", "폐색전증"], obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 3),
                                                     o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), o("MM:CC_CHEST_PAIN")]),
    "CKD+AKI": CB.req(["만성 신장병", "급성 신손상"], labs=[lab("SCR", 1.6, "mg/dL", "2149-08-01T08:00:00+00:00", "2149-08-01T12:00:00+00:00"),
                                                      lab("SCR", 1.6, "mg/dL", "2149-12-01T08:00:00+00:00", "2149-12-01T12:00:00+00:00"),
                                                      lab("SCR", 1.6, "mg/dL", "2150-03-09T04:00:00+00:00", "2150-03-09T05:00:00+00:00"), lab("SCR", 2.5, "mg/dL")]),
    "HF+PNEUMONIA": CB.req(["심부전", "폐렴"], obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35), o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"),
                                              o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE"), o("MM:CC_DYSPNEA")], labs=[lab("BNP", 450, "pg/mL", ref=[0, 100])]),
    "CKD+IRON_DEFICIENCY": CB.req(["만성 신장병", "철결핍"], labs=[lab("SCR", 1.6, "mg/dL", "2149-08-01T08:00:00+00:00", "2149-08-01T12:00:00+00:00"),
                                                           lab("SCR", 1.7, "mg/dL", "2149-12-01T08:00:00+00:00", "2149-12-01T12:00:00+00:00"), lab("SCR", 1.65, "mg/dL"),
                                                           lab("FERRITIN", 8, "ug/L", ref=[15, 300]), lab("HB", 10.0, "g/dL", ref=[13.5, 17.5])]),
    "T2D+MI": CB.req(["제2형 당뇨병", "급성 심근경색"], labs=[lab("HBA1C", 7.1, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A),
                                                    lab("TNI", 120, "ng/L", "2150-03-10T05:00:00+00:00", "2150-03-10T05:40:00+00:00", ref=[0, 26], method="hs-cTnI"),
                                                    lab("TNI", 300, "ng/L", ref=[0, 26], method="hs-cTnI")],
                     obs=[o("OBS:CTN_RISE_FALL"), o("MM:ISCHAEMIC_SYMPTOMS")]),
}


def main():
    out = {}
    for name, req in COMBOS.items():
        r = S9.review(copy.deepcopy(req))
        out[name] = {"status": r["status"], "reviews": [{"label": b["label"], "existence": b["existence"]["status"], "support_level": b["support_level"],
                                                         "supporting": [x["event_id"] for x in b["supporting"]], "unexplained": [x["event_id"] for x in b["unexplained"]],
                                                         "coexistence_reviews": [x["candidate"] for x in (b["differential"] or {}).get("coexistence_reviews", [])],
                                                         "combination_view": b.get("combination_view")} for b in r.get("reviews", [])],
                     "both_evaluated_not_mutually_exclusive": sum(b["existence"]["status"].startswith(("CRITERIA_MET", "CHRONICITY")) for b in r.get("reviews", [])) == 2}
        print(name, [(b["label"], b["existence"][:22]) for b in out[name]["reviews"]], out[name]["both_evaluated_not_mutually_exclusive"])
    (HERE / "outputs" / "combination_view_b09.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

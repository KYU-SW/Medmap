"""기본 CDSS 전체 흐름 연결 실행(BASE-06 §11, 합성 환자 1명). 각 단계 출력이 실제로 다음 단계 입력으로 쓰였는지 개수로 기록 → outputs/full_flow_b06.json.

환자 의료정보 입력 → 의사 잠정 진단 → 표준화(labresult_b04) → 검사 해석(renal_interp·lab_interp_b04·interp_b05) → 질병별 기준(04B-B0, K_B06)
→ 지지·약화·모순(dx_review_b05) → 소견별 대조 → 감별 → 추가 질문·검사 우선순위(info_select_b06) → 새 정보 입력 → 재평가."""
from __future__ import annotations

import json
import os
import sys
from datetime import timedelta
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import cases_b06 as C6  # noqa: E402
import contract_b05 as CT  # noqa: E402
import info_select_b06 as IS  # noqa: E402
import runner_b06 as RN  # noqa: E402

T0 = C6.T0
BEFORE = {"title": "전체 흐름: ED 도착 — 크레아티닌 1회(μmol/L) + 칼륨 + 요 딥스틱 + 정맥 조영 예정, 의사 'AKI'", "demo": {"age": 68, "sex": "F"},
          "wd": [C6.wd("w1", "급성 신손상", 1)],
          "items": [C6.scr("c1", 141.4, h=3, unit="umol/L"), C6.lab("k1", "K", 5.6, "mEq/L", h=3, ref=(3.5, 5.1)), C6.lab("d1", "UPRO", "2+", None, h=3),
                    C6.flag("ct", "IODINATED_CONTRAST_PLANNED_IV", 1)]}
AFTER = dict(BEFORE, title="새 정보: 과거 기록 크레아티닌 0.9 mg/dL(5일 전) 확인 + 소변량·체중 기록",
             items=BEFORE["items"] + [C6.scr("c0", 0.9, d=5), C6.wt("wt", 60)] + C6.uo_block("uo", 8, 8, 45))


def stage_counts(v, r, s):
    a = r["assessment"]
    b = v["reviews"][0] if v["reviews"] else {}
    return {
        "1_input_events": len(r["_record"].events),
        "2_working_diagnoses_active": len(v["reviews"]),
        "3_standardized_labs": len(a["b04"]["lab_normalization"]),
        "3_standardized_status": sorted({x["status"] for x in a["b04"]["lab_normalization"]}),
        "4_interpretation_literals": len(r["extra_report"].literals),
        "5_disease_criteria": {k: d["assessment"] for k, d in a["diseases"].items()},
        "5_engine_decisions": r["decisions"],
        "6_support_rules": [x["fired_rules"] for x in b.get("supporting", [])],
        "6_weakening": len(b.get("weakening", [])), "6_contradicting": len(b.get("contradicting", [])),
        "7_findings_by_category": {k: len(x) for k, x in (b.get("findings_by_category") or {}).items() if x},
        "8_differential": [d["candidate"] for d in (b.get("differential") or {}).get("candidates", [])],
        "9_info_top": [x["item"] for x in s["top"]], "9_info_safety": [x["item"] for x in s["safety"]], "9_info_excluded": len(s["excluded"]),
        "safety_actions": [x["action"] for x in v["safety"]["items"]],
        "hypothesis_leaks": len(v["hypothesis_leaks"]), "contract_violations": CT.validate(CT.to_contract(v)),
    }


def main():
    v0, r0 = RN.run_case(BEFORE, T0)
    s0 = IS.select(BEFORE, T0, v0, r0)
    T1 = T0 + timedelta(hours=1)
    v1, r1 = RN.run_case(AFTER, T1)
    s1 = IS.select(AFTER, T1, v1, r1)
    re = IS.reevaluate(BEFORE, T0, AFTER, T1)
    out = {"before": stage_counts(v0, r0, s0), "after": stage_counts(v1, r1, s1), "reevaluation": re,
           "top_detail_before": s0["top"], "safety_detail_before": s0["safety"]}
    (HERE / "outputs" / "full_flow_b06.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("before", "after")}, ensure_ascii=False, default=str)[:2500])
    print("REEVAL", re["judgment_changes"][:6], re["resolved_or_no_longer_needed"], re["newly_needed"])


if __name__ == "__main__":
    main()

# BASE-05 잔여 결함 재현·수정(BASE-06)

재현: `repro/repro_base05_defects.py` → `outputs/repro_b06.json`

```json
{
 "R1_R3_크레아티닌 없음": {
  "before_K_B05_fired": [
   "P1",
   "P2H",
   "P2S",
   "P3D",
   "P3S"
  ],
  "before_leaks": [
   "test_paths:P1",
   "test_paths:P2H",
   "test_paths:P2S",
   "test_paths:P3D",
   "test_paths:P3S"
  ],
  "before_b05_checker_violations": [
   "test_paths:P1",
   "test_paths:P2S",
   "test_paths:P3S"
  ],
  "after_K_B06_fired": [
   "P1",
   "P2H",
   "P3D"
  ],
  "after_leaks": [],
  "after_hypothesis_selected_reviews": [
   "do:CONSIDER:test_review_b06@HYP"
  ],
  "note": "P1 직접(hyp→sup) · P2H/P2S 혼합 상태 · P3D/P3S 검토 권고 경유. after 에서 P2S 는 크레아티닌이 있을 때만(근거 경로)"
 },
 "R1_R3_크레아티닌 있음": {
  "before_K_B05_fired": [
   "P1",
   "P2E",
   "P2H",
   "P2S",
   "P3D",
   "P3S"
  ],
  "before_leaks": [
   "test_paths:P1",
   "test_paths:P2H",
   "test_paths:P2S",
   "test_paths:P3D",
   "test_paths:P3S"
  ],
  "before_b05_checker_violations": [
   "test_paths:P1",
   "test_paths:P2S",
   "test_paths:P3S"
  ],
  "after_K_B06_fired": [
   "P1",
   "P2E",
   "P2H",
   "P2S",
   "P3D"
  ],
  "after_leaks": [],
  "after_hypothesis_selected_reviews": [
   "do:CONSIDER:test_review_b06@HYP"
  ],
  "note": "P1 직접(hyp→sup) · P2H/P2S 혼합 상태 · P3D/P3S 검토 권고 경유. after 에서 P2S 는 크레아티닌이 있을 때만(근거 경로)"
 },
 "R4_unexplained_to_differential": {
  "before": [],
  "after": [
   "MM:PE"
  ]
 },
 "R5_metformin_without_record": {
  "before_shown": [
   "-do:INITIATE:metformin",
   "-do:CONTINUE:metformin"
  ],
  "after_shown": [],
  "after_held": [
   [
    "t2d04a:M06",
    "메트포르민 시작 금지(eGFR <30) — 맥락(dx_t2d 또는 on_metformin) 기록 없음 → 결론 대신 확인 항목"
   ],
   [
    "t2d04a:M07",
    "메트포르민 계속 금지(eGFR <30) — 맥락(on_metformin) 기록 없음 → 결론 대신 확인 항목"
   ]
  ]
 },
 "R6_repeat_dropped": {
  "engine_actions": [
   "do:CONSIDER:recent_aki_or_akd",
   "do:ORDER_TEST:repeat_egfr_acr_beyond_3_months"
  ],
  "before_info_needs": {
   "criteria": [
    "eGFR <60 ≥3개월 지속: UNCERTAIN",
    "ACR ≥30 mg/g ≥3개월 지속: UNCERTAIN",
    "판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD"
   ],
   "differential": [
    "MM:AKI: SCr 48시간 안 ≥0.3 mg/dL 상승: SINGLE_SCR_NO_COMPARISON",
    "MM:AKI: SCr 7일 안 기저치 대비 ≥1.5배: SINGLE_SCR_NO_COMPARISON",
    "MM:AKI: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD",
    "MM:AKI: 소변량 기록 없음(정상으로 가정하지 않음)",
    "MM:AKD: AKD 판정 규칙 미구현(등록만)"
   ]
  },
  "after_candidates": [
   [
    "PAST_EGFR",
    false,
    "UNKNOWN"
   ],
   [
    "PAST_SCR",
    false,
    "UNKNOWN"
   ],
   [
    "URINE_OUTPUT",
    false,
    "UNKNOWN"
   ],
   [
    "UACR",
    true,
    "VALID_RESULT"
   ],
   [
    "REPEAT_SCR",
    true,
    "VALID_RESULT"
   ]
  ],
  "after_planned": [
   "REPEAT_EGFR_ACR_3MO"
  ]
 },
 "D9_constraint_rule_keyerror": {
  "before_evidence_deps_b05": "KeyError ('t2d04a', 'ONT-REQ-INITIATE-metformin:-on_metformin=>do:INITIATE:metformin')",
  "after": "OK"
 }
}
```

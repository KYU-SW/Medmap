# BASE-04 잔여 결함 재현·수정(BASE-05)

재현 스크립트 `repro/repro_base04_defects.py` → `outputs/repro_b05.json`(합성 입력, 수정 전·후 코드에 같은 입력).

```json
{
 "note": "합성 입력만. before = 수정 전 코드 경로, after = BASE-05 수정",
 "avail_v2_vs_v3": {
  "D1_first_index_only": {
   "input": "RETRO 틀: +1h 1.0, +60h 1.0, +70h 1.5",
   "before_v2_RETRO_48H": false,
   "after_v3_RETRO_48H": true,
   "expected": true
  },
  "D2_g_category_during_rapid_change": {
   "input": "1.0 안정 200일 → +5h 2.0(10h 전 1.0 대비 +1.0)",
   "before_v2_G": true,
   "after_v3_G": false,
   "expected": false
  },
  "D3_all_records_vs_frame": {
   "input": "퇴실(틀 끝) 이후 UACR 1건만",
   "before_v2_ED24_A": true,
   "after_v3_ED24_A": false,
   "after_v3_ALLREC_A": true,
   "expected_frame_A": false
  },
  "D4_electrolytes_any_vs_all": {
   "input": "나트륨 1종만",
   "before_v2_F": true,
   "after_v3_F_ANY": true,
   "after_v3_F_ALL4": false,
   "expected_all4": false
  },
  "D5_egfr_record_vs_interpretable": {
   "input": "보고 eGFR: 단위 없음 1 + '>60' 1",
   "before_v2_EGFR_REPORTED_group_E": true,
   "before_v2_CKD_DETAIL_EGFR_REPORTED": false,
   "after_v3": {
    "RECORD_IN_FRAME": true,
    "NUMERIC_INTERPRETABLE": false,
    "LOWER_BOUND_ONLY": true,
    "UNIT_MISSING": true
   }
  }
 },
 "D6_exact_event_id": {
  "input": "원본 사건 K_c2:raw(200일 전) 와 KK_c2:raw(−4h) — 'K_c2:raw' 는 'KK_c2:raw' 의 부분 문자열",
  "predicate_before": true,
  "predicate_after": false,
  "before_K_c2_interp_literals": [
   "aki_scr_ge_1_5x_baseline_7d",
   "aki_scr_ge_1_5x_retrospective_baseline",
   "aki_scr_rise_ge_0_3_48h",
   "aki_scr_stage_ge_2",
   "aki_scr_stage_ge_3",
   "egfr_cat_G1",
   "egfr_cat_G2",
   "egfr_cat_G3a",
   "egfr_cat_G3b",
   "egfr_cat_G4",
   "egfr_cat_G5",
   "egfr_latest_lt_60",
   "kidney_marker_abnormal_chronicity_unproven",
   "scr_not_steady_state",
   "scr_result_available"
  ],
  "after_K_c2_interp_literals": [
   "scr_not_steady_state",
   "scr_result_available"
  ],
  "after_KK_c2_interp_literals": [
   "aki_scr_ge_1_5x_baseline_7d",
   "aki_scr_ge_1_5x_retrospective_baseline",
   "aki_scr_rise_ge_0_3_48h",
   "aki_scr_stage_ge_2",
   "aki_scr_stage_ge_3",
   "egfr_cat_G1",
   "egfr_cat_G2",
   "egfr_cat_G3a",
   "egfr_cat_G3b",
   "egfr_cat_G4",
   "egfr_cat_G5",
   "egfr_latest_lt_60",
   "kidney_marker_abnormal_chronicity_unproven",
   "scr_not_steady_state",
   "scr_result_available"
  ]
 },
 "D7_hypothesis_guard": {
  "C14": {
   "K_B04": {
    "fired": [
     "copd:CX01",
     "copd:CX02",
     "copd:CX03",
     "copd:CX04",
     "copd:CX05",
     "copd:CX06",
     "copd:copd:STATE:MM:COPD_EXACERBATION:HYPOTHESIS"
    ],
    "self_support_violations": [
     [
      "copd:CX06",
      "sev:ECOPD_MODERATE_OR_SEVERE"
     ]
    ]
   },
   "K_B05": {
    "fired": [
     "copd:CX01",
     "copd:CX02",
     "copd:CX03",
     "copd:CX04",
     "copd:CX05",
     "copd:copd:STATE:MM:COPD_EXACERBATION:HYPOTHESIS"
    ],
    "self_support_violations": []
   }
  },
  "C15": {
   "K_B04": {
    "fired": [
     "test_indirect:T1",
     "test_indirect:T2",
     "test_indirect:T3",
     "test_indirect:T4",
     "test_indirect:T5"
    ],
    "self_support_violations": [
     [
      "test_indirect:T3",
      "sup:MM:AKI"
     ],
     [
      "test_indirect:T4",
      "sev:TEST_SEVERITY"
     ]
    ]
   },
   "K_B05": {
    "fired": [
     "test_indirect:T1",
     "test_indirect:T2",
     "test_indirect:T5"
    ],
    "self_support_violations": []
   }
  },
  "b04_separation_changed": [
   "copd:MIG-R010",
   "copd:MIG-R011",
   "copd:MIG-R012",
   "copd:MIG-R013",
   "copd:MIG-R014"
  ],
  "b05_guard_changed": [
   "copd:copd:MIG-R010",
   "copd:copd:MIG-R011",
   "copd:copd:MIG-R012",
   "copd:copd:MIG-R013",
   "copd:copd:MIG-R014",
   "copd:CX06",
   "copd:CX08",
   "test_indirect:T3",
   "test_indirect:T4"
  ]
 },
 "D8_bound_text_lost_at_adapter": {
  "input": "보고 eGFR '>60' mL/min/1.73m2",
  "before_event_value": null,
  "before_contract_status": "NO_VALUE",
  "after_contract_status": "ABOVE_DETECTION"
 }
}
```

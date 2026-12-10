# 추가 확인 정보 항목 의료 근거·출처표(knowledge/info_items_b06.yaml 에서 생성)

| 항목 | 행동 종류 | 목적 | 해결 literal | 전제·의존 | 출처 | 위치 | 인용 대조 |
|---|---|---|---|---|---|---|---|
| PAST_SCR | RECORD_REVIEW | DIAGNOSIS,STAGING,DIFFERENTIAL | aki_scr_ge_1_5x_baseline_7d, aki_scr_stage_ge_2, aki_scr_stage_ge_3, egfr_persistent_lt_60_ge_3mo | - | KDIGO-AKI-2012 | Rec 2.1.1 p.8(pdf 11) 정의 — 7일 안 기저치 대비 1.5배 | FOUND |
| REPEAT_SCR | REPEAT_TEST | DIAGNOSIS,STAGING | aki_scr_rise_ge_0_3_48h, aki_scr_stage_ge_2, aki_scr_stage_ge_3, scr_not_steady_state | - | KDIGO-AKI-2012 | Rec 2.3.2 p.8(pdf 11) | FOUND |
| URINE_OUTPUT | RECORD_REVIEW | DIAGNOSIS,STAGING | aki_uo_lt_0_5_6h, aki_uo_lt_0_5_12h, aki_uo_lt_0_3_24h, aki_uo_anuria_12h |  필요:['BODY_WEIGHT'] | KDIGO-AKI-2012 | Rec 2.1.1·Table 2 p.8(pdf 11) | FOUND |
| BODY_WEIGHT | PHYSICAL_EXAM | INTERPRETATION | aki_uo_lt_0_5_6h, aki_uo_lt_0_5_12h, aki_uo_lt_0_3_24h | - | KDIGO-AKI-2012 | Table 2 — 소변량 기준 단위 mL/kg/h | NO_QUOTE(위치만) |
| PAST_EGFR | EXISTING_RESULT_REVIEW | DIAGNOSIS,STAGING,INTERPRETATION | egfr_persistent_lt_60_ge_3mo, egfr_latest_lt_60 | - | KDIGO-CKD-2024 | PP 1.1.3.1 pdf 34(만성성 확인 — 과거 측정 검토) | FOUND |
| REPEAT_EGFR_ACR_3MO | REPEAT_TEST | DIAGNOSIS | egfr_persistent_lt_60_ge_3mo, acr_ge_30_mg_g_persistent_ge_3mo |  3개월 뒤만 | KDIGO-CKD-2024 | PP 1.1.3.1(vi)·1.1.1.2 pdf 34 | FOUND |
| UACR | URINE_TEST | DIAGNOSIS,STAGING | acr_cat_A1, acr_cat_A2, acr_cat_A3, acr_ge_30_mg_g_persistent_ge_3mo | - | KDIGO-CKD-2024 | PP 1.1.1.1 pdf 34(C32) · PP 1.3.1.2 | NO_QUOTE(위치만) |
| URINALYSIS_SEDIMENT | URINE_TEST | CAUSE | cause_suspected_intrinsic_kidney_disease | {'any_true': ['cause_suspected_intrinsic_kidney_disease'], 'or_rule_fired': ['aki_b03:A22']} | KDIGO-AKI-2012 | Table 5 p.22(pdf 25) — 사구체신염·혈관염·간질성 신염 의심 시 요침사·혈청·혈액 검사(A22) | NO_QUOTE(위치만) |
| VOLUME_STATUS | PHYSICAL_EXAM | CAUSE | cause_suspected_kidney_hypoperfusion | {'rule_fired': ['aki_b03:A20']} | KDIGO-AKI-2012 | Rec 2.1.3 p.8(pdf 11) | FOUND |
| MEDICATION_HISTORY | MEDICATION_RECORD | CAUSE,SAFETY | nephrotoxic_drug_exposure, iodinated_contrast_administered, on_metformin | {'rule_fired_any': ['aki_b03:A20'], 'or_literal_true': ['egfr_lt_45', 'egfr_lt_30']} | KDIGO-CKD-2024 | Chapter 4 medication review(Figure 46 주변) | FOUND |
| DIALYSIS_HISTORY | RECORD_REVIEW | STAGING,INTERPRETATION | krt_initiated | - | KDIGO-AKI-2012 | Table 2 — 3단계 '신대체요법 시작' | NO_QUOTE(위치만) |
| OBSTRUCTION_HISTORY | PATIENT_QUESTION | CAUSE | cause_suspected_urinary_obstruction | {'rule_fired': ['aki_b03:A20']} | KDIGO-AKI-2012 | Table 5 p.22(pdf 25) Urinary tract obstruction | NO_QUOTE(위치만) |
| KIDNEY_ULTRASOUND | IMAGING | CAUSE | - | {'any_true': ['cause_suspected_urinary_obstruction'], 'or_rule_fired': ['aki_b03:A23']} | KDIGO-AKI-2012 | Table 5 p.22(pdf 25) — Kidney ultrasound | NO_QUOTE(위치만) |
| ELECTROLYTES_ACIDBASE | BLOOD_TEST | SAFETY,STAGING | potassium_above_lab_ref, bicarbonate_below_lab_ref | {'any_state': ['state:MM:AKI_CRITERIA_MET', 'state:MM:CKD_PRESENT']} | KDIGO-AKI-2012 | Chapter 5.1(용질 불균형 — azotemia·hyperkalemia·acidosis) | FOUND |
| SCR_BEFORE_CONTRAST | BLOOD_TEST | SAFETY | scr_result_available | - | KDIGO-AKI-2012 | renal_safety_b03 SF02 출처(Rec 4.2.1 p.10) | NO_QUOTE(위치만) |
| PENDING_RESULT | EXISTING_RESULT_REVIEW | INTERPRETATION | - | - | B06-POLICY | BASE-06 지시 — 결과 대기 검사는 즉시 반복 권고하지 않음 | NO_QUOTE(위치만) |
| LAB_REPORT_REVIEW | EXISTING_RESULT_REVIEW | INTERPRETATION | - | - | B06-POLICY | labresult_b04 계약 상태(UNIT_UNKNOWN 등) — 해석 불가 값은 새 검사보다 원 보고 확인이 먼저 | NO_QUOTE(위치만) |

비용·시간·침습성: 출처 있는 값 없음 → 모두 미확인(순위에 쓰지 않음). 행동 종류 순서 근거: BASE-06 지시 '이미 검사 결과가 존재한다면 우선 해당 결과를 활용' + 기존 정보 재사용 우선. 새 검사들(URINE·BLOOD·REPEAT·IMAGING) 사이 순서는 비용·침습성 출처가 없어 동순위로 표시(목록 순서는 결정적 표시용일 뿐 우열 아님)

안전성 맥락: t2d04a:M07 → 메트포르민 계속 금지(eGFR <30)(필요 ['on_metformin']); t2d04a:M06 → 메트포르민 시작 금지(eGFR <30)(필요 ['dx_t2d', 'on_metformin']); t2d04a:M05 → 메트포르민 이득·위험 재검토(eGFR 30–45)(필요 ['on_metformin'])

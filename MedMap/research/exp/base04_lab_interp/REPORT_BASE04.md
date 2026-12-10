# MedMap BASE-04 — 범용 검사 결과 해석 + 실제 데이터 적용 기반 최종 보고서

작성 2026-11-29. 단일 에이전트. TRACK A(`exp/base04_lab_interp/`, 결함 수정: `exp/base03_renal_knowledge/`·`exp/base02_integration/bridge.py`). **자체 검증(독립 검증 아님).** 합성 입력만 엔진에 넣음. 커밋 없음. 제품·팀 앱·TRACK B·C 수정 없음. 새 엔진·환자 그래프 없음.

## 0. 상태 분리

| 단계 | 판정 | 근거 |
|---|---|---|
| 합성 구현 | **완료** | BASE-04 시험 39개 통과, 가용성 v2 시험 16개 통과, 변이 21/21 검출 |
| 실제 환자 적용 | **가용성 확인까지(진단 적용·성능 아님)** | 사용자 승인(프로젝트 기록 경로) 후 RUN_B04AVAIL_02 실행·공개 가림·역산 점검 — docs/AVAIL_RESULT_B04.md. 실환자에 진단 규칙을 적용한 결과는 없음 |
| 전문가 검증 | **없음** | 임상 검수 전 |

## 1. BASE-03 결함 재현·수정

`docs/REPRO_FIX_B04.md`: GPT 지적 6건(G1~G6) 수정 전 재현 6/6 → 수정 후 해소 6/6, 가용성 집계 6건(GPT 5 + 로더) 재현 6/6 → v2 해소 6/6. G7 은 가용성 항목과 같은 결함.
BASE-03 시험 49개·BASE-02 시험 20개 수정 후 통과(기존 시험 유지).

## 2. 공통 검사 결과 계약

`labresult_b04.py` — 기존 R1EvidenceV2·md04 Event 형식은 그대로 두고 부족한 필드(표준명·표준 단위·표준 값·검체·정성 범주·검출 한계·파생 근거·적용 제한·세부 상태)를 LabResult 로 표현, 엔진 사건 provenance 로 전달. 결과 상태 12종(RESULTED·QUALITATIVE·BELOW/ABOVE_DETECTION·PENDING·NO_VALUE·UNIT_UNKNOWN·UNIT_INCOMPATIBLE·METHOD_UNKNOWN·INVALID_INPUT·CORRECTED·UNINTERPRETABLE) + 표시(REFERENCE_UNKNOWN·REFERENCE_INVALID·EXTREME_VALUE_REVIEW·CODE_NAME_MISMATCH·SPECIMEN_MISMATCH·DERIVED). 검사값 없음·대기·해석 불가 → 엔진 사건 PRESENT 아님(음성·정상 아님). 검사실 참고범위(LAB_ONLY)·질병 기준(criteria, 출처)·표시 경계(OPDEF) 분리.

## 3. 단위·값 검증

`knowledge/lab_catalog_b04.yaml`(검사 29개) + `docs/LAB_EVIDENCE_TABLE.md`. 변환은 UCUM 2.2(접두어·L·eq·[lb_av]) 또는 KDIGO 수치쌍(크레아티닌 88.4)만. UACR mg/g↔mg/mmol·BUN↔요소·포도당·HbA1c·Hb 몰 단위는 변환하지 않음(근거 없음). 0·음수·NaN·무한대·숫자 아님 = INVALID_INPUT, 극단값은 표시만(삭제 안 함).

## 4. eGFR 계산·선택

`egfr_b04.py`(정규화 후 lib_07 — μmol/L 지원) + `renal_interp.select_egfr`(해석 가능 후보 중 관측 시각 최신, 계산값 자동 우선 없음, 같은 시각 범주 충돌 = UNCERTAIN, 선택 이유·후보 출력). 식 우선순위(MDRD 대 CKD-EPI 2021)는 원문 근거를 못 찾아 두지 않음(KDIGO 2024 pdf 29 의 2021 식 언급은 예후 분석 설명). 18세 미만·비식별 ≥91·성별 없음 계산 안 함. eGFR ≠ CrCl.

## 5. 반복·시간 변화(공통)

`lab_trend_b04.py` — 중복(같은 원본) 병합, 같은 시각 충돌 구간, 방법 다르면 NOT_COMPARABLE, 변화량·비율·간격·방향, 지속(사이 정상이면 끊김, 중간 측정 없음 표시), 일시·반복 이상. AKI 소급 기저치(KDIGO Case F) = 지표 이후 7일 안 회복값, 판단 시점에 가용해진 뒤에만(시험 test_retrospective_baseline_only_after_available).

## 6. 정성 요검사

카탈로그 척도(요 단백·요 혈액 딥스틱, 요 RBC·WBC 구간 보존, 비중, 침사 원문 보존). 1+ 이상 양성·Trace UNCERTAIN(B04-OPDEF), 연속 수치 변환 금지, 딥스틱 ≠ UACR. 규칙: 딥스틱 양성 → 정량 확인(PP 1.3.1.2, L01), 같은 날 혈뇨 → ACR 해석 제한(Table 16, L02).

## 7. 신기능 관련 검사·확장성

전해질·BUN·혈액가스 = 검사실 참고범위 해석만, 중탄산 <18 mmol/l(CKD 성인, 화학 검사만) → 산증 치료 '고려'(PP 3.10.1, L03), 칼륨 = 검체 보존(PP 3.11.1.1), 혈액가스 판정 NOT_EXECUTABLE. 확장: 포도당·HbA1c·Hb·ALT·AST·트로포닌·D-dimer 는 카탈로그만으로 처리(질병 규칙 없음, 트로포닌·D-dimer 는 방법·기준 체계 없으면 METHOD_UNKNOWN·UNIT_INCOMPATIBLE). 새 검사 추가 = 카탈로그 한 항목, 핵심 코드 수정 0줄(시험 test_new_concept_by_catalog_only — LACTATE). 검사별 기능(딥스틱 양성 경계·중탄산 방법·AKI 소급)은 lab_interp_b04 에 분리.

## 8. 의사 가설 처리·MIG-R010 검토

의사 가설 사건 = 입력 시각에 가용(G4), 철회·수정은 입력 시각 이후만, 미래 입력 제외. 가설 TRUE 여도 지지 결론 없음(시험). PE 회귀: 가설 시각 처리 전후 PE 판단 변화 0건(사례 2개). MIG-R010 검토: `state:MM:COPD_EXACERBATION` 은 가설 규칙 하나로만 만들어지는데, 소견 원인 설명 규칙 MIG-R010~R014(호흡곤란·호흡수·심박·SpO₂·흉통 → COPD 악화로 설명, expl)가 이 상태를 조건으로 씀 = 가설이 소견 원인을 확정. 최소 수정(engine_b04.separate_hypothesis_states): 가설로만 생기는 상태를 진단 지지·원인 설명 규칙(expl·sup·cue·rec·weak)의 조건에서 '근거 기반 상태'로 분리 — 감별 검사 권고(CX01–05)·중증도(CX06)·위험 맥락(CX08)은 유지(검토 대상 선택). 수정 후 COPD 악화 가설 사례 새 발화 = copd:CX01, copd:CX02, copd:CX03, copd:CX04, copd:CX05, copd:copd:STATE:MM:COPD_EXACERBATION:HYPOTHESIS(MIG 없음), COPD 판단 변화 False. 04A 실험 가설 사례 2개(CP02·CP04)에서 같은 설명 규칙이 빠짐(의도된 변화 — R1 차이). CX06(가설 조건부 중증도)·CX08(가설 조건부 PE 위험 맥락)은 지지 결론은 아니나 검토 필요 항목으로 남김.

## 9. 실제 데이터 가용성·승인 체계

승인 체계 정정(공식 규정 원문·과도 조건·수정·유지 조건·확인/미확인): `docs/GOVERNANCE_CORRECTION_B04.md`, 이력 `exp/project_governance/CHANGE_LOG.md`. 가용성 결과(단계 A~H·ED24 대 RETRO·AKI·CKD 세부·v1 대 v2): `docs/AVAIL_RESULT_B04.md`. BASE-03-AVAIL 공개 결과는 v1 결함 포함 — 진단 가능률로 해석 금지. 추가 자료: `docs/ADDITIONAL_DATA_B04.md`.

## 10. 전체 흐름(요구 §14)

사례(합성, `outputs/flow_case_b04.json`): 원본 검사 사건 14 — 원본 보존 14 · 표준 연결 14 · 해석 가능 14 · 규칙 소비 7 · 판단 기여 3 · 안전성 기여 3. 사건별 해석 literal·소비 규칙·기여 구분 출력.

## 11. 회귀·변이

R1 04A 합성 29사례 기존 모듈 판단·발화·행동 K_B03 대 K_B04 동일 27/29. R3 BASE-03 사례 12개 시점 중 판정 동일 11, 차이 ['I@+0h'] (μmol/L 크레아티닌 eGFR 계산 가능해짐 — G6 의도된 변화).

| 폴더 | 시험 | 개수 | 결과 |
|---|---|---|---|
| exp_do04a_knowledge_extension | test_04a.py | 15 | OK |
| exp_do04b_fix | test_fix.py | 30 | OK |
| exp_do04b_fix | test_fix_review.py | 9 | OK |
| exp_do04_patient_kg_reasoning | test_md04.py | 20 | OK |
| exp_do02b_ontology | test_*.py | 88 | OK |
| exp_do03a_r1 | test_*.py | 78 | OK |
| exp_do08_diag_perf | test_08*.py | 21 | OK |

| 변이 | 검출 | 실패한 시험(일부) |
|---|---|---|
| M01_umol_conversion_dropped | 예 | test_G6_egfr_from_umol, test_creatinine_conversions, test_mixed_units_repeat_in_engine |
| M02_zero_creatinine_accepted | 예 | test_5_zero_and_nan_scr_invalid, test_G3_zero_creatinine_no_crash, test_value_edge_cases |
| M03_egfr_prefer_calculated(BASE-03_G1) | 예 | test_G1_latest_lab_egfr_over_old_calculated, test_same_time_same_category_and_conflict |
| M04_acr_single_threshold(BASE-03_G2) | 예 | test_G2_uacr_each_unit_own_threshold |
| M05_hypothesis_untimed(BASE-03_G4) | 예 | test_G4_hypothesis_available_and_true_in_engine, test_copd_exacerbation_hypothesis_selects_review_but_does_not_explain_findings |
| M06_cause_tests_unconditional(BASE-03_G5) | 예 | test_G5_cause_tests_only_with_suspicion |
| M07_egfr_mgdl_only(BASE-03_G6) | 예 | test_evidence_layers |
| M08_dipstick_trace_positive | 예 | test_dipstick_categories |
| M09_bicarbonate_threshold_18_to_19 | 예 | test_bicarbonate_rule_ckd_adult_chemistry_only |
| M10_blood_gas_co2_as_chemistry | 예 | test_bicarbonate_rule_ckd_adult_chemistry_only |
| M11_retro_uses_unavailable_values | 예 | test_retrospective_baseline_only_after_available |
| M12_trend_no_dedupe | 예 | test_duplicate_vs_repeat |
| M13_method_mismatch_ignored | 예 | test_method_mismatch_not_compared |
| M14_no_value_as_zero | 예 | test_4_empty_electrolytes_not_counted, test_value_edge_cases |
| M15_extreme_value_deleted | 예 | test_value_edge_cases |
| M16_unit_unknown_assumed_canonical | 예 | test_value_edge_cases |
| M17_code_name_mismatch_ignored | 예 | test_code_name_and_specimen_mismatch |
| M18_avail_future_storetime_counted | 예 | test_2_baseline_without_storetime_not_counted, test_G7_availability_v2_covered |
| M19_avail_empty_value_counted | 예 | test_4_empty_electrolytes_not_counted, test_5_zero_and_nan_scr_invalid, test_qualitative_urinalysis |
| M21_hypothesis_state_explains_findings(MIG-R010) | 예 | test_copd_exacerbation_hypothesis_selects_review_but_does_not_explain_findings |
| M20_persistence_ignores_interim_normal | 예 | test_persistence_interim_normal_and_gap |

원문 인용 대조(lab_rules_b04): 6건 OK.

## 12. 구현하지 않은 기능·제한

`docs/LIMITS_B04.md`.

## 13. BASE-05 계획

`docs/BASE05_PLAN.md`.

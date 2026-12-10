# MedMap 연구 코드(공개판)

연구 실험 코드 전체를 원래 폴더 구조 그대로 둔 곳입니다(엔진들이 서로를 옆 폴더 경로로 불러오므로 구조를 바꾸지 않았습니다).
주차별 기록(`MedMap/weekNN_*`)은 각 실험의 설명·결과 요약이고, 이 폴더는 그 실험들의 최신 코드입니다.

## 바로 돌아가는 것과 자료가 있어야 도는 것

- **바로 실행(이 저장소만으로)**: 진단 검토 엔진(`exp/base11_combo` → `base10b_general` → … ) — 웹 상담 화면·의사 화면이 실제로 부르는 엔진. 시험: `MedMap/code/integration/tests`(GitHub Actions `app-tests`).
- **자료가 있어야 실행**: 아래 표의 "필요 자료" 칸이 있는 폴더. 자료는 이용 약정·라이선스 때문에 넣지 않았습니다. 코드는 평가·검토용으로 그대로 공개합니다.

| 필요 자료 | 이유 |
|---|---|
| MIMIC-IV · MIMIC-IV-Ext-PE · eICU · ER-REASON · MC-MED | PhysioNet 자격 약정(환자 단위 재배포 금지) |
| UMLS 지식 DB(B19, 약 1.65GB) | UMLS 라이선스(파생물 재배포 금지). 판단 검증 코어(jv87)는 개념 식별에 이 DB 를 쓴다 — 웹 `#/verify` 공개판은 같은 3값 논리 공개 코어(`demo/medmap_demo`)로 대신 계산 |
| 지침 원문 | 저작권. 대신 **인용 검증 장부**(`exp/base10b_general/knowledge/quote_ledger.json`: 원문에서 확인된 인용문의 SHA-256 만)로 같은 판정 — 만든 도구 `exp/base10b_general/tools/build_quote_ledger.py` |

## 공개 처리 규칙(자동 검사, 88회차)

- 넣은 것: `.py`·`.md`·`.yaml`·`.json`(작은 설정·지식)·`.sh` 등 코드와 문서. 빼낸 것: `outputs/`·`logs/`·`local_protected/`·`sources_local/`, 환자 행·진료 기록 원문·UMLS 원문 줄이 든 파일.
- 코드·지식 속 UMLS 개념 번호(CUI)와 SNOMED CT ID 는 `CUI_REDACTED`·`SNOMED_REDACTED` 로 가렸습니다(엔진은 MM 코드로 판단하므로 동작에 영향 없음 — 원본 엔진과 출력 동일 확인).
- 개인 PC 경로는 `~` 로 바꾸고 `os.path.expanduser` 로 감싸 의미를 유지했습니다.
- 실제 자료(MIMIC 등) 보고서 중 11 미만 칸이 있을 수 있는 105개는 사람 검토 전까지 제외했습니다: `exp/EXCLUDED_FROM_PUBLIC.tsv`.

## 폴더 목록

### 판단 검증 코어(의사 판단 검증, 최신)

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`jv84_20261207`](exp/jv84_20261207/) | 65 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`jv85_20261207`](exp/jv85_20261207/) | 86 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, 지침 원문 |
| [`jv85_baseline_src_20261207`](exp/jv85_baseline_src_20261207/) | 65 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`jv86_20261208`](exp/jv86_20261208/) | 122 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, UMLS 지식 DB(B19), 지침 원문 |
| [`jv86_regression_20261209_r1`](exp/jv86_regression_20261209_r1/) | 113 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, UMLS 지식 DB(B19), 지침 원문 |
| [`jv87_20261209`](exp/jv87_20261209/) | 147 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, UMLS 지식 DB(B19), 지침 원문 |
| [`jv_integrated_20261207`](exp/jv_integrated_20261207/) | 13 | MIMIC-IV, MC-MED |
| [`jv_v02_20261207`](exp/jv_v02_20261207/) | 50 | MIMIC-IV, MIMIC-IV-Ext-PE |

### 진단 검토 엔진(지침 기준 CDSS, 상담·의사 화면이 씀)

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`base01_audit`](exp/base01_audit/) | 0 | 없음 |
| [`base02_integration`](exp/base02_integration/) | 14 | MIMIC-IV |
| [`base03_renal_knowledge`](exp/base03_renal_knowledge/) | 21 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`base04_lab_interp`](exp/base04_lab_interp/) | 22 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`base05_dx_review`](exp/base05_dx_review/) | 20 | 없음 |
| [`base06_info_select`](exp/base06_info_select/) | 19 | 없음 |
| [`base07a_real_eval`](exp/base07a_real_eval/) | 10 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`base07b2_aki_state`](exp/base07b2_aki_state/) | 12 | MIMIC-IV |
| [`base07b2_fix_eval`](exp/base07b2_fix_eval/) | 6 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`base07b_public_eval`](exp/base07b_public_eval/) | 22 | MIMIC-IV, MIMIC-IV-Ext-PE, eICU, ER-REASON |
| [`base08_cdss`](exp/base08_cdss/) | 8 | MIMIC-IV, eICU |
| [`base09_general`](exp/base09_general/) | 16 | 지침 원문 |
| [`base10a_general`](exp/base10a_general/) | 28 | MIMIC-IV, ER-REASON, 지침 원문 |
| [`base10b_general`](exp/base10b_general/) | 40 | MIMIC-IV, ER-REASON, 지침 원문 |
| [`base11_combo`](exp/base11_combo/) | 21 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, 지침 원문 |
| [`base12_eval_design`](exp/base12_eval_design/) | 15 | MIMIC-IV, MIMIC-IV-Ext-PE, 지침 원문 |
| [`base12_fn_reaudit`](exp/base12_fn_reaudit/) | 1 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`base12d_ddxplus`](exp/base12d_ddxplus/) | 9 | 지침 원문 |
| [`base12e_aki`](exp/base12e_aki/) | 6 | MIMIC-IV |
| [`base12f_novelty`](exp/base12f_novelty/) | 2 | 없음 |
| [`base13_restructure`](exp/base13_restructure/) | 4 | MIMIC-IV, ER-REASON |
| [`base14_eval`](exp/base14_eval/) | 8 | MIMIC-IV |
| [`base15_eval`](exp/base15_eval/) | 7 | MIMIC-IV, UMLS 지식 DB(B19) |
| [`base16_eval`](exp/base16_eval/) | 14 | MIMIC-IV, eICU, UMLS 지식 DB(B19) |
| [`base17_eval`](exp/base17_eval/) | 18 | MIMIC-IV, eICU |
| [`base18_eval`](exp/base18_eval/) | 13 | MIMIC-IV, eICU, UMLS 지식 DB(B19) |
| [`base19_engine`](exp/base19_engine/) | 42 | MIMIC-IV, eICU, MC-MED, UMLS 지식 DB(B19) |
| [`base19_eval`](exp/base19_eval/) | 26 | MIMIC-IV, MIMIC-IV-Ext-PE, eICU, ER-REASON, MC-MED, UMLS 지식 DB(B19) |

### UMLS 지식 그래프 엔진(B19)

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`b19_final_repair_20261206`](exp/b19_final_repair_20261206/) | 49 | MIMIC-IV, eICU, MC-MED, UMLS 지식 DB(B19) |
| [`b19_freq_20261206`](exp/b19_freq_20261206/) | 8 | 없음 |
| [`b19_review_suff_20261206`](exp/b19_review_suff_20261206/) | 5 | 없음 |
| [`b19fp_engine_20261206`](exp/b19fp_engine_20261206/) | 42 | MIMIC-IV, eICU, MC-MED, UMLS 지식 DB(B19) |
| [`b19fq_engine_20261206`](exp/b19fq_engine_20261206/) | 42 | MIMIC-IV, eICU, MC-MED, UMLS 지식 DB(B19) |
| [`b19fr_engine_20261206`](exp/b19fr_engine_20261206/) | 42 | MIMIC-IV, eICU, MC-MED, UMLS 지식 DB(B19) |

### 다질환·온톨로지·시간 처리 실험(EXP-DO)

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`exp_do01_overshadowing`](exp/exp_do01_overshadowing/) | 12 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`exp_do01b_coexistence`](exp/exp_do01b_coexistence/) | 16 | 없음 |
| [`exp_do02_common`](exp/exp_do02_common/) | 3 | 없음 |
| [`exp_do02a_temporal_extraction`](exp/exp_do02a_temporal_extraction/) | 20 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, MC-MED |
| [`exp_do02b_ontology`](exp/exp_do02b_ontology/) | 23 | MIMIC-IV, MIMIC-IV-Ext-PE, MC-MED, UMLS 지식 DB(B19) |
| [`exp_do03a_multidisease`](exp/exp_do03a_multidisease/) | 21 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON, MC-MED |
| [`exp_do03a_r1`](exp/exp_do03a_r1/) | 23 | MIMIC-IV, MIMIC-IV-Ext-PE, MC-MED, UMLS 지식 DB(B19) |
| [`exp_do04_patient_kg_reasoning`](exp/exp_do04_patient_kg_reasoning/) | 28 | UMLS 지식 DB(B19) |
| [`exp_do04_r1`](exp/exp_do04_r1/) | 7 | MIMIC-IV, MIMIC-IV-Ext-PE, MC-MED |
| [`exp_do04_r1_step3`](exp/exp_do04_r1_step3/) | 28 | MIMIC-IV, MIMIC-IV-Ext-PE, eICU, ER-REASON, MC-MED |
| [`exp_do04a_knowledge_extension`](exp/exp_do04a_knowledge_extension/) | 8 | MIMIC-IV-Ext-PE |
| [`exp_do04b_fix`](exp/exp_do04b_fix/) | 14 | 없음 |
| [`exp_do04b_optimization`](exp/exp_do04b_optimization/) | 14 | 없음 |
| [`exp_do04b_step3a`](exp/exp_do04b_step3a/) | 8 | 없음 |
| [`exp_do04b_temporal`](exp/exp_do04b_temporal/) | 13 | 없음 |
| [`exp_do04b_temporal_r2`](exp/exp_do04b_temporal_r2/) | 14 | 없음 |
| [`exp_do05_step4`](exp/exp_do05_step4/) | 5 | MIMIC-IV, MIMIC-IV-Ext-PE, ER-REASON |
| [`exp_do06_utilization`](exp/exp_do06_utilization/) | 7 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`exp_do07_timing_cohort`](exp/exp_do07_timing_cohort/) | 8 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`exp_do08_diag_perf`](exp/exp_do08_diag_perf/) | 12 | MIMIC-IV, MIMIC-IV-Ext-PE, MC-MED |

### 하이브리드 재평가 엔진

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`hybrid_reassessment_v1`](exp/hybrid_reassessment_v1/) | 12 | ER-REASON |
| [`hybrid_reassessment_v2`](exp/hybrid_reassessment_v2/) | 34 | 없음 |
| [`hybrid_reassessment_v3`](exp/hybrid_reassessment_v3/) | 8 | 없음 |
| [`hybrid_reassessment_v4`](exp/hybrid_reassessment_v4/) | 8 | 없음 |
| [`hybrid_reassessment_v5_0`](exp/hybrid_reassessment_v5_0/) | 5 | 지침 원문 |
| [`hybrid_reassessment_v5_1`](exp/hybrid_reassessment_v5_1/) | 11 | 없음 |
| [`hybrid_reassessment_v5_2a`](exp/hybrid_reassessment_v5_2a/) | 12 | 없음 |
| [`hybrid_reassessment_v5_2a1`](exp/hybrid_reassessment_v5_2a1/) | 12 | 없음 |
| [`hybrid_reassessment_v5_2a2`](exp/hybrid_reassessment_v5_2a2/) | 12 | 없음 |
| [`hybrid_reassessment_v5_2b_p0`](exp/hybrid_reassessment_v5_2b_p0/) | 3 | 없음 |
| [`hybrid_reassessment_v5_2b_research`](exp/hybrid_reassessment_v5_2b_research/) | 13 | 없음 |

### 검증 코어(v0.1~v0.3)

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`verify_core_20261206`](exp/verify_core_20261206/) | 12 | 없음 |
| [`verify_core_v02_20261206`](exp/verify_core_v02_20261206/) | 22 | 없음 |
| [`verify_core_v03_20261206`](exp/verify_core_v03_20261206/) | 35 | MIMIC-IV, MIMIC-IV-Ext-PE, eICU, ER-REASON, MC-MED |

### 기타 연구

| 폴더 | 파이썬 파일 | 필요 자료 |
|---|---|---|
| [`algo_survey_b19_80th_20261205`](exp/algo_survey_b19_80th_20261205/) | 2 | UMLS 지식 DB(B19) |
| [`audit_b19_80th_20261205`](exp/audit_b19_80th_20261205/) | 2 | MIMIC-IV, UMLS 지식 DB(B19) |
| [`diagagent_b16_matched`](exp/diagagent_b16_matched/) | 12 | 없음 |
| [`diagagent_basd_matched`](exp/diagagent_basd_matched/) | 2 | 없음 |
| [`exp01b_graph_engine`](exp/exp01b_graph_engine/) | 22 | UMLS 지식 DB(B19) |
| [`exp02_mimic_graph`](exp/exp02_mimic_graph/) | 21 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`exp03_reassessment`](exp/exp03_reassessment/) | 31 | MIMIC-IV-Ext-PE |
| [`exp04_reassessment_eval`](exp/exp04_reassessment_eval/) | 2 | 없음 |
| [`ideal_bench_20261207`](exp/ideal_bench_20261207/) | 20 | MC-MED |
| [`intake_mapper_v1`](exp/intake_mapper_v1/) | 0 | 없음 |
| [`intake_mapper_v1_1`](exp/intake_mapper_v1_1/) | 0 | 없음 |
| [`intake_mapper_v1_2`](exp/intake_mapper_v1_2/) | 0 | 없음 |
| [`main_ai`](exp/main_ai/) | 33 | MIMIC-IV, MIMIC-IV-Ext-PE, UMLS 지식 DB(B19) |
| [`medmap_er_reason_baselines`](exp/medmap_er_reason_baselines/) | 5 | ER-REASON |
| [`medmap_er_reason_error_audit`](exp/medmap_er_reason_error_audit/) | 5 | ER-REASON |
| [`medmap_er_reason_ordinal`](exp/medmap_er_reason_ordinal/) | 6 | ER-REASON |
| [`medmap_er_reason_pilot`](exp/medmap_er_reason_pilot/) | 6 | ER-REASON |
| [`medmap_er_reason_public_safe_v3`](exp/medmap_er_reason_public_safe_v3/) | 2 | ER-REASON |
| [`medmap_final_demo`](exp/medmap_final_demo/) | 12 | ER-REASON |
| [`medmap_graph_shift_pilot`](exp/medmap_graph_shift_pilot/) | 9 | MIMIC-IV, MIMIC-IV-Ext-PE, eICU, ER-REASON |
| [`medmap_model_root_cause`](exp/medmap_model_root_cause/) | 5 | ER-REASON |
| [`medmap_research_redesign`](exp/medmap_research_redesign/) | 0 | 없음 |
| [`perf_baseline`](exp/perf_baseline/) | 0 | 없음 |
| [`project_governance`](exp/project_governance/) | 2 | MIMIC-IV, MIMIC-IV-Ext-PE |
| [`step10_hsdn`](exp/step10_hsdn/) | 1 | UMLS 지식 DB(B19) |
| [`step11_external_expansion`](exp/step11_external_expansion/) | 4 | UMLS 지식 DB(B19) |
| [`step11_external_expansion_before_umls`](exp/step11_external_expansion_before_umls/) | 0 | 없음 |
| [`step12_high_confidence_error`](exp/step12_high_confidence_error/) | 1 | 없음 |
| [`step13_aprime`](exp/step13_aprime/) | 1 | 없음 |
| [`step13b_external_verifier`](exp/step13b_external_verifier/) | 1 | UMLS 지식 DB(B19) |
| [`step14_value_context_recovery`](exp/step14_value_context_recovery/) | 2 | UMLS 지식 DB(B19) |
| [`step15_disease_profile_pilot`](exp/step15_disease_profile_pilot/) | 2 | UMLS 지식 DB(B19) |
| [`step15_v2_blind_profile`](exp/step15_v2_blind_profile/) | 8 | UMLS 지식 DB(B19), 지침 원문 |
| [`step15_v2_evaluation`](exp/step15_v2_evaluation/) | 2 | 없음 |
| [`step15_v2_evaluation_fix`](exp/step15_v2_evaluation_fix/) | 2 | 없음 |
| [`step16a_next_information`](exp/step16a_next_information/) | 5 | 없음 |
| [`step16b_next_information_validation`](exp/step16b_next_information_validation/) | 4 | 없음 |
| [`step1_explore`](exp/step1_explore/) | 1 | 없음 |
| [`step2_3_workingdx`](exp/step2_3_workingdx/) | 1 | 없음 |
| [`step5_7_discrepancy`](exp/step5_7_discrepancy/) | 1 | 없음 |
| [`step8_mapping`](exp/step8_mapping/) | 3 | UMLS 지식 DB(B19) |
| [`step9_external_knowledge`](exp/step9_external_knowledge/) | 2 | UMLS 지식 DB(B19) |

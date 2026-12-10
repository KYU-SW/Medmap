# MedMap BASE-05 — 의사 잠정 진단 검토 기능 최종 보고서

작성 2026-11-30. 단일 에이전트(서브에이전트 없음). TRACK A(`exp/base05_dx_review/`, 결함 수정 1곳: `exp/base04_lab_interp/engine_b04.py` assess_b04 — 원본 `outputs/base04_before_fix/`). **합성 입력만, 자체 검증(독립 전문가 검증 아님).** 실데이터·TEST·봉인 폴더 접근 없음. 제품·TRACK B·C 수정 없음. 새 추론 엔진·복합질환 알고리즘 없음. 커밋 없음.

## 0. 상태

| 단계 | 판정 | 근거 |
|---|---|---|
| 합성 구현 | 완료 | BASE-05 시험 37개 OK, 변이 20/20 검출, 출력 계약 위반 0건 |
| 실제 환자 적용 | 없음 | 실데이터 미실행(준비 문서만 — docs/REAL_DATA_PREP_B05.md) |
| 전문가 검증 | 없음 | 기대값 = 연구자 KDIGO 손 계산(tests/expected_b05.yaml) |

## 1. BASE-04 잔여 결함 수정(docs/REPRO_FIX_B05.md)

| 결함 | 수정 전(재현) | 수정 후 |
|---|---|---|
| D1 첫 지표 크레아티닌만 비교(RETRO 입원 중 AKI 누락) | 48h 비교 가능=False | True |
| D2 급격한 변화 중 CKD G 평가 가능 | G 가능=True | False |
| D3 전체 기록 vs 판단 시점(퇴실 뒤 UACR) | 틀 A=True | 틀 A=False, 전체 기록 ALLREC_A=True |
| D4 전해질 하나 vs 전체 | F=True | F_ANY=True, F_ALL4=False |
| D5 eGFR 기록 vs 해석 가능 | 그룹 E=True | {'RECORD_IN_FRAME': True, 'NUMERIC_INTERPRETABLE': False, 'LOWER_BOUND_ONLY': True, 'UNIT_MISSING': True} |
| D6 사건 ID 부분 문자열 | 'K_c2:raw'(200일 전) 해석 literal 15개(48h 기준 포함) | 2개(scr_not_steady_state, scr_result_available) |
| D7 가설 간접 경로·CX06·CX08 | C14 K_B04 위반 [['copd:CX06', 'sev:ECOPD_MODERATE_OR_SEVERE']] · C15 K_B04 위반 [['test_indirect:T3', 'sup:MM:AKI'], ['test_indirect:T4', 'sev:TEST_SEVERITY']] | 둘 다 위반 0(K_B05) |
| D8(이번에 발견) eGFR '>60' 원문이 어댑터에서 사라짐 | 계약 상태 NO_VALUE | ABOVE_DETECTION |

가용성 v3 는 `avail/avail_core_b05.py`(v2 동결 파일 무수정). 퇴실 이후 결과는 어떤 틀에도 포함하지 않으며, BASE05_PLAN 4번(RETRO 끝 = max(종료, 도착+24h))은 퇴실 뒤 결과를 넣을 수 있어 기각.

가설 차단 강화(`hyp_guard_b05.py`): 가설 의존 literal 을 고정점으로 계산(간접 경로 포함), 검토 대상 선택(do:·info) 외 결론(지지·설명·중증도·위험·근거 기반 상태)에서는 치환. BASE-04 치환 규칙 5개 → BASE-05 9개(시험 모듈 포함).

실데이터 표기(공개 release 본 단위·용어 표 기준): eGFR '>60'(단위 있음) → <60 아님·G3a–G5 아님·G1/G2 구분 불가 / 단위 없는 eGFR → 해석 불가 유지(정책 스위치 꺼짐) / 딥스틱 LGE=LARGE·>300·>=300·>600=3+ 이상, 근거 없는 숫자·MO·L 해석 불가 / UPCR 'Ratio' 해석 불가(차원 미확인).

## 2~8. 진단 검토·소견 대조·의존성·감별·미확인 정보·안전성·시간 재검토(합성 사례 결과)

| 사례 | 제목 | 가설 | 존재 상태 | 소견 범주(개수) | 모순 | 감별 후보 | 공존 검토 |
|---|---|---|---|---|---|---|---|
| C01@+0h | 일치: 의사 AKI, 48시간 0.5 상승(1단계) + 칼륨 상승 | MM:AKI | CRITERIA_MET | {'A': 2, 'B': 1} | - | - | - |
| C02@+0h | 기준 미충족: 크레아티닌 변화 작음 + 소변량 정상 8시간 | MM:AKI | CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님) | {'C': 12} | - | - | - |
| C03@+0h | 정보 부족: 크레아티닌 1회 | MM:AKI | INSUFFICIENT_DATA | {'I': 1} | - | - | - |
| C04@+0h | 모순: 의사 'AKI 3단계' 주장 — 관측 1단계, 3단계 기준 모두 관측 미충족 | MM:AKI{'stage': 3} | CRITERIA_MET | {'D': 30} | ['RVK-D01'] | - | - |
| C05@+0h | 양립 비특이: AKI 충족 + BUN 상승·중탄산 감소(양립) + 헤모글로빈 감소(AKI 지식 없음) | MM:AKI | CRITERIA_MET | {'A': 2, 'B': 2, 'F': 1} | - | - | - |
| C06@+0h | CKD 의심 + 급격한 크레아티닌 상승(1.6 안정 200일 → 2.5) | MM:CKD | CHRONICITY_CRITERIA_MET | {'A': 4} | - | ['MM:AKI'] | - |
| C07@+0h | AKI 와 CKD 공존(둘 다 의사 가설) | MM:AKI | CRITERIA_MET | {'A': 2, 'I': 2} | - | - | ['MM:CKD'] |
| C07@+0h | AKI 와 CKD 공존(둘 다 의사 가설) | MM:CKD | CHRONICITY_CRITERIA_MET | {'A': 4} | - | - | ['MM:AKI'] |
| C08@+0h | 계산 eGFR(CKD-EPI 2021) 과 검사실 보고값(MDRD) 범주 충돌 — 같은 채취 시각 | MM:CKD | INSUFFICIENT_DATA | {'I': 4} | - | - | - |
| C09@+0h | 다른 단위·해석 불가 단위(μmol/L 환산 + mmol/L 크레아티닌 + 단위 없는 보고 eGFR) | MM:AKI | CRITERIA_MET | {'G': 2, 'A': 2} | - | - | - |
| C09B@+0h | 보고 eGFR '>60'(단위 있음)만 — <60 아님, G1·G2 구분 불가 | MM:CKD | INSUFFICIENT_DATA | {'G': 1} | - | - | - |
| C10@+0h | 중복 근거: 같은 크레아티닌 쌍에서 48시간·7일 기준 둘 다 + 같은 검체 중복 기록 | MM:AKI | CRITERIA_MET | {'A': 2} | - | - | - |
| C11@+0h | 검사 정정(T+1h 가용) + 의사 가설 철회(T+1.5h) | MM:AKI | CRITERIA_MET | {'A': 2} | - | - | - |
| C11@+2h | 검사 정정(T+1h 가용) + 의사 가설 철회(T+1.5h) | (활성 가설 없음) | - | - | - | - | - |
| C12@+0h | 환자 간 정보 혼입: 다른 환자의 근거가 섞인 입력 | - | BLOCKED_PATIENT_MIX | - | - | - | - |
| C13@+0h | 등록되지 않은 질환(횡문근융해증) + 등록 안 된 소견(ALT 상승) | MM:RHABDOMYOLYSIS | NOT_EVALUABLE | {'F': 3} | - | - | - |
| C13B@+0h | AKI 가설에서 등록 안 된 소견(ALT 상승) — 미설명 아님(F) | MM:AKI | CRITERIA_MET | {'A': 2, 'F': 1} | - | - | - |
| C14@+0h | 가설 자기 지지(직접): 의사 'COPD 악화' 가설만 — 중증도(CX06)·PE 위험(CX08)·설명 규칙 차단 | MM:COPD_EXACERBATION | NOT_EVALUABLE | {'F': 1} | - | - | - |
| C15@+0h | 간접 자기 지지(여러 규칙): 시험용 모듈 hyp:MM:AKI → state:TX → state:TY → sup:MM:AKI·sev:TEST | MM:AKI | INSUFFICIENT_DATA | {'I': 1} | - | - | - |
| C16@+0h | 이미 확보된 정보 재권고 금지: CKD 의심 + UACR 2회(100일) 확보 | MM:CKD | CHRONICITY_CRITERIA_MET | {'A': 5} | - | - | - |
| C17@+0h | 현재 진단만으로 설명 어려운 소견: AKI 가설 + hs-트로포닌 I 상승(PE 단서 규칙 PX04 등록) | MM:AKI | CRITERIA_MET | {'A': 2, 'E': 1} | - | - | - |

범주: A 지지 · B 양립(비특이) · C 약화 · D 모순 · E 설명 어려움 · F 지식 부족 · G 검사 해석 불가 · H 관련 없음 · I 다른 정보 부족으로 보류. 소견별 전체 = outputs/finding_contrast_b05.csv.

근거 의존성(C10): AKI 지지 = 발화 규칙 ['aki_b03:A01', 'aki_b03:A02'], 독립 원본 2개(['c1', 'c2']), 파생·해석 literal 2개 — 같은 두 검체에서 여러 규칙이 발화해도 독립 근거 2개. 같은 검체 중복 기록은 병합.

시간 재검토(TL 사례, outputs/demo/timeline.json):

| 단계 | 미래 정보 소급 없음 | 활성 가설·상태 | 변화 수 | 원인으로 연결된 새 입력 |
|---|---|---|---|---|
| T1 잠정 진단 AKI, 크레아티닌 1회 | True | [['MM:AKI', 'INSUFFICIENT_DATA', None, []]] | 0 | - |
| T2 새 크레아티닌(2.1) → 48시간 0.5 상승 | True | [['MM:AKI', 'CRITERIA_MET', 1, []]] | 6 | ['t_c2:raw'] |
| T3 요검사(딥스틱 단백 2+) 도착 | True | [['MM:AKI', 'CRITERIA_MET', 1, []]] | 1 | ['t_u1:raw'] |
| T4 과거 검사값(200일·100일 전 1.5) 늦게 도착 | True | [['MM:AKI', 'CRITERIA_MET', 1, ['MM:CKD']]] | 3 | ['t_old1:raw', 't_old2:raw'] |
| T5 T2 크레아티닌 정정(2.1 → 1.7) | True | [['MM:AKI', 'OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN(배제 아님)', None, ['MM:CKD']]] | 6 | ['t_c2corr:raw'] |
| T6 서로 충돌하는 결과(같은 채취 시각 1.7·2.3) | True | [['MM:AKI', 'INSUFFICIENT_DATA', None, ['MM:CKD']]] | 4 | ['t_c3a:raw', 't_c3b:raw'] |
| T7 의사 잠정 진단 변경(AKI → CKD) | True | [['MM:CKD', 'CHRONICITY_CRITERIA_MET', None, []]] | 2 | - |
| T8 의사 잠정 진단 철회 | True | 없음 | 1 | - |

## 9. 출력 계약·제품 연결

docs/OUTPUT_CONTRACT_B05.md — 12절 계약, 시연 outputs/demo/*.json. 제품 doctor_view 확장 슬롯 5개(diagnosis_coverage·unexplained_findings·alternatives·timeline·turning_points)에 형태 대응 — 제품 WD 개념 공간(DDXPlus 49질환)에 AKI·CKD 가 없어 개념 대응 없이는 NOT_AVAILABLE(CONCEPT_SPACE_MISMATCH). 판정: 구조 연결 가능 / 조건부.

## 10. 시험·변이·회귀

- BASE-05 시험 37개 OK. 원문 인용 대조 6/6 일치(가짜 인용 음성 대조 확인).
- 변이 20/20 검출(기준선 OK):

| 변이 | 내용 | 검출 | 실패한 시험(일부) |
|---|---|---|---|
| M01 | 가설 차단 직접 경로만(BASE-04 방식) | 예 | test_C14_C15_self_support_blocked_and_detected, test_D7_guard_transitive_and_sev_risk |
| M02 | 중증도·위험 결론 차단 안 함 | 예 | test_C14_C15_self_support_blocked_and_detected, test_D7_guard_transitive_and_sev_risk |
| M03 | 사건 ID 부분 문자열 비교 | 예 | test_D6_exact_event_id, test_D6_exact_event_id_in_engine_output |
| M04 | 양립을 인과로 표시 | 예 | test_C05_compatible_is_not_causal_and_unregistered_is_F |
| M05 | 미등록 질환 소견 → E | 예 | test_C13_unregistered_disease_not_unexplained |
| M06 | 등록 지식 없는 이상 → E | 예 | test_C05_compatible_is_not_causal_and_unregistered_is_F, test_C13B_unregistered_finding_is_F, test_E_requires_registered_other_knowledge |
| M07 | 미확인 기준을 미충족으로(거짓 모순) | 예 | test_C03_insufficient_is_not_refutation, test_C04_unknown_criterion_blocks_contradiction |
| M08 | 감별 후보 강제 | 예 | test_C01_agree, test_C07_coexistence_not_mutually_exclusive, test_differential_not_forced |
| M09 | 확보된 정보 재권고 | 예 | test_C16_no_rerequest_of_available_info |
| M10 | eGFR '>60' 하한 무시 | 예 | test_C09B_lower_bound |
| M11 | 어댑터 원문 보존 제거 | 예 | test_C09B_lower_bound, test_D8_bound_text_preserved |
| M12 | 미래 가설 목록 노출 | 예 | test_timeline_steps |
| M13 | 가용성 RETRO 첫 지표만 | 예 | test_D1_later_index_scr |
| M14 | 가용성 G 안정 상태 확인 제거 | 예 | test_D2_g_not_evaluable_during_rapid_change |
| M15 | 가용성 틀 A=전체 기록 | 예 | test_D3_frame_vs_all_records |
| M16 | 가용성 전해질 ALL4=ANY | 예 | test_D4_electrolytes_any_vs_all |
| M17 | 딥스틱 LGE 표기 제거 | 예 | test_catalog_notation |
| M18 | 중복 근거를 독립으로 셈 | 예 | test_C10_duplicate_evidence_not_independent |
| M19 | 검증기: 자기 지지 검사 항상 통과 | 예 | test_C14_C15_self_support_blocked_and_detected |
| M20 | 환자 혼입 조용히 무시 | 예 | test_C12_patient_mix_blocked |

- 기존 시험 묶음:

| 묶음 | 시험 수 | 결과 |
|---|---|---|
| base04 | 39 | OK |
| avail_b04 | 16 | OK |
| base03 | 49 | OK |
| base02 | 20 | OK |
| base03_renal_knowledge/avail test_avail.py | - | OK |
| exp_do04a_knowledge_extension test_04a.py | 15 | OK |
| exp_do04b_fix test_fix.py | 30 | OK |
| exp_do04b_fix test_fix_review.py | 9 | OK |
| exp_do04_patient_kg_reasoning test_md04.py | 20 | OK |
| exp_do02b_ontology test_*.py | 88 | OK |
| exp_do03a_r1 test_*.py | 78 | OK |
| exp_do08_diag_perf test_08*.py | 21 | OK |

- 회귀 R1(04A 합성 29사례, COPD·PE·당뇨·CKD·AKI·안전성 모듈): K_B04 대 K_B05 동일 28/29. 차이: CP07 — K_B04 에만 발화 ['copd:CX06'], 판단 차이 없음 (의사·실험 가설만으로 COPD 악화 중증도가 발화하던 것 차단 — 의도된 변화).
- 회귀 R2(BASE-03 사례 A~J 12시점): engine_b04 대 engine_b05 판정·병기·범주 동일 12/12.

## 11. 선행연구·BASE-07·실데이터 준비·BASE-06

- 선행연구 비교표: docs/PRIOR_CDSS_TABLE.md(발표 수치로 우열 판단 안 함).
- BASE-07 공정 비교 계획: docs/BASE07_PLAN.md(평가 E1~E4 분리, 비교 대상 A·B1·B2·B3·C·D·E).
- 실데이터 준비: docs/REAL_DATA_PREP_B05.md(규칙 적용 시험과 미래 변화 시험 분리, 신기능 개발 코호트, 공개 지표 축소 초안).
- BASE-06 작업안: docs/BASE06_PLAN.md.
- 제한: docs/LIMITS_B05.md.


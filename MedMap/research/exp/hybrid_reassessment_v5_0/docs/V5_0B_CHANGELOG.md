# v5-0B 변경 이력

기준 원본: `knowledge/archive_v5_0_original/v5_0_evidence_candidates.json`(v5-0 그대로 보관). 재생성: `tools/correct_v5_0b.py`(항상 원본에서 다시 적용).

- 전체 기록 330건, 일괄 추가 필드 311건: {'v5_0b_access_check': 4, 'source_access_status': 45, 'interpretation_verdict': 37, 'implementation_candidate_status': 37, 'v5_0b_group': 37, 'v5_0b_group_reason': 37, 'misinterpretation_risk': 37, 'clinical_review_required': 37, 'engine_active': 37, 'guideline_grade': 3}

## 값 정정·보강(기존 값 변경)
| 대상 | 필드 | 이전 | 이후 | 사유 |
|---|---|---|---|---|
| source:ACC2025_ACS | correction_notice | 확인 불가 | 정정 공지 3건 존재(Circulation 10.1161/CIR.0000000000001328 2025-03-31, 10.1161/CIR.0000000000001346 2025-06-23, 10.1161/CIR.0000000000001397 2025-11-10). 내용 미확인 | Europe PMC 검색으로 존재 확인 |
| source:AHA2026_PE | correction_notice | 확인 불가 | 정정 공지 1건 존재(Circulation 10.1161/CIR.0000000000001462 2026-07-13). 내용 미확인 | Europe PMC 검색으로 존재 확인 |
| source:AHA2026_PE | published | 2026-02-19 (online); J Am Coll Cardiol 87:1626-1710 (2026-04); 동시 게재 J Hosp Med (10.1002/jhm.70458) | 2026-02-19 (online); J Am Coll Cardiol 87:1626-1710 (2026-04); 동시 게재 J Hosp Med (10.1002/jhm.70458); Circulation 판 10.1161/CIR.0000000000001415(PMID 41712677) | 동시 게재본 확인 |
| PERI5-01 | source_locator | Table 4 pericarditis column 'Definite: Clinical presentation with >1 additional criterion'; additional criteria: 'Pericardial rubs'; 'PR depression, widespread ST-segment elevation'; 'C-reactive protein elevation'; 'New or worsening pericardial effusion'; 'Per | Table 4 pericarditis column 'Definite: Clinical presentation with >1 additional criterion'; additional criteria: 'Pericardial rubs'; 'PR depression, widespread ST-segment elevation'; 'C-reactive protein elevation'; 'New or worsening pericardial effusion'; 'Per | Table 4 재확인: 임상 양상 정의 각주 추가 |
| PERI5-02 | source_locator | Table 4 'Possible: Clinical presentation with 1 additional criterion' | Table 4 'Possible: Clinical presentation with 1 additional criterion'; Table 4 footnote b 'Clinical presentations include chest pain or infarct-like symptoms, arrhythmias, heart failure, aborted sudden cardiac death' (IMPS 공통 각주) | Table 4 재확인: 임상 양상 정의 각주 추가 |
| PERI5-03 | source_locator | Table 4 'Unlikely/rejected: Only clinical presentation without additional criteria' | Table 4 'Unlikely/rejected: Only clinical presentation without additional criteria'; Table 4 footnote b 'Clinical presentations include chest pain or infarct-like symptoms, arrhythmias, heart failure, aborted sudden cardiac death' (IMPS 공통 각주) | Table 4 재확인: 임상 양상 정의 각주 추가 |
| PERI5-03 | direction_candidate | WEAKEN | REVIEW_REQUIRED | 지침 분류 'Unlikely/rejected'를 MedMap WEAKEN 으로 자동 변환하지 않음(사용자 지시·원문에 방향 개념 없음). 등급 값은 guideline_grade 에 보존 |
| PERI5-03 | interpretation | 5개 기준 모두 FALSE 로 확인돼야 함(UNKNOWN 은 FALSE 아님). CMR 미시행·정상 TTE(40–50%) 문제로 실제 적용 범위 좁음 | 지침 등급(가능성 낮음/배제)일 뿐 MedMap 약화 관계가 아님. 추가 기준 5개가 모두 '평가됐고 음성'일 때만 이 등급이 성립하며, 기록에 없음(UNKNOWN)은 0개로 세지 않음 | v5-0B 해석 정정 |
| PERI5-01 | interpretation | '임상 양상'의 정확한 정의 문구는 이번 발췌에서 확인 못 함(흉통으로 단정 금지). k-of-n 연산 필요 | k-of-n 연산 필요 / v5-0B: 임상 양상 정의는 Table 4 각주 b(IMPS 공통). 심낭염 특이 서술(§4)은 미독. 지침 등급 ≠ MedMap SUPPORT 자동 등치 | Table 4 각주 b 확인 반영 |
| PERI5-02 | interpretation | '가능' 등급. 나머지 기준이 UNKNOWN 이면 '가능 이상(확정 미결)'으로 남겨야 함 | '가능' 등급. 나머지 기준이 UNKNOWN 이면 '가능 이상(확정 미결)'으로 남겨야 함 / v5-0B: 임상 양상 정의는 Table 4 각주 b(IMPS 공통). 심낭염 특이 서술(§4)은 미독. 지침 등급 ≠ MedMap SUPPORT 자동 등치 | Table 4 각주 b 확인 반영 |
| PERI5-10 | source_locator | §4.4.1 'troponin may be elevated in 20%–30% of cases, due to concomitant myocarditis (myopericarditis)'; Table 3 a 'without newly developed regional or global impairment of left ventricular function', b 'with newly developed ...' | §4.4.1 'troponin may be elevated in 20%–30% of cases, due to concomitant myocarditis (myopericarditis)'; Table 3 a 'without newly developed regional or global impairment of left ventricular function', b 'with newly developed ...'; Table 4: 'Troponin elevation' | Table 4 재확인으로 심근염·심낭염 열 구분 명시 |
| PERI5-05 | notes |  | Table 4 footnote c 'If ECG changes always consider/exclude myocarditis.' | 각주 c 추가 |
| PE5-02 | notes | RV 기능장애는 다른 원인도 가능. 흐름도 원문 확인 전 사용 금지 | RV 기능장애는 다른 원인도 가능. 흐름도 원문 확인 전 사용 금지 / v5-0B: 그룹 C(현재 사용 금지) | 위험 후보 재분류 |
| ACS5-10 | notes | 보조 출처. 증상 발생 후 시간 조건(Figure 6 각주)은 미확인 | 보조 출처. 증상 발생 후 시간 조건(Figure 6 각주)은 미확인 / v5-0B: UDMI5 §14.1.5 와 목적 충돌 → 그룹 C | 위험 후보 재분류 |
| ACS5-15 | notes | 원문 접근(기관 구독·수동 다운로드) 후 재검토 필요 | 원문 접근(기관 구독·수동 다운로드) 후 재검토 필요 / 정정 공지 3건 존재(내용 미확인) | 정정 공지 확인 |
| matrix:('chest pain', 'ACUTE_PERICARDITIS') | direction_candidate | REVIEW_REQUIRED | CRITERION_COMPONENT | Table 4 각주 b 확인 |
| matrix:('chest pain', 'ACUTE_PERICARDITIS') | meaning_in_disease | '임상 양상'의 정확한 정의 미확인 | 임상 양상(Table 4 전제 조건)에 흉통이 포함(각주 b, IMPS 공통). 단독 방향 근거 아님. 심낭염 흉통 특성은 §3.3.2 '85–90%, sharp and pleuritic' | Table 4 각주 b 확인 |
| matrix:('chest pain', 'ACUTE_PERICARDITIS') | source_locator | Table 4 | Table 4 footnote b; §3.3.2 | Table 4 각주 b 확인 |
| matrix:('cardiac troponin elevation', 'ACUTE_PERICARDITIS') | meaning_in_disease | 진단 기준 아님. 20–30% 상승은 심근 침범(myopericarditis) | 진단 기준 아님. 20–30% 상승은 심근 침범(myopericarditis) / Table 4: 트로포닌은 심근염 열 기준, 심낭염 열 아님 | Table 4 열 구분 재확인 |

## 문서 국소 수정
- `V5_0_EVIDENCE_REVIEW.md`: 미국 지침 2행(재시도·정정 공지), 심낭염 임상 양상 정의·Table 4 범위·등급과 방향 분리, MI 분류 대체의 범위, PERI5-03 위험 항목, §6 재검증 요약 추가
- `V5_0_PE_RELATION_AUDIT.md`: v5-0B 재검증 표, 혈역학 안정성 정책 A/B/C 비교 추가
- `V5_0_INTEGRATION_PLAN.md`: §7 K개 기준 스키마 설계, §8 구현 준비 상태 추가
- `V5_0_CLINICAL_REVIEW_QUEUE.md`: CRQ-10 부분 해소, CRQ-15~17 추가
- 신규: `tools/correct_v5_0b.py`, `tools/validate_v5_0b.py`, `tools/make_changelog_v5_0b.py`, `knowledge/v5_0b_validation.json`, `knowledge/archive_v5_0_original/`(원본 3파일)
- 변경 없음: `tools/build_v5_0.py`, `tools/validate_v5_0.py`, `knowledge/v5_0_validation.json`(v5-0 기록으로 보존)

## 사용자 지적 사항과 실제 파일 대조
- 지적: 'v5-0 보고서에 추가 기준 0개 = Possible로 기록됨'
- 실제: v5-0 문서·JSON 모두 '0개 = 가능성 낮음/배제(Unlikely/rejected)'로 기록돼 있었고, 'Possible' 오기는 없음(검색 확인). 대신 같은 항목의 실제 문제(지침 등급을 WEAKEN 후보로 변환, 임상 양상 정의 미확인)를 정정함

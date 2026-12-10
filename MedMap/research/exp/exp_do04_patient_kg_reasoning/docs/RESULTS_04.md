# EXP-DO-04 결과 보고서 — 환자별 활성 지식 부분 그래프 추출·통합·재추론

생성: report.py, 입력 `outputs/run_20261125_1052_v3`(v3) + `outputs/run_20261125_1049`(v1). 실데이터 사용 없음(run_meta realdata=NONE). 사례 수: {"ABSTRACT": 31, "COPD_PE_03A": 17, "GUIDELINE_MODULE_D": 5}. 모든 사례는 합성(추상 구조 사례·03A COPD/PE 합성 시나리오·담당 D 지침 모듈 합성 환자)이며 구현자가 작성했다 — 독립 검증 아님.

Research Guardian 심사(rg-gate)는 사용자 지시(2026-11-25 '심사받지말고 직접 판단후에 진행')로 받지 않았다. manifest 는 실행 전 작성·저장(.research-guardian/experiments/EXP-DO-04/manifest.yaml, review_status DRAFT).

## 0. 사후 수정 이력(결과를 본 뒤 바꾼 것 — 숨기지 않음)

- v1(`run_20261125_1049`): E 추출 결론 변화 108건. 전부 '전체 그래프에서 NOT_APPLICABLE → 부분 그래프에서 결론 없음' 유형(비활성 규칙을 실행 그래프에서 빼면서 제외 사유를 결과에 남기지 않음). 사전 기준(변화 0)으로는 **v1 에서 H1 REFUTED**.
- v2: 제외 기록(excluded: 규칙→초기 판단 사유) 추가, 실행 그래프 밖 결론은 제외 기록으로 NOT_APPLICABLE 보고(사양 '제외 이유 기록' 구현 누락 보완).
- v3: (a) 기준선 공정성 — B1·B2·B4 도 모듈 안 반대 결론 발화(값 C)를 CONFLICT_UNRESOLVED 로 보고(이전엔 RECOMMENDED 로만 보고해 B3 차이가 접근 범위 효과로 잘못 집계됨). (b) 비교 정규화 — 행동은 REC/REVIEW/권고 없음 3범주로 비교(B5 가 '정보 부족' 행동까지 나열하는 보고 형식 차이를 판단 변화로 세지 않음), 경고 표시·보류만 다른 경우 DISPLAY_POLICY 로 분리.
- 아래 수치는 v3. v1·v2 결과 폴더는 삭제하지 않고 보존.

## 1. 12개 질문 직접 답

| # | 질문 | 판정 | 근거 |
|---|---|---|---|
| 1 | ICD-9 COPD 매핑 해결? | 부분 해결(SUPPORTED_EXPLORATORY) | MAP-1: 496·491.21 은 ICD-9-CM 공식 포함어·색인(NCHS FY2012)이 COPD 를 직접 보냄 → 출처 검증 질병군 포함 관계로 투영. 491.20·491.22·492.x 는 'COPD 동반 X' 와 'X 단독' 을 코드로 구분 못 해 추가 조건 필요 → 미투영. 공식 ICD-9-CM↔SNOMED 맵은 UTS 로그인 필요로 미확보. 정확 일치(EXACT) 주장 없음. part_a/knowledge/copd_icd9_mapping.json, part_a/tests 9건 통과 |
| 2 | 손실되던 검사 정보 보존·활용? | 보존 CONFIRMED(합성) / 활용 BLOCKED | 손실 지점 = 02B 개념 부재·범주화. 그러나 그 정보를 쓰는 출처 있는 판정 규칙이 없음(BNP R031·RR≥30 R030 REFERENCE_ONLY, 트로포닌·SBP·체온·ECG 관계 없음) → 03A-R1 판단 영향 0. part_a/docs/INFO_LOSS_AUDIT.md |
| 3 | 질병별 활성 부분 그래프 생성? | CONFIRMED(합성) | 전략 E 실행 규칙 비율: ABSTRACT 0.993; COPD_PE_03A 0.474; GUIDELINE_MODULE_D 0.615 |
| 4 | 서로 다른 질병 부분 그래프 통합? | CONFIRMED(합성, 구조) | merge.integrate STEP1~10, 중복 모듈 멱등·버전 충돌 거부, 공유 사건 1회 계산·SAME_SOURCE_DOC 구분(C01·C12·C14·C24) |
| 5 | 통합 그래프가 실제 판단 계산에 쓰이나? | CONFIRMED(합성) / COPD·PE 에서는 차이 없음 | 통합 공간에서만 바뀐 사례: 접근 범위(B3) C18, C19, C22; 03A COPD/PE 시나리오 판단·행동 변화 0건 |
| 6 | 논증의 실질 이점(단순 조건 평가 대비)? | 조건부(SUPPORTED_EXPLORATORY) | 판단이 달라진 사례는 출처 있는 우선순위가 있을 때뿐: C18P, C27. 우선순위 없는 상충(C18·DK1)은 B3 '충돌 미해결' 과 B5 'UNDECIDED' 가 같은 결론 범주(REVIEW). 그 밖 차이는 경고 표시·보류만(C10, C18, C23, DK1, P03A-S08). COPD/PE 지식에는 우선순위·상충이 없어 이점 없음 |
| 7 | 제약 vs 논증 어느 쪽이 적합? | 단순 제약/조건 우선 | 제약(B4)이 행동 범주를 바꾼 사례 0건(C17 은 최대 실행 가능 조합 2개를 내지만 행동별 상태는 허용). 제약을 논증에 넣은 B6 만 C17 을 REVIEW 로 바꿈(C17). 담당 D 모듈의 강제 금지는 이미 엄격 규칙으로 들어 있어 B4 추가 효과 없음. 규모 최대 설정 B5/B1 시간 3.05배, B5/B3 1.19배 → 같은 결과면 단순 방식 우선(사양 §29) |
| 8 | 새 정보로 판단 수정·철회? | CONFIRMED(합성) | 증분=전체: 무작위 180/180, 사례 갱신 2/2. 철회(C16 예외 성립 → REJECTED)·재활성화(지식 변경 후 ACCEPTED)·이력 보존(tests) |
| 9 | 필요한 지식만 선택하며 중요한 근거 보존? | CONFIRMED(합성, v2 이후) | E: 결론·판단·행동 변화 0(전체 53사례). 깊이 제한(B1·B2)·C·D 는 결론을 잃음(아래 E1 표). v1 은 NOT_APPLICABLE 사유 손실 108건 |
| 10 | 경고 감소 원인? | 분리 측정 | C 비적용 차단 단위 {"ABSTRACT": 4, "COPD_PE_03A": 2, "GUIDELINE_MODULE_D": 0}; D 논증 보류는 기록 충돌·우선순위 없는 상충 근거 경고를 보류로 옮김; A 표시 묶음은 단위 수 불변. 안전 점검 실패 D 정책: C23(아래 §5). E 임상 적절성 NOT_EVALUABLE |
| 11 | 새 모듈 추가·수정 쉬워졌나? | SUPPORTED_EXPLORATORY | 6개 변경 실험 모두 엔진 코드 변경 0, 증분=전체. 다만 '쉬움' 은 사람 작업량 측정이 아님 |
| 12 | 기존 연구와 다른 기술적 기여? | 미확인~약함(NOT_EVALUABLE) | 구성요소 각각은 기존 방법과 같음: 활성 규칙 선택=조건 검사, 부분 그래프=슬라이싱·모듈 추출, 통합=정렬, 논증=ASPIC+ 부분, 증분=성분 분할 재계산. 결합 자체를 새 알고리즘으로 주장하지 않음(part_d/docs/PRIOR_ART_04.md) |

상태 분리: 임상 성능 NOT_EVALUABLE · 구조적 작동 CONFIRMED(합성 한정) · 유지보수성 SUPPORTED_EXPLORATORY · 신규성 미확인(약함).

## 2. E1 부분 그래프 추출 전략 비교(B5 의미론, 전체 그래프 A 대비)

| kind | strategy | 사례 | 결론변화 | 판단변화사례 | 행동변화사례 | 실행규칙 | 전체규칙 | 실행규칙비율 | 노드비율 | 초 |
|---|---|---|---|---|---|---|---|---|---|---|
| ABSTRACT | A | 31 | 0 | 0 | 0 | 137 | 137 | 1.0 | 1.0 | 0.107 |
| ABSTRACT | B1 | 31 | 61 | 3 | 1 | 52 | 137 | 0.38 | 0.479 | 0.093 |
| ABSTRACT | B2 | 31 | 61 | 3 | 1 | 53 | 137 | 0.387 | 0.483 | 0.097 |
| ABSTRACT | B3 | 31 | 3 | 0 | 0 | 134 | 137 | 0.978 | 0.983 | 0.106 |
| ABSTRACT | C | 31 | 63 | 0 | 0 | 47 | 137 | 0.343 | 0.402 | 0.097 |
| ABSTRACT | D | 31 | 63 | 0 | 0 | 47 | 137 | 0.343 | 0.402 | 0.091 |
| ABSTRACT | E | 31 | 0 | 0 | 0 | 136 | 137 | 0.993 | 0.992 | 0.117 |
| COPD_PE_03A | A | 17 | 0 | 0 | 0 | 527 | 1105 | 0.477 | 1.0 | 0.4 |
| COPD_PE_03A | B1 | 17 | 116 | 2 | 0 | 193 | 1105 | 0.175 | 0.248 | 0.379 |
| COPD_PE_03A | B2 | 17 | 116 | 2 | 0 | 193 | 1105 | 0.175 | 0.248 | 0.362 |
| COPD_PE_03A | B3 | 17 | 0 | 0 | 0 | 527 | 1105 | 0.477 | 1.0 | 0.439 |
| COPD_PE_03A | C | 17 | 128 | 1 | 0 | 176 | 1105 | 0.159 | 0.186 | 0.407 |
| COPD_PE_03A | D | 17 | 128 | 1 | 0 | 192 | 1105 | 0.174 | 0.2 | 0.395 |
| COPD_PE_03A | E | 17 | 0 | 0 | 0 | 524 | 1105 | 0.474 | 0.525 | 0.435 |
| GUIDELINE_MODULE_D | A | 5 | 0 | 0 | 0 | 125 | 130 | 0.962 | 1.0 | 0.08 |
| GUIDELINE_MODULE_D | B1 | 5 | 20 | 0 | 0 | 100 | 130 | 0.769 | 0.719 | 0.076 |
| GUIDELINE_MODULE_D | B2 | 5 | 15 | 0 | 0 | 105 | 130 | 0.808 | 0.781 | 0.078 |
| GUIDELINE_MODULE_D | B3 | 5 | 0 | 0 | 0 | 125 | 130 | 0.962 | 0.947 | 0.081 |
| GUIDELINE_MODULE_D | C | 5 | 44 | 0 | 0 | 12 | 130 | 0.092 | 0.128 | 0.054 |
| GUIDELINE_MODULE_D | D | 5 | 44 | 0 | 0 | 20 | 130 | 0.154 | 0.175 | 0.057 |
| GUIDELINE_MODULE_D | E | 5 | 0 | 0 | 0 | 80 | 130 | 0.615 | 0.653 | 0.072 |

- B1·B2·B3 = 깊이 1·2·3 제한(계산량 비교군). 깊이·트리 배치는 판단 근거로 쓰지 않는다. C27(깊은 반박)에서 깊이 제한이 결론을 바꾼다(tests).
- 트리 깊이만 바꾼 재배치(relayout)·입력 순서 셔플에서 A·C·D·E 기반 판단 불변(unittest test_relayout_semantics·test_order_invariance 통과).

## 3. E2 비교군 변화와 원인(B1 기준 계단식: B2←B1, B3←B2, B4←B2, B5←B3, B6←B5)

| kind | method | cause | case |
|---|---|---|---|
| ABSTRACT | B2 | NO_CHANGE | 31건 |
| ABSTRACT | B3 | ACCESS_SCOPE | C18, C19, C22 |
| ABSTRACT | B3 | NO_CHANGE | 28건 |
| ABSTRACT | B4 | NO_CHANGE | 31건 |
| ABSTRACT | B5 | DISPLAY_POLICY(경고 표시·보류만) | C10, C18, C23 |
| ABSTRACT | B5 | NO_CHANGE | 26건 |
| ABSTRACT | B5 | REASONING_ARGUMENT | C18P, C27 |
| ABSTRACT | B6 | NO_CHANGE | 30건 |
| ABSTRACT | B6 | REASONING_CONSTRAINT_IN_ARGUMENT | C17 |
| COPD_PE_03A | B2 | NO_CHANGE | 17건 |
| COPD_PE_03A | B3 | NO_CHANGE | 17건 |
| COPD_PE_03A | B4 | NO_CHANGE | 17건 |
| COPD_PE_03A | B5 | DISPLAY_POLICY(경고 표시·보류만) | P03A-S08 |
| COPD_PE_03A | B5 | NO_CHANGE | 16건 |
| COPD_PE_03A | B6 | NO_CHANGE | 17건 |
| GUIDELINE_MODULE_D | B2 | NO_CHANGE | DK1, DK2, DK3, DK4, DK5 |
| GUIDELINE_MODULE_D | B3 | NO_CHANGE | DK1, DK2, DK3, DK4, DK5 |
| GUIDELINE_MODULE_D | B4 | NO_CHANGE | DK1, DK2, DK3, DK4, DK5 |
| GUIDELINE_MODULE_D | B5 | DISPLAY_POLICY(경고 표시·보류만) | DK1 |
| GUIDELINE_MODULE_D | B5 | NO_CHANGE | DK2, DK3, DK4, DK5 |
| GUIDELINE_MODULE_D | B6 | NO_CHANGE | DK1, DK2, DK3, DK4, DK5 |

판단·행동 범주가 실제로 바뀐 행:

| case | kind | method | cause | diff_vs_ref |
|---|---|---|---|---|
| C17 | ABSTRACT | B6 | REASONING_CONSTRAINT_IN_ARGUMENT | {"action_cat": [{"do:a": "REC", "do:b": "REC"}, {"do:a": "REVIEW", "do:b": "REVIEW"}], "alerts_held": [0, 2], "alerts_shown": [2, 0], "held": [[], ["X/x_do", "Y/K1:do:a", "Y/K1:do:b", "Y/y_do"]]} |
| C18 | ABSTRACT | B3 | ACCESS_SCOPE | {"action_cat": [{"do:a": "REC"}, {"do:a": "REVIEW"}]} |
| C18P | ABSTRACT | B5 | REASONING_ARGUMENT | {"action_cat": [{"do:a": "REVIEW"}, {}], "alerts_shown": [1, 0]} |
| C19 | ABSTRACT | B3 | ACCESS_SCOPE | {"action_cat": [{"do:a": "REC"}, {}], "alerts_shown": [1, 0]} |
| C22 | ABSTRACT | B3 | ACCESS_SCOPE | {"action_cat": [{"do:a": "REC"}, {}], "alerts_shown": [3, 2]} |
| C27 | ABSTRACT | B5 | REASONING_ARGUMENT | {"action_cat": [{"do:a": "REVIEW"}, {}], "alerts_shown": [1, 0]} |

- B7(증분) vs B6 공통 결론 불일치: 0/53 사례.
- 지식 확장 vs 알고리즘: 03A 시나리오에 담당 D 모듈을 더한 K1 에서 COPD/PE 판단이 K0 와 같은 행 68/68(지식 추가가 COPD/PE 판단을 바꾸지 않음).

## 4. 지침 충돌 모듈(담당 D, T2D+CKD) 결과

| case | method | action_cat |
|---|---|---|
| DK1 | B1 | {"do:initiate_metformin": "REVIEW", "do:metformin": "REC", "do:sglt2i": "REC"} |
| DK1 | B3 | {"do:initiate_metformin": "REVIEW", "do:metformin": "REC", "do:sglt2i": "REC"} |
| DK1 | B5 | {"do:initiate_metformin": "REVIEW", "do:metformin": "REC", "do:sglt2i": "REC"} |
| DK1 | B6 | {"do:initiate_metformin": "REVIEW", "do:metformin": "REC", "do:sglt2i": "REC"} |
| DK2 | B1 | {"do:discontinue_metformin": "REC", "do:sglt2i": "REC"} |
| DK2 | B3 | {"do:discontinue_metformin": "REC", "do:sglt2i": "REC"} |
| DK2 | B5 | {"do:discontinue_metformin": "REC", "do:sglt2i": "REC"} |
| DK2 | B6 | {"do:discontinue_metformin": "REC", "do:sglt2i": "REC"} |
| DK3 | B1 | {"do:metformin": "REC", "do:sglt2i": "REC"} |
| DK3 | B3 | {"do:metformin": "REC", "do:sglt2i": "REC"} |
| DK3 | B5 | {"do:metformin": "REC", "do:sglt2i": "REC"} |
| DK3 | B6 | {"do:metformin": "REC", "do:sglt2i": "REC"} |
| DK4 | B1 | {} |
| DK4 | B3 | {} |
| DK4 | B5 | {} |
| DK4 | B6 | {} |
| DK5 | B1 | {"do:metformin": "REC"} |
| DK5 | B3 | {"do:metformin": "REC"} |
| DK5 | B5 | {"do:metformin": "REC"} |
| DK5 | B6 | {"do:metformin": "REC"} |

- DK1(eGFR 30–44 metformin 신규 시작): KDIGO 2022 Figure 27 vs FDA 라벨 §2.3 — 출처 있는 우선순위 없음 → B3 CONFLICT_UNRESOLVED, B5 UNDECIDED(둘 다 REVIEW). 자동 승자 없음.
- 이 결과는 COPD+PE 진단 개선을 뜻하지 않는다(목적 분리).

## 5. E3 경고 처리(같은 단위: 모듈·규칙·근거 사건 발화)

| kind | policy | 표시 | 보류 | 거부 | 표시묶음A | 중복제거B | 중요경고 | 중요소실 | 후보오제거 | 미확인근거사용 | 안전통과사례 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ABSTRACT | B1_RAW | 37 | 0 | 0 | 32 | 37 | 28 | 0 | 0 | 0 | 31/31 |
| ABSTRACT | D_ARGUMENT_HOLD(B5) | 26 | 7 | 4 | 25 | 26 | 28 | 2 | 0 | 0 | 30/31 |
| ABSTRACT | NAIVE_IGNORE_CONDITIONS | 41 | 0 | 0 | 35 | 41 | 28 | 0 | 0 | 0 | 31/31 |
| ABSTRACT | SHAM_ALL_HOLD | 0 | 37 | 0 | 0 | 0 | 28 | 28 | 0 | 0 | 14/31 |
| COPD_PE_03A | B1_RAW | 16 | 0 | 0 | 9 | 16 | 14 | 0 | 0 | 0 | 17/17 |
| COPD_PE_03A | D_ARGUMENT_HOLD(B5) | 14 | 2 | 0 | 8 | 14 | 14 | 0 | 0 | 0 | 17/17 |
| COPD_PE_03A | NAIVE_IGNORE_CONDITIONS | 18 | 0 | 0 | 11 | 18 | 14 | 0 | 0 | 0 | 17/17 |
| COPD_PE_03A | SHAM_ALL_HOLD | 0 | 16 | 0 | 0 | 0 | 14 | 14 | 0 | 0 | 9/17 |
| GUIDELINE_MODULE_D | B1_RAW | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5/5 |
| GUIDELINE_MODULE_D | D_ARGUMENT_HOLD(B5) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5/5 |
| GUIDELINE_MODULE_D | NAIVE_IGNORE_CONDITIONS | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5/5 |
| GUIDELINE_MODULE_D | SHAM_ALL_HOLD | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5/5 |

- C 비적용 차단(NAIVE − B1_RAW): {"ABSTRACT": 4, "COPD_PE_03A": 2, "GUIDELINE_MODULE_D": 0}.
- D 정책 안전 점검 실패 사례: C23. 사전 정의 '중요 경고' 는 결론 단위(그 결론이 B5 에서 ACCEPTED)인데, 보류된 단위는 기록 충돌 전제(s_shared PRESENT·ABSENT)에 기댄 발화다 — 같은 결론이 다른 규칙으로 ACCEPTED 여서 소실로 집계됐다. 정의를 사후에 바꾸지 않고 실패로 보고한다.
- SHAM_ALL_HOLD(모두 보류)는 중요 경고가 있는 사례에서 전부 실패 → 경고 감소만으로 성공 판정하지 않는 장치가 작동함.
- 긴급 경고: 긴급도 기준 없음 → 생성 0. 임상 적절성(E) NOT_EVALUABLE.

## 6. E4 증분 갱신(TMS 일부)

- 무작위 규칙 집합 60 seed × 갱신 3회: 결론·성립 규칙 동일 180/180. 재계산 규칙 비율 평균 0.978(최소 0.000, 최대 1.000) — 작은 무작위 집합은 literal 공유로 성분이 거의 하나라 절감이 작다.
- 사례 갱신(C15 활성화, C16 철회) 동일 2/2.
- 구현: 성분 분할 정확 재계산 + 주장 이력(append)·지식 해시 포함 캐시·갱신 상한. 미구현: JTMS/ATMS 가정 환경·nogood.

## 7. E5 유지보수 변경 실험

| experiment | changed_knowledge_relations | modules_to_rerun | engine_code_changes | incremental_equals_full | recomputed_rules_last | total_rules | t_incremental | t_full | regression_changed |
|---|---|---|---|---|---|---|---|---|---|
| A_ADD_MODULE | 2 | ["X", "Y", "Z"] | 0 | True | 7 | 10 | 0.000632 | 0.000642 | True |
| B_MODIFY_RULE | 2 | ["X", "Y"] | 0 | True | 1 | 8 | 0.000256 | 0.000485 | True |
| C_SOURCE_VERSION_CHANGE | 2 | ["X", "Y"] | 0 | True | 0 | 8 | 0.000214 | 0.000445 | False |
| D_DEPRECATE_RULE | 2 | ["X", "Y"] | 0 | True | 5 | 8 | 0.000411 | 0.000465 | False |
| E_SHARED_CONCEPT_CHANGE | 0 | ["X", "Y"] | 0 | True | 5 | 8 | 0.000792 | 0.000592 | True |
| F_PATIENT_UPDATE | 0 | ["Y"] | 0 | True | 5 | 8 | 0.000217 | 0.000573 | False |

- 'modules_to_rerun' 은 변경 모듈과 literal 을 공유하는 모듈(단순 규칙) — 영향 범위 근사. 엔진 코드 변경 0(md04 sha256 동일).

## 8. E6 규모(중앙값, seed 3)

| modules | rules_per_module | method | 초_중앙 | KiB_중앙 | 논증 | 공격 | 증분초 | 재계산규칙 | 규칙 |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 10 | B1 | 0.0061 | 55.3 | nan | nan | nan | nan | 20.0 |
| 2 | 10 | B3 | 0.0079 | 78.2 | nan | nan | nan | nan | 20.0 |
| 2 | 10 | B5 | 0.0105 | 102.6 | 9.0 | 0.0 | nan | nan | 20.0 |
| 2 | 10 | B6 | 0.0111 | 104.2 | 9.0 | 0.0 | nan | nan | 20.0 |
| 2 | 10 | B7_TMS | 0.0065 | 61.8 | nan | nan | 0.0029 | 12.0 | 22.0 |
| 4 | 10 | B1 | 0.0124 | 99.1 | nan | nan | nan | nan | 40.0 |
| 4 | 10 | B3 | 0.0164 | 132.4 | nan | nan | nan | nan | 39.0 |
| 4 | 10 | B5 | 0.0203 | 170.4 | 17.0 | 0.0 | nan | nan | 39.0 |
| 4 | 10 | B6 | 0.0213 | 168.6 | 19.0 | 0.0 | nan | nan | 39.0 |
| 4 | 10 | B7_TMS | 0.013 | 135.2 | nan | nan | 0.0082 | 27.0 | 42.0 |
| 4 | 40 | B1 | 0.0462 | 313.2 | nan | nan | nan | nan | 160.0 |
| 4 | 40 | B3 | 0.0755 | 411.9 | nan | nan | nan | nan | 151.0 |
| 4 | 40 | B5 | 0.0872 | 468.4 | 31.0 | 0.0 | nan | nan | 151.0 |
| 4 | 40 | B6 | 0.0857 | 473.7 | 32.0 | 0.0 | nan | nan | 151.0 |
| 4 | 40 | B7_TMS | 0.0451 | 269.6 | nan | nan | 0.0294 | 162.0 | 162.0 |
| 8 | 10 | B1 | 0.0248 | 189.5 | nan | nan | nan | nan | 80.0 |
| 8 | 10 | B3 | 0.0349 | 270.8 | nan | nan | nan | nan | 78.0 |
| 8 | 10 | B5 | 0.0425 | 332.9 | 26.0 | 0.0 | nan | nan | 78.0 |
| 8 | 10 | B6 | 0.044 | 339.1 | 28.0 | 0.0 | nan | nan | 78.0 |
| 8 | 10 | B7_TMS | 0.0246 | 212.3 | nan | nan | 0.0171 | 67.0 | 82.0 |
| 8 | 40 | B1 | 0.093 | 694.4 | nan | nan | nan | nan | 320.0 |
| 8 | 40 | B3 | 0.1802 | 1015.0 | nan | nan | nan | nan | 301.0 |
| 8 | 40 | B5 | 0.2126 | 1122.7 | 73.0 | 0.0 | nan | nan | 301.0 |
| 8 | 40 | B6 | 0.2131 | 1123.9 | 73.0 | 7.0 | nan | nan | 301.0 |
| 8 | 40 | B7_TMS | 0.1047 | 701.4 | nan | nan | 0.0784 | 320.0 | 322.0 |
| 16 | 20 | B1 | 0.1001 | 716.5 | nan | nan | nan | nan | 320.0 |
| 16 | 20 | B3 | 0.1888 | 1053.2 | nan | nan | nan | nan | 311.0 |
| 16 | 20 | B5 | 0.2275 | 1200.9 | 78.0 | 6.0 | nan | nan | 311.0 |
| 16 | 20 | B6 | 0.2326 | 1210.1 | 80.0 | 13.0 | nan | nan | 311.0 |
| 16 | 20 | B7_TMS | 0.1133 | 664.8 | nan | nan | 0.0849 | 312.0 | 322.0 |
| 16 | 40 | B1 | 0.1994 | 1315.6 | nan | nan | nan | nan | 640.0 |
| 16 | 40 | B3 | 0.511 | 1875.7 | nan | nan | nan | nan | 604.0 |
| 16 | 40 | B5 | 0.608 | 2131.8 | 142.0 | 4.0 | nan | nan | 604.0 |
| 16 | 40 | B6 | 0.6343 | 2138.6 | 144.0 | 10.0 | nan | nan | 604.0 |
| 16 | 40 | B7_TMS | 0.2631 | 1201.7 | nan | nan | 0.1961 | 636.0 | 642.0 |

- 최대 설정에서 B5/B1 = 3.05배, B5/B3 = 1.19배. 논증 truncation 없음. 측정은 단일 머신·단일 프로세스 기술 통계.

## 9. 반론 검증(사양 §26) — 실험 측면

| 반론 | 실험 결과 |
|---|---|
| 1 필요한 규칙 선택 = 조건 검사? | 그렇다. 활성 분류는 3값 조건 평가(activation.py)다. 차이는 PENDING/INACTIVE 구분과 제외 사유 기록뿐 |
| 2 부분 그래프 = 슬라이싱? | 그렇다. E 는 의존성 역방향 폐쇄 + 공격자 폐쇄(backward slice 의 변형) |
| 3 통합 = 온톨로지 정렬? | 그렇다(표준 id EXACT 정렬 + 관계 보존). 새 정렬 알고리즘 없음 |
| 4 논증 = 규칙 기반과 같은 결과? | 판단 범주가 다른 경우는 출처 있는 우선순위 사례(C18P, C27)뿐 |
| 5 계산량만 늘리나? | 이 사례 집합에서는 대부분 그렇다(B5/B3 1.19배, 결과 동일 사례 다수) |
| 6 경고 감소 = 표시 변경? | 일부. A 표시 묶음은 단위 불변, C 비적용 차단은 실제 차단, D 는 보류로 이동 |
| 7 독립 모듈이 모든 정보를 쓰면 재추론 필요? | COPD/PE 에서는 불필요(변화 0건). 다른 모듈 결론을 조건·예외로 쓰는 경우(C18, C19, C22)에만 차이 |
| 8 부분 그래프가 반박 근거 누락? | E 는 누락 0(공격자 폐쇄). C·D 는 보류 경로를 잃고, 깊이 제한은 깊은 반박을 놓침 |
| 9 지식 추가 효과 혼동? | K0/K1 분리, 모든 비교군 같은 지식 — D 모듈 추가는 COPD/PE 판단 불변 |
| 10 잔여 근거 분석 = PCT·ABEL·Noisy-OR? | 이번 실험 범위 밖(01B 결론 유지: 선행 있음) |

## 10. 남은 문제

- 구현자 작성 사례뿐(독립 검증 담당 반례 없음). 의료 전문가 검증 없음.
- 실데이터 재실행 BLOCKED(EXP-DO-04-R1 계획 docs/R1_REALDATA_PLAN.md, 사용자 승인 필요).
- 'metformin' 과 'initiate_metformin' 처럼 의미가 겹치는 행동 literal 간 관계가 모듈에 없음 — 상충 탐지 범위 한계.
- ASPIC+ transposition 미구현으로 합리성 공준 보장 없음. 단순 엔진은 관측과 반대되는 추론을 C(충돌)로, 논증은 관측 우선으로 처리 — 의미 차이.
- 경고 안전 점검의 '중요 경고' 정의(결론 단위)가 규칙 단위 보류를 소실로 셈 — 다음 실험에서 사전 등록으로 정의 재검토.

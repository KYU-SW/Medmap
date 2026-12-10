# EXP-DO-07 검사 전 판단 시점 재구축·개발 코호트 확대 — 보고서(2026-11-28)

자체 검증이며 독립 검증 아님. 실제 실행 3회(단계 1 감사 1회, 단계 2 재분석 3회 중 1회 실패·1회 사후 수정 전 결과). 봉인 결과는 에이전트가 읽지 않았고 아래 수치는 공개 가림 집계(1~9 칸 묶음·시점 간·조건 간 차분 가림)에서 생성. 참조 라벨은 코호트 규모 집계에만 사용, 성능 평가·최적화 없음. Ext-PE TEST 미사용. 커밋 없음.

## 0. 실행 기록(실패 포함)
| 실행 | 결과 | 처리 |
|---|---|---|
| RUN_07A(감사) | 성공 | 공개본 1차는 '아분절 단독' 칸을 양성·음성과 같은 묶음에 넣어 과도하게 가림 → 묶음 분리 후 봉인 결과에서 공개본만 재생성(1차본 보존) |
| RUN_07B | FAILED:TypeError | 01A ts() 의 시간대 없는 주문 시각을 UTC 방문 시각과 비교 → UTC 해석(01A 규칙) + 재현 시험 |
| RUN_07B b | 성공 | eGFR 계산 171명 중 T1 사용 가능 37명 → 원인 조사(아래 §4) |
| RUN_07B_20261128c | 성공 | 사전 등록 변경 1(R3b — 결과 확인 후 변경으로 표시) |

## 1. 질문별 답
| # | 질문 | 판정 | 결과 |
|---|---|---|---|
| 1 | CTPA 주문 식별 | 실제 확인 완료 — 불가 | poe 영상 주문 세부 종류 {'subtype:CT Scan': 1744, 'subtype:General Xray': 1027, 'subtype:Ultrasound': 106, 'subtype:MRI': 37, 'subtype:Noninvasive Vascular': 22, 'subtype:Nuclear Med': 12, 'subtype:Interventional Radiology': '<10'}. **poe_detail 에 영상 주문 항목 0개**(없음) → CTPA 와 다른 CT 구분 근거 없음. 처리 유형 New 2738·Change 43·D/C 168, 중단 연결 211/219 |
| 2 | T1 이전 영상 주문 중 CTPA | 판단 불가 | 위와 같은 이유. EXP-DO-06 의 123명은 모든 영상 주문, 이번 T_PRECT 는 'CT Scan' New 주문만 |
| 3 | 주문 전 판단 시점 확보 | 부분 확인 | 첫 CT 주문이 창 안에 있는 환자 123명 → T_PRECT(첫 CT 주문 −1초, CTPA 주문 전의 보수적 하한). 고정 시점의 주문 전 비율은 §2 |
| 4 | 가용 시각 엄격 처리 시 감소 | 실제 확인 완료 | 파이프라인은 이미 storetime(가용) 기준. 검체 채취(charttime)는 됐지만 결과 미저장인 환자: T_60 트로포닌 86·NT-proBNP 54·D-dimer 16명 — charttime 기준이었다면 들어왔을 결과(§3) |
| 5 | eGFR 계산 가능 | 실제 확인 완료 | 창 안 계산 eGFR 있는 환자 171명(나이 상한 비식별 환자는 제외 — 칸 가림). 판단 시점별 사용 가능은 §4 |
| 6 | eGFR 이 안전성 판단을 바꾸나 | 실제 확인 완료 | R2 대 R3b 차이 유형은 §4. REVIEW 행동은 모든 시점·조건에서 0 |
| 7 | D-dimer·임상 확률 개선 | 해결 실패(원천 부족) | Wells·Geneva(심박수 상호 배타 수정 후) 모든 시점 UNDETERMINED: UNDETERMINED 123 / UNDETERMINED 178. D-dimer 상태 집합에 AVAILABLE 없음 |
| 8 | 새로 활용 가능한 정보 | 부분 확인 | 계산 eGFR(R3b). 나머지 규칙 추가 없음(위험도 평가 역할 정보는 발생 근거로 쓰지 않음) |
| 9 | COPD 178명 판단 변화 | 실제 확인 완료 | COPD 는 모든 시점 SUPPORTED(H0 기록), PE 상태는 소수 칸으로 비공개, CKD·당뇨 모듈 UNKNOWN 유지 여부 §4 |
| 10 | DEV 급성 PE 고유 환자 | 실제 확인 완료 | CTPA 판독이 있는 DEV 환자 3947명(판독 4946건, 2건 이상 627명). 급성 판독이 있는 환자 349명, 급성 없이 아분절만 56명, 만성만 41명, 불확실 포함 23명, 음성만 3472명 |
| 11 | 만성질환별 코호트 | 실제 확인 완료 | §2 표(01A 규칙: 24시간 안 첫 CTPA, 환자당 1방문) |
| 12 | COPD 외 적합 질환 | 판단 | 단일 질환은 양성 10~17명으로 비슷. 통합(4개 중 1개 이상)이 양성 35명으로 가장 큼. 심부전은 Ly 외(2023)와 같은 가림 구조 — 재현 대상으로 적합 |
| 13 | 검사 전 정보 충분? | 원천 자료 부족 | 주문 전 시점에는 트로포닌·NT-proBNP 대부분 미저장(§3), 의사 가설·검사 전 확률·일측 하지 소견 없음 |
| 14 | 성능 평가 표본 | 부분 | §2 신뢰구간 — 만성질환 하위군 단독은 부족, 통합 또는 DEV 전체에서만 의미 있는 폭 |
| 15 | TEST 접근 사고 범위 | 실제 확인 완료(코드·기록) | 01A 로더가 TEST 행의 subject_id 만 판정 후 버리며 '버린 행 수' 1개 집계를 봉인 흐름표에 남김 → EXP-DO-06 감사 1차 공개본(공유 금지 보존)·대화 문맥에 그 수 1개 노출. TEST 라벨·판독문 열 참조·저장, 환자별 추론, 결과 집계, 개발 판단 활용 없음(코드 근거). 영향: 분할 크기 노출 — 라벨 정보 없음, 독립 평가 자격 유지로 판단(사용자 확인 권장). 이번 실행기는 TEST 행을 세지도 않음(시험 고정) |
| 16 | EXP-DO-08 비교 대상 | 제안 | §5 |

## 2. 개발 코호트(DEV, 환자당 1방문)
| 군 | PE 양성 환자 | PE 음성 환자 | 민감도 0.8 가정 시 95% CI |
|---|---|---|---|
| COPD | 10 | 168 | 0.49–0.94 |
| 심부전 | 12 | 203 | 0.55–0.95 |
| 천식 | 17 | 233 | 0.59–0.94 |
| CKD | 15 | 163 | 0.55–0.93 |
| 4개 중 1개 이상 | 35 | 510 | 0.64–0.90 |
| 복수 만성질환 | 13 | 176 | 0.50–0.92 |
| 4개 모두 없음 | 159 | 1287 | 0.73–0.85 |
- 군은 겹친다(합산 금지). '4개 중 1개 이상'과 '4개 모두 없음'은 서로 배타. 아분절 단독 양성은 별도 칸(일부 가림). CTPA 를 받지 않은 방문은 PE 음성이 아니라 '참조 검사 미시행'(예: 4개 모두 없음 군 방문 중 CTPA 없음 5797건). CTPA 시행 환자 결과를 전체 ED 환자로 일반화하지 않음.

## 3. 판단 시점(COPD 178명)
| 시점 | 첫 CT 주문과의 관계 | COPD | PE | REVIEW 행동 수 |
|---|---|---|---|---|
| T_ED | BEFORE_FIRST_CT_ORDER 123, NO_CT_ORDER_IN_WINDOW 55 | SUPPORTED 178 | 가림(1~9 칸) — 상태: SUPPORTED,UNKNOWN | 0 178 |
| T_30 | BEFORE_FIRST_CT_ORDER 108, NO_CT_ORDER_IN_WINDOW 55, AFTER_FIRST_CT_ORDER 15 | SUPPORTED 178 | 가림(1~9 칸) — 상태: SUPPORTED,UNKNOWN | 0 178 |
| T_60 | BEFORE_FIRST_CT_ORDER 91, NO_CT_ORDER_IN_WINDOW 55, AFTER_FIRST_CT_ORDER 32 | SUPPORTED 178 | 가림(1~9 칸) — 상태: SUPPORTED,UNKNOWN | 0 178 |
| T0 | BEFORE_FIRST_CT_ORDER 91, NO_CT_ORDER_IN_WINDOW 55, AFTER_FIRST_CT_ORDER 32 | SUPPORTED 178 | 가림(1~9 칸) — 상태: SUPPORTED,UNKNOWN | 0 178 |
| T_PRECT | BEFORE_FIRST_CT_ORDER 123 | SUPPORTED 123 | 가림(1~9 칸) — 상태: SUPPORTED,UNKNOWN | 0 123 |
| T1 | AFTER_FIRST_CT_ORDER 123, NO_CT_ORDER_IN_WINDOW 55 | SUPPORTED 178 | 가림(1~9 칸) — 상태: SUPPORTED,UNKNOWN | 0 178 |

결과 저장 시각 기준 검사 가용(환자 수, 검체 채취 여부·결과 저장 여부):
| 검사 | T_60 | T_PRECT | T1 |
|---|---|---|---|
| DDIMER | not_charted_by_T 162, charted_not_yet_stored 16 | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T |
| NTPROBNP | not_charted_by_T 124, charted_not_yet_stored 54 | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T |
| TROPONIN | not_charted_by_T 92, charted_not_yet_stored 86 | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T | charted_and_stored_by_T 118, not_charted_by_T 39, charted_not_yet_stored 21 |
| CREATININE | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T | charted_and_stored_by_T 64, charted_not_yet_stored 39, not_charted_by_T 20 | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T |
| CRP | 가림(1~9 칸) — 상태: charted_not_yet_stored,not_charted_by_T | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T | 가림(1~9 칸) — 상태: charted_and_stored_by_T,charted_not_yet_stored,not_charted_by_T |
| SAO2 | 가림(1~9 칸) — 상태: charted_and_stored_by_T,not_charted_by_T | 가림(1~9 칸) — 상태: charted_and_stored_by_T,not_charted_by_T | 가림(1~9 칸) — 상태: charted_and_stored_by_T,not_charted_by_T |

- T1 은 첫 CT 주문 이후(주문 있는 123명 전부). T_60 도 일부는 이미 주문 이후. T_PRECT 는 주문이 있는 환자만 정의 — 선택 편향.

## 4. eGFR(CKD-EPI 2021 계산)
| 시점 | R2(계산 없음) | R3(계산 추가) | R3b(변경 1: 값 없는 기록 eGFR 해석 제외) | R2 대 R3b 차이 유형 |
|---|---|---|---|---|
| T_ED | METADATA_MISSING 178 | METADATA_MISSING 178 | 가림(1~9 칸) — 상태: MAPPING_MISSING | 가림(1~9 칸) — 상태: TYPE7 |
| T_30 | METADATA_MISSING 178 | METADATA_MISSING 178 | 가림(1~9 칸) — 상태: MAPPING_MISSING | 가림(1~9 칸) — 상태: TYPE7 |
| T_60 | 가림(1~9 칸) — 상태: METADATA_MISSING | 가림(1~9 칸) — 상태: METADATA_MISSING | 가림(1~9 칸) — 상태: AVAILABLE,MAPPING_MISSING | 가림(1~9 칸) — 상태: TYPE7 |
| T0 | 가림(1~9 칸) — 상태: METADATA_MISSING | 가림(1~9 칸) — 상태: METADATA_MISSING | 가림(1~9 칸) — 상태: AVAILABLE,MAPPING_MISSING | 가림(1~9 칸) — 상태: TYPE7 |
| T_PRECT | METADATA_MISSING 123 | METADATA_MISSING 106, AVAILABLE 17 | AVAILABLE 62, MAPPING_MISSING 61 | 가림(1~9 칸) — 상태: TYPE4,TYPE7 |
| T1 | METADATA_MISSING 178 | METADATA_MISSING 141, AVAILABLE 37 | AVAILABLE 162, MAPPING_MISSING 16 | 가림(1~9 칸) — 상태: TYPE4,TYPE7 |
- R3 에서 사용 가능이 적었던 원인: 값·단위가 빈 기록 eGFR 이 같은 시각에 있으면 해석 계층이 '더 새로운 결과 대기'(NEWER_RESULT_PENDING)로 읽음(합성 재현). R3b 는 결과 확인 후 변경 — 사후 조건으로 표시.
- CKD 모듈(ckd04a) 결정: R2 T1 UNKNOWN 178 / R3b T1 UNKNOWN 178 / R3b T_PRECT UNKNOWN 123 — 계산 eGFR 이 생겨도 CKD 판단은 변하지 않음(지속 3개월 기준 미충족·이전 기록 부족 추정, 사유 비공개 — 확인 필요). 판단 변화 유형은 발화(TYPE4)만.
- 계산값은 안정 상태 미평가, 단일 측정으로 CKD 진단하지 않음, PE 근거 아님.

## 5. 다음 연구(EXP-DO-08) 제안
- 코호트: DEV 의 CTPA 시행 환자 전체(만성질환 4종 유무로 층화), 환자 단위 교차검증, TEST 는 최종 1회.
- 시점: 고정 시점(T_ED·T_30)을 주 분석(CTPA 미시행 환자에도 적용 가능), T_PRECT 는 주문 있는 환자 보조 분석.
- 기준선: 질병별 독립 CDSS, FLAT, 개정 Geneva(완전 점수 가능 환자 — 현재 0명이므로 계획상 '적용 불가'로 보고), 활력·검사 기반 단순 통계 기준선(로지스틱 등, 환자 단위 교차검증), 기존 M_ADI(독립 CDSS 대비 결정 우위 없음 유지).
- 주 지표: 같은 경고 수에서 PE 발견, 민감도·특이도·AUROC·AUPRC, 판단 보류율, 환자 단위 신뢰구간. 결과를 보기 전 사전 등록.
- 병목: 검사 전 시점에는 핵심 검사 결과가 대부분 아직 없음 → 정보 선택 연구(연구 E)는 '아직 모르는 결과를 미리 알고 고르지 않도록' 관측 시점 기준 설계 필요.

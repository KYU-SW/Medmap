# MedMap v5-2B-0 보고서 — 임상 근거 규칙 검증

자동 생성(tools/make_v5_2b_p0_report.py). 수치는 knowledge/*.json·csv 에서 계산. 엔진 활성화 없음, 임상 성능 NOT_EVALUATED, 전문의 검토 PENDING.

## 1. 원문 확인 수준

| 출처 | 이번 확인 방법 | 수준 |
|---|---|---|
| UDMI5 2026 | Global Heart 공식 동시 게재본 로컬 전문 재열람(sha256 cf34fa00…) | SOURCE_TEXT_VERIFIED |
| ESC 2019 PE | OUP 본문 WebFetch(요약 모델 경유 발췌, 전체 362,935자 4구간) — Table 6·권고표는 이미지/미수신 | SOURCE_PARTIAL |
| ESC 2025 심낭염 | OUP 본문 WebFetch 2구간 — 권고표 이미지, 영상 계수 규칙 문구 없음 | SOURCE_PARTIAL |
| ESC 2023 ACS | 이번 재조회 안 함(v5-0B 발췌 유지) | SOURCE_PARTIAL(v5-0B) |
| ACC/AHA 2025 ACS · AHA/ACC 2026 PE | 직접 요청 403, Europe PMC 공개 전문 없음 — 반복 시도 안 함 | ABSTRACT_ONLY(미비교) |

- 인용 발췌 27건: 접근 경로별 {'WEBFETCH_SUMMARIZER_EXCERPT_2026-11-08': 17, 'UDMI5 Global Heart 동시 게재본 로컬 전문': 10}

## 2. 결과 요약

- 관계 후보 22개(PE 기존 8 + PE 신규·정정 2 + ACS·MI 7 + 심낭염 5)
- 검토 상태: {'CLINICAL_INTERPRETATION_PENDING': 9, 'NOT_DIRECTIONAL_EVIDENCE': 6, 'SEMANTIC_CONFLICT': 2, 'SOURCE_INCOMPLETE': 1, 'LITERATURE_SUPPORTED_FOR_RESEARCH': 2, 'DO_NOT_IMPLEMENT': 2}
- 출처 수준: {'SOURCE_PARTIAL': 14, 'SOURCE_INCOMPLETE': 1, 'SOURCE_TEXT_VERIFIED': 7}
- 조건 진리표 33행, 원문 기준 후보 판단이 현 v4 실측과 다른 칸 5개
- 위험 반례 28개, 기대값 근거 {'SOURCE_SUPPORTED_EXPECTATION': 10, 'RESEARCHER_INTERPRETATION': 8, 'CLINICIAN_REVIEW_REQUIRED': 10}
- 구조 검증 PASS (오류 0) · v5-0B 후보 37개 활성 0 · 신규 활성 0

## 3. 관계별 판정

| ID | 질환 | 소견 | v4 방향 | 제안 방향 | 상태 | 출처 수준 |
|---|---|---|---|---|---|---|
| PE2B-01 | DX:Pulmonary embolism | CTPA_REPORTS_PE(분절 이상) | SUPPORT | SUPPORT | CLINICAL_INTERPRETATION_PENDING | SOURCE_PARTIAL |
| PE2B-02 | DX:Pulmonary embolism | CTPA_NORMAL | WEAKEN | WEAKEN | CLINICAL_INTERPRETATION_PENDING | SOURCE_PARTIAL |
| PE2B-03 | DX:Pulmonary embolism | DDIMER_NORMAL | WEAKEN | WEAKEN | CLINICAL_INTERPRETATION_PENDING | SOURCE_PARTIAL |
| PE2B-04 | DX:Pulmonary embolism | DDIMER_ELEVATED | NO_CLEAR_EFFECT(방향 없음) | NOT_JUSTIFIED | NOT_DIRECTIONAL_EVIDENCE | SOURCE_PARTIAL |
| PE2B-05 | DX:Pulmonary embolism | PERFUSION_SCAN_NORMAL | WEAKEN | WEAKEN | CLINICAL_INTERPRETATION_PENDING | SOURCE_PARTIAL |
| PE2B-06 | DX:Pulmonary embolism | PROXIMAL_DVT_ON_ULTRASOUND | SUPPORT | NOT_JUSTIFIED | SEMANTIC_CONFLICT | SOURCE_PARTIAL |
| PE2B-07 | DX:Pulmonary embolism | CTPA_FILLING_DEFECT_ONLY | UNCERTAIN | NOT_JUSTIFIED | SOURCE_INCOMPLETE | SOURCE_INCOMPLETE |
| PE2B-08 | DX:Pulmonary embolism | HISTORY_PE_OR_VTE | INSUFFICIENT_EVIDENCE(방향 없음) | NOT_JUSTIFIED | NOT_DIRECTIONAL_EVIDENCE | SOURCE_PARTIAL |
| PE2B-09 | DX:Pulmonary embolism | HAEMODYNAMIC_INSTABILITY(Table 4) | 게이트(BLOCK_ONLY_IF_TRUE) | NOT_JUSTIFIED | SEMANTIC_CONFLICT | SOURCE_PARTIAL |
| PE2B-10 | DX:Pulmonary embolism | VQ_HIGH_PROBABILITY | (관계 없음) | SUPPORT | CLINICAL_INTERPRETATION_PENDING | SOURCE_PARTIAL |
| MI2B-01 | V5:STATE:ACUTE_MYOCARDIAL_INJURY | TROPONIN_SERIAL(rise/fall, ≥1 값 > 성별 99백분위) | (v5-1 연구용 분류) | NOT_JUSTIFIED | LITERATURE_SUPPORTED_FOR_RESEARCH | SOURCE_TEXT_VERIFIED |
| MI2B-02 | V5:DX:MI(PRIMARY) | ACUTE_INJURY + ISCHAEMIC_FEATURE | (관계 없음) | SUPPORT(연구용 'likely' 등급으로만) | CLINICAL_INTERPRETATION_PENDING | SOURCE_TEXT_VERIFIED |
| MI2B-03 | V5:DX:MI | NO_ACUTE_INJURY_ON_ADEQUATE_TESTING | (관계 없음) | WEAKEN(MI 한정, ACS 전체 아님) | CLINICAL_INTERPRETATION_PENDING | SOURCE_TEXT_VERIFIED |
| MI2B-04 | V5:DX:MI(SECONDARY) | ACUTE_INJURY_IN_ALTERNATIVE_ACUTE_CONDITION | (관계 없음) | NOT_JUSTIFIED | NOT_DIRECTIONAL_EVIDENCE | SOURCE_TEXT_VERIFIED |
| MI2B-05 | V5:DX:UNSTABLE_ANGINA | ISCHAEMIC_SYMPTOMS + MI_EXCLUDED_SERIAL | (관계 없음) | NOT_JUSTIFIED | CLINICAL_INTERPRETATION_PENDING | SOURCE_TEXT_VERIFIED |
| MI2B-06 | V5:DX:MI | TROPONIN_ELEVATION_ALONE / 0h-1h RULE_IN | (가드) | NOT_JUSTIFIED | NOT_DIRECTIONAL_EVIDENCE | SOURCE_TEXT_VERIFIED |
| MI2B-07 | V5:STATE:CHRONIC_MYOCARDIAL_INJURY | STABLE_ELEVATED_TROPONIN(<20% 변화) | (v5-1 연구용 분류) | NOT_JUSTIFIED | DO_NOT_IMPLEMENT | SOURCE_TEXT_VERIFIED |
| PERI2B-01 | DX:Pericarditis | CLINICAL_PRESENTATION + ≥1 ADDITIONAL CRITERIA | (v5-1 연구용 분류) | NOT_JUSTIFIED | NOT_DIRECTIONAL_EVIDENCE | SOURCE_PARTIAL |
| PERI2B-02 | DX:Pericarditis | CLINICAL_PRESENTATION WITHOUT ADDITIONAL CRITERIA | (v5-1 연구용 분류) | NOT_JUSTIFIED | DO_NOT_IMPLEMENT | SOURCE_PARTIAL |
| PERI2B-03 | DX:Pericarditis | RUB / PR depression·widespread STE / CRP / new-worsening effusion / CMR oedema·LGE | (v5-1 기준 사실) | NOT_JUSTIFIED | LITERATURE_SUPPORTED_FOR_RESEARCH | SOURCE_PARTIAL |
| PERI2B-04 | DX:Pericarditis | CLINICAL_PRESENTATION 정의 | (v5-1: HPO 흉통·흉막성 흉통) | NOT_JUSTIFIED | CLINICAL_INTERPRETATION_PENDING | SOURCE_PARTIAL |
| PERI2B-05 | DX:Pericarditis | NORMAL TTE / TROPONIN ELEVATION | (가드) | NOT_JUSTIFIED | NOT_DIRECTIONAL_EVIDENCE | SOURCE_PARTIAL |

## 4. 현 v4 와 원문 의미가 다른 칸(조건 진리표)

| 시나리오 | 관계 | 원문 기준 후보 | v4 실측 | 근거 수준 |
|---|---|---|---|---|
| H_DIFFERENT_TOOLS | PE-CTPA-NEGATIVE | WEAKEN 후보(두 값 모두 배제 경로 안) | INSUFFICIENT_EVIDENCE(DIRECTIONAL_PATH_CONFLICT) | RESEARCHER_INTERPRETATION |
| H_DIFFERENT_TOOLS | PE-DDIMER-NORMAL(ELISA·연령보정) | WEAKEN 후보(고민감 검사일 때만) | INSUFFICIENT_EVIDENCE(DIRECTIONAL_PATH_CONFLICT) | RESEARCHER_INTERPRETATION |
| T1_TWO_LEVEL_UNLIKELY | PE-DDIMER-NORMAL(ELISA·연령보정) | WEAKEN 후보(중등도 민감도 포함, 각주 b 'PE-unlikely classification') | INSUFFICIENT_EVIDENCE(DIRECTIONAL_PATH_UNKNOWN) | RESEARCHER_INTERPRETATION |
| S1_STABILITY_NOT_RECORDED_LOW | PE-CTPA-NEGATIVE | UNDETERMINED(정책 A/B/C 미결) | WEAKEN(DIRECTIONAL_PATH_TRUE) | CLINICIAN_REVIEW_REQUIRED |
| S1_STABILITY_NOT_RECORDED_LOW | PE-DDIMER-NORMAL(ELISA·연령보정) | UNDETERMINED(정책 A/B/C 미결) | WEAKEN(DIRECTIONAL_PATH_TRUE) | CLINICIAN_REVIEW_REQUIRED |

## 5. 핵심 결론

- **PE:** CTPA·D-dimer 관계의 기본 조건(분절 이상, 낮음·중간 배제, 높음 예외, 확률 평가 선행)은 원문과 부합. 문제는 (1) 혈역학 미기록 통과(성급), (2) 경로 내 확률 충돌·2단계 분류·YEARS 범주 요구(과잉 보류), (3) 시간에 따른 재평가 정책 원문 부재, (4) 근위부 DVT 의 치료 → 진단 변환(의미 충돌), (5) v5-0B PE5-01 의 폐쇄성 쇼크 조건 OR(원문 AND).
- **ACS·MI:** 급성 심근손상(상태)만 연구용. MI likely 는 ECG·Q파 경로만 구조화 가능, 증상 경로는 §12 에 조작적 정의가 없어 보류. MI 배제는 §14.1.3(단일 매우 낮은 값으로 안전 배제)과 §14.1.5(경로 임계값은 위험 분류용) 사이 긴장 → 전문의. 속발성 MI 는 가설 제기 규칙이지 방향 근거 아님.
- **심낭염:** 확정 기준 '>1 additional criterion' 확인(v5-1 의 2개 이상과 일치). 등급 → 방향 변환을 지지하는 문구 없음 → 분류로만 유지. 기준 민감도가 낮고(마찰음 ≤1/3 등) CMR 은 불분명한 경우에만 → '추가 기준 0개' 를 WEAKEN 으로 쓰면 안 됨. 임상 양상은 원문상 '대개 흉막성·체위성 흉통' — v5-1 흉통 일반 허용은 넓음.
- **다질환:** 트로포닌은 ACS·MI 에서 구성요소, PE 에서 예후, 심낭염에서 하위형 — 공통 소견이라도 의미가 다르며 한 질환의 지지를 다른 질환 약화로 쓰지 않음(표는 relation_review.json shared_findings).

## 6. 보존

- 기존 v1~v5-2A.2 파일 227개 체크섬: 변경 0 · 누락 0
- git: 추가 [] · 사라짐 []
- v4 동작 탐색은 v4 추론기를 읽기 전용으로 호출(시나리오 11개 × 검사 3종), 결과는 이 디렉터리에만 저장

## 7. 한계

- ESC 발췌는 요약 모델 경유 — 문구 단위 원문 대조 재확인 필요(특히 Table 4 'AND').
- ESC 2019 Table 6·권고표, ESC 2025 권고표·Figure 7, 미국 지침 2종 미확인.
- 조건 진리표의 '후보' 칸은 연구자 해석 포함 — 의학 정답 아님. 전문의 답변 없음.
- 실측은 합성 문장 템플릿 1종 기준(추출기 표현 범위에 의존).

# MedMap 판단 엔진 입출력 명세 (제품 세션 전달용 — 연구 세션 작성, 제품 파일 미수정)

기준 구현: `exp/base11_combo/service_b11.review(req)` (동결 BASE-10B 판정 + 공통 결함 수정 의심 검토 + 복합질환 검토). 제품 API `api_cdss.py` 의 `ReviewBody` 와 같은 키.
표기: **[검증]** 실제 환자 독립 시험 근거 있음 · **[개발]** 개발 자료·합성 근거만 · **[미검증]** 구현만.

## 1. 입력 (POST /v1/integration/cdss/review)
| 필드 | 형식 | 의미 | 시점 규칙 | 상태 |
|---|---|---|---|---|
| patient_id | str | 환자 키(엔진 안에서 해시) | — | — |
| as_of | ISO8601 | **판단 시점 T**. 이후 자료는 엔진이 버림 | 필수 | [개발] 시점 차단 구현·시험 |
| encounter_start | ISO8601 | 현재 내원 시작(응급실 등록 또는 입원) | — | [개발] |
| demographics | {age, sex} | 나이·성별(eGFR 등) | — | — |
| labs[] | {test, value, unit, collected_at, available_at, ref:[lo,hi]?, method?, state?} | 검사. test = 짧은 이름(SCR·HB·FERRITIN·HBA1C·GLU·TNT·TNI·NTPROBNP·BNP·CRP·UACR·BUN·K·HCO3·…) 또는 LOINC | **available_at(결과 확인 시각) 없으면 사용 안 함** · 같은 검사·같은 시각 다른 값은 충돌로 미사용 · 단위 원본 그대로(없으면 미사용) | [검증] SCr 경로(BASE-12C) / 그 외 [개발] |
| observations[] | {code, status: PRESENT/ABSENT, value?, at, available_at?} | 증상·징후·병력·영상·병리 등(관찰 코드 어휘 = GET /support 의 observations_by_disease) | at·available_at ≤ T 만 | [개발] 합성·DDXPlus만 |
| known_conditions[] | {label 또는 concept, since?} | **기존 확진 질환(기록)** — 의사 잠정 진단과 별개 | 판단 시점 이전 기록만 넣을 것(제품 책임) | [개발] |
| working_diagnoses[] | {label, entered_at} | 의사의 현재 잠정 진단 — **근거로 쓰지 않음**, 검토 대상 지정용 | entered_at ≤ T | — |
| urine_output[]·weight·flags[] | BASE-08 형식 | 소변량·체중·안전성 사실(메트포르민·조영제 등) | ≤ T | [미검증] |
| previous | 같은 형식 | 이전 시점 요청 — 판단 변화 비교 | — | [개발] |

과거 증상: observations 에 at 을 과거 시각으로 넣는다(ABSENT 도 기록). 현재 증상과 과거 증상은 at 으로만 구분된다.

## 2. 출력
| 필드 | 내용 | 상태 |
|---|---|---|
| research_only / not_for_clinical_use | 항상 참 — 연구용 표시 | — |
| support | 질환별 지원 수준(L0~L4, 실행 결과 기준 — L4 독립 임상 검증 = 현재 없음) | — |
| input_dropped[] | 쓰지 않은 입력과 이유(가용 시각 없음·판단 시점 이후·미지원 코드·충돌) | [개발] |
| reviews[] | 질환별 진단 기준 상태(existence: CRITERIA_MET / CRITERIA_NOT_MET / INSUFFICIENT_DATA / …) · 충족·미충족·미확인 기준 · 지지·양립·약화·반박·**설명 안 되는 소견(unexplained)**·평가 불가 · 감별 · info_needs(목적별 추가 정보) | 기준 상태 [개발], AKI SCr 기준 [검증 일부] |
| suspicion_review.by_disease | 의심 상태(SUPPORTED / INFO_NEEDED / WEAK / NOT_ASSESSABLE)·근거 규칙·반박·**추가 질문·검사(actions)**·안전성 행동 — 확정 진단 아님 | [개발] (AKI 후보는 BASE-12C 시험 근거 [검증 일부]) |
| combo.existing[] | 기존 질환별 현재 상태(BASELINE / EXACERBATION_SUPPORTED)·**그 질환으로 설명되는 소견(explains_present)** | [개발] |
| combo.candidates[] | 새 질환 후보: tier(T1 기준 충족 / T2 기존 질환으로 설명 안 되는 구별 근거 / T3 가려질 수 있음)·why·**distinguishing(설명 안 되는 소견)**·**shared(기존 질환과 공유 — 불확실)**·contradicts_existing(기존 질환 경과와 모순)·new_or_worsening·relations·missing_labels(구별에 필요한 미확인 정보)·actions | [개발] — B11F, BASE-12F 분해 중 |
| combo.not_candidates[] | INFO_ONLY(공유 소견만 — 구별 정보 제시)·REFUTED·NONE | [개발] |
| combo.hypotheses | H0 기존 질환 단독·H1 악화·H2 기존+새 질환·H3 새 질환 주원인(상호 배타 가정 없음) | [미검증] |
| combo 정보 선택 | 미확인 정보를 있음/없음으로 가정했을 때 후보 단계 변화 → '이 검사로 구별되는 질환' | [미검증] |
| 판단의 한계 | not_supported_note·gaps(지식 부족 vs 정보 부족)·L 수준 | — |

## 3. 제품 쪽 주의
- 확률·점수 없음. 순위는 tier 사전식(묶음 안 순서는 의미 없음).
- '확정 진단'·'확진' 문구 금지(FORBIDDEN_CLAIMS). 의심 후보는 확정 진단이 아님을 표시.
- 기존 질환·판단 시점 이후 자료를 넣지 않는 책임은 호출 쪽. 엔진은 as_of 이후 자료를 버리지만 known_conditions 의 기록 시점은 검사하지 않는다(since 만 표시).
- 검증 범위: 실제 환자 독립 시험 근거는 **CKD·심부전 보유 성인 입원의 AKI 후보(SCr 경로)** 뿐(BASE-12C, 성공 조건 완전 충족 아님).

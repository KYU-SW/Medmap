# EXP-DO-03A 지표 정의 (사양 §11) — 결과 계산 전에 작성 (2026-11-24)

모든 지표는 **합성 구조 검증 시나리오**(scenarios/synthetic_scenarios.py, 전문가 미검증) 위에서만 계산한다. 임상 성능이 아니다.
"설계 라벨"은 시나리오를 만들 때 넣은 소견 묶음이다(임상 정답 아님): `designed.PE ∈ {CUE, CONSIDER, NONE}`, `designed.COPD ∈ {True, False}`.
산출 불가 지표는 값을 만들지 않고 `NOT_EVALUABLE` 과 사유를 적는다.

## 방법별 'PE 표시 범주' (공통 정의)
| 방법 | REVIEW(검토 표시) | HOLD(보류로 보임) | NOT_SHOWN |
|---|---|---|---|
| M0a assess_working_dx | SIGNAL | — (01A HOLD 는 원 엔진 출력에 PE 가 없음) | NO_SIGNAL·HOLD |
| M0b 01B coexistence_audit | COEXISTENCE_REVIEW | HOLD_INSUFFICIENT_EVIDENCE·HOLD_MISSING_INFORMATION | NO_ADDITIONAL_SIGNAL·NOT_APPLICABLE |
| M0c PCT | SIGNAL | — | NO_SIGNAL·HOLD |
| M1 합집합 | 상태 SUPPORTED·CONFLICT | — | 그 외 |
| M2·M3 | 처분 RETAINED | HELD_UNKNOWN·HELD_WEAKENED | NOT_APPLICABLE·NO_KNOWLEDGE·EXCLUDED_VERIFIED |
M0a·M0c 는 COPD 기록 없는 사례에서 실행 불가(NOT_RUN) — 분모에서 빼고 따로 센다.

## A 후보 유지
- A1 `PE 검토 유지율` = (#designed.PE=CUE 이고 PE=REVIEW) / (#designed.PE=CUE, 그 방법이 실행된 사례)
- A2 `PE 가시 유지율` = (#designed.PE∈{CUE,CONSIDER} 이고 PE∈{REVIEW,HOLD}) / (#designed.PE∈{CUE,CONSIDER})
- A3 `기존이 놓친 후보 유지` = #(M0a 가 NOT_SHOWN 이고 해당 방법이 REVIEW 또는 HOLD) — 사례 id 목록
- A4 `동시 질병 모두 유지율` = (#designed.COPD=True·PE=CUE 이고 COPD·PE 모두 가시) / (#해당 사례). M0 는 COPD 를 '현재 진단'으로 전제하므로 COPD 가시 = 참으로 둔다.
- A5 `잘못된 검토 표시` = #(designed.PE=NONE 인데 PE=REVIEW)

## B 경고 품질 (경고 정책: RAW_PER_FIRING / RAW_PER_RULE / GROUPED, alert_management.py)
- B1 전체 경고 수, 수준별 수(INFORMATION / REVIEW_RECOMMENDED / URGENT_REVIEW / DEFERRED)
- B2 `중복 경고` = 경고 수 − 서로 다른 (수준, 근거 단위 집합) 수. 근거 단위 = 환자 수준 독립 근거 묶음(integration.patient_units, 모든 방법에 같은 묶음 적용)
- B3 `구별 정보 없는 경고` = 근거 관측이 전부 공유 비특이(NONSPECIFIC)·비정보(NOT_INFORMATIVE) 역할인 INFORMATION 경고 수
- B4 `검토 가치 비율` = (REVIEW_RECOMMENDED + URGENT_REVIEW) / 전체 경고
- B5 `양성 유지하며 경고 감소` = (GROUPED 전체 경고 − RAW 전체 경고) / RAW 전체 경고, 단 A1 이 같을 때만 보고(다르면 감소율 해석 금지)
- '불필요 경고'의 임상적 정의(의사가 불필요하다고 판정)는 **NOT_EVALUABLE**(전문가 판정 없음). B2·B3 은 그 대리 지표다.

## C 근거 통합
- C1 `출처 보존율` = (판단층 귀속 간선 중 환자 원천(source_id·source_type)과 지식 단언 출처가 모두 있는 수) / 귀속 간선 수
- C2 `중복 탐지` = 설계한 의존 묶음(designed_dependencies) 중 같은 독립 묶음으로 묶인 수 / 설계 수 (현재 S09 1건 — 소표본, 비율 해석 금지)
- C3 `시간 순서 보존` = 사례별 판단층 timeline 이 (available_at, obs_id) 정렬과 같고, 시점 이후 근거가 모두 excluded 에 있는가(참/거짓)
- C4 `지지·반박 연결 정확도` — 독립 참조(사람 라벨)가 없어 **NOT_EVALUABLE**. 대리: 03A 근거 분류 ↔ 01B coexistence_audit 잔여 분류의 일치(같은 지식의 다른 구현 간 일치 — 정확도 아님)
- C5 `충돌 탐지` = 설계한 충돌(S08) 중 CONFLICT 로 기록된 수 / 설계 수

## D 환자 KG
- D1 생성 성공 수 / 실행 수, D2 관계 일관성 = 02B validators.run_all 의 FATAL/ERROR 0 + 03A validate_integrated 문제 0,
  D3 환자 간 혼합 = 두 환자 동시 처리 시 다른 환자 관측·판단 노드가 섞인 수(0 기대), D4 출처 추적 = C1, D5 시간순 재구성 = C3

## E 유지보수
- E1 새 모듈 추가 시 엔진 코드(md03a/*.py) SHA 변화 여부, E2 COPD·PE 출력(정규 JSON) 변화 여부(추가 전후),
- E3 PE 모듈 데이터 변경(관계 1개 제거) 시 COPD 출력 변화 여부, E4 모듈 단위 지식 해시·파일 SHA 기록 여부

## F 성능
- F1 시나리오당 실행 시간(KG 생성 / 모듈 실행 / 통합), 반복 5회 중앙값, F2 tracemalloc 최대 메모리,
- F3 모듈 수 k ∈ {2, 4, 8, 16, 32, 64}(PE 모듈 데이터를 다른 module_id 로 복제한 합성 부하 — SYNTHETIC_LOAD) 처리 시간,
- F4 KG 생성 비용: 근거 수 n ∈ {10, 100, 1000} 합성 근거

## 판정 표기
- CONFIRMED: 코드·테스트로 결정론적으로 확인된 구조 성질(합성 입력 한정)
- SUPPORTED_EXPLORATORY: 합성 시나리오에서 관찰된 차이(시나리오 설계에 의존, 일반화 불가)
- NOT_EVALUABLE: 독립 참조·실데이터·전문가 판정이 없어 산출 불가

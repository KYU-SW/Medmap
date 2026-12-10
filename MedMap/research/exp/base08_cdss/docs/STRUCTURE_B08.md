# 공통 기능 대 신장 전용 기능, 새 질환 등록 절차 (BASE-08, 2026-12-01)

## 1. 구분(코드 위치 기준)
| 층 | 공통(질환 무관) | 신장(AKI·CKD) 전용 |
|---|---|---|
| 입력·표준화 | `base02_integration`(통합 근거 계약 ucontract, 제품·팀·MIMIC 어댑터, 환자 혼입 차단 merge) · `base04_lab_interp`(검사 카탈로그·UCUM 단위·가용 시각·검출 한계) · `base05_dx_review/adapter_lab_b05` | 크레아티닌·eGFR·UACR 항목 정의(카탈로그 안 항목일 뿐 구조는 공통) |
| 시간 해석 | `base08_cdss/timeseries_common_b08`(측정 대 이전 값 유지, 끝 시각 ≤T 구간 누적, 사건 추적·반전 유지·재발) | `base03_renal_knowledge/renal_interp`(SCr 점·기저치·48h/7일·소변량 기준 literal·eGFR 선택), `aki_state_b08`(KDIGO·ADQI 상태 규칙) |
| 규칙 추론 | 04B-B0 엔진(md04 모듈 형식·STRICT/DEFEASIBLE 규칙·발화·결정) · 가설 경로 분리 `hyp_guard_b06`(@HYP) | `renal_modules_v2.yaml`(KDIGO AKI 2012·CKD 2024 규칙), `engine_b03.assess`(AKI·CKD 보고 라벨) |
| 진단 검토 | `dx_review_b05`·`review_b06`(소견 A~I 분류, 지지·약화·모순·미설명·평가 불가, 감별·공존, 근거 의존성) · `service_b08`(흐름 연결·존재/활성/중증도/확실성 분리·재평가 차이·원본 근거) | `review_knowledge_b05.yaml` 의 AKI·CKD 항목(기준 목록·모순 표·감별) · `ckd_status_b07b`(CKD 기준별 상태) |
| 추가 정보 | `info_select_b06`(정보 상태 7종·판단 변화·등급·동순위, 확률·비용 없음) | `info_items_b06.yaml` 의 신장 항목 17개 |
| 안전성 | 진단과 분리된 안전성 목록·평가 가능 여부 표시(service_b08) | 메트포르민·조영제·신독성 약물 규칙(renal_safety_b03, t2d04a) |
| 제품 연동 | `/v1/integration/cdss/*`(api_cdss) · 의사 화면 `CdssReviewSection` | 화면 문구(질환 이름·기준 이름) |

## 2. 새 질환 등록에 필요한 것(체크리스트)
1. 질환 정의·출처(정식 지침 원문 위치) — `sources_*.yaml`
2. 진단 기준 literal 과 규칙(STRICT/DEFEASIBLE, 충족·관측 미충족·미확인 구분) — 질환 모듈 yaml(md04 형식)
3. 관련 증상·검사 → 기존 카탈로그 개념 대응(없으면 카탈로그에 항목 추가: 단위·참고범위·가용 시각)
4. 지지·약화·반박 관계, 모순(주장 속성 대 관측) 표, 감별 후보 — `review_knowledge` 항목
5. 세부 유형·중증도 규칙
6. 추가 확인 정보 항목(무엇을 해결하는지·목적·근거) — `info_items` 항목
7. 안전성 규칙(진단과 분리) — 별도 모듈
8. 의사 입력 이름 → 개념 대응(현재 `cases_b05.LOOKUP`) 과 `service_b08.SUPPORT` 등록(지원 수준·근거)
9. 검증 증례: 지침에서 손으로 도출한 기대값(엔진 출력 복사 금지) + 경계·정보 부족·모순·공존·미래 정보 시험

## 3. 공통 엔진 수정이 필요한 경우
- 필요 없음: 기준이 기존 검사 해석 literal(값·참고범위·시간 창)로 표현될 때 — 지식 파일(1~8)만 추가.
- 필요: 질환 전용 파생 계산(예: 신장의 기저치·48h 변화, 폐색전증의 점수 규칙)이 있으면 renal_interp 같은 해석 모듈 1개를 추가하고 `post_interpret` 훅에 연결. 공통 엔진·검토 층 코드는 그대로.
- 알려진 제약: 의사 입력 이름 대응표가 코드(`cases_b05.LOOKUP`)에 있음 → BASE-09 에서 지식 파일로 옮길 대상. 시간 창 처리는 공통 모듈이 있으나 기존 renal_interp 는 아직 자체 구현(이번에 엔진 무수정 — 실데이터 동결 보호).

## 4. BASE-09 질환 확대 계획(준비 상태까지만)
- 1순위 후보: 이미 엔진에 모듈이 있는 COPD 악화·폐색전증 단서 — 위 체크리스트 1~9 를 채워 '부분 지원'에서 '연구용 지원'으로 올리는 순서.
- 선행: LOOKUP 을 지식 파일로 이동, timeseries_common 을 renal_interp 에도 적용(실데이터 재검증 RUN 뒤 — 동결 해제 시점).

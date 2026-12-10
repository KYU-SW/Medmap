# 새 질환 등록 방법 (BASE-09, 2026-12-01)

공통 엔진(04B-B0 규칙 엔진)·검토 층(review_b09)·서비스(service_b09)·제품 API·화면 코드는 **수정하지 않는다**. 아래 파일만 추가한다. 실제 확인: `tests/test_b09.py::TestRegistration`(시험 전용 질환을 임시 파일로만 등록 → 기준 충족·미충족 판정까지 실행).

## 1. 필수 파일
| 순서 | 파일 | 내용 | 검증(등록기가 거부하는 경우) |
|---|---|---|---|
| 1 | `sources_local/<원문>` + `knowledge/sources_b09.yaml` 항목 | 지침 원문 로컬 사본(해시) | 출처 id 없음 · 원본 해시 불일치 |
| 2 | `knowledge/diseases/<질환>.yaml` (질병 지식 묶음) | 정의·적용 범위·소견(findings)·관찰 어휘·진단 경로(criteria)·반박(refuting)·약화·양립 소견·위험인자·중증도/세부 유형·감별·공존·추가 정보·안전성·미구현 | 인용(quote)이 로컬 원문에 없음 · literal 미정의 · 위험인자를 진단 기준에 사용 · 의사 가설(hyp:)을 전제로 사용 · 이름 중복 |
| 3 | `knowledge/concepts_b09.yaml` 한 줄 | 질병 개념 id·표준 코드(SNOMED 등 — 로컬 원본 확인) | — |
| 4 | (필요할 때만) `knowledge/lab_catalog_b09_add.yaml` | 새 검사(LOINC·표준 단위·허용 단위·값 규칙) | b05 카탈로그와 개념 이름 중복 |

의사 입력 이름은 묶음의 `labels` 에서 자동 등록(BASE-08 의 코드 상수 `cases_b05.LOOKUP` → 지식 파일 `names_b09.yaml` + labels 로 이동).

## 2. 소견(findings) 종류 — 공통 해석기 `finding_interp_b09` 8종
`LAB_THRESHOLD`(표준 단위 최신값 비교, 해석 제한 관찰 시 보류) · `LAB_REF`(검사실 참고범위) · `LAB_REF_ANY`(여러 결과 중 하나라도 범위 밖) · `COUNT_DISTINCT`(확인 검사 수 — 같은 검사는 다른 시점만) · `ANY`(하위 literal 중 하나) · `OBS_THRESHOLD`(관찰 수치) · `OBS_CATEGORY`(관찰 범주: 일치/보류/불일치/미상) · `SERIAL_CHANGE_ASSERTED`(유의 변화 판정 입력).
기존 해석 literal(`*_above_lab_ref`·`*_below_lab_ref`·`rome_*`·`LAB:*`)과 다른 묶음의 `state:<질환>_CRITERIA_MET` 를 그대로 참조할 수 있다.

## 3. 공통 엔진 수정이 필요한 경우(예외)
위 8종으로 표현할 수 없는 질환 전용 계산(예: 신장 기저치·48시간 변화 — `renal_interp`, 점수 계산 규칙)이 있을 때만 해석 함수 1개를 추가해 `engine_b09.run` 의 해석 후처리 목록에 연결한다. 최종 근거 검토·판단 구조(review_b09)는 그대로.

## 4. 지원 수준 표시 규칙
L0 개념만 · L1 관계만 · L2 출처 기반 진단 규칙 실행 · L3 진단 검토·감별·추가 정보 실행 · L4 독립 임상 자료 검증. 묶음의 `target_level` 은 L3 까지만(독립 검증 없음 — 시험 `test_support_levels_declared` 가 L4 를 거부).

## 5. 검증 사례(필수)
질환마다 `tests/cases_b09.py`(입력)·`tests/expected_b09.yaml`(지침에서 손 계산한 기대값, 엔진 출력 복사 금지)에 지지·미충족·정보 부족·가설 오류(기각)·추가 정보·재평가 중 해당하는 대표 사례와 경계 사례를 넣는다.

# 3. 다음 단계(3~7) 개발에 필요한 기술 정리 (조사 — 이번에 구현하지 않음)

## A. 진단 조건 논리 평가 — 재사용 기반 있음

**기존 구현(코드 확인):** `exp/base10b_general` — `knowledge/diseases/*.yaml` 10질환 · `registry_b09.py`(검증·컴파일) · `engine_b09.run()` → `engine_b03`(규칙 발화 FIRED/FIRED_CONFLICT/NOT_FIRED_UNKNOWN) · `review_b09.assess_pack()` · `lit_status()`.

| 필요한 처리 | 기존 지원 | 근거(코드) |
|---|---|---|
| 모든 조건 충족(AND) | 있음 | criteria `all_of` |
| 하나 이상(OR) | 있음 | 기준 여러 개(C1·C2 = 경로 OR) · finding `kind: ANY, of: [...]` |
| n개 이상 | 있음(1곳) | `COUNT_DISTINCT, of, min`(t2d `dm_two_abnormal_results` min 2) |
| 부정 | 있음 | 리터럴 `-` 접두(`lit.lstrip("-")`) |
| 수치 | 있음 | `LAB_THRESHOLD`(op·value·unit) · `OBS_THRESHOLD` · `LAB_REF`(기준 범위) |
| 시간 | 부분 | `SERIAL_CHANGE_ASSERTED.window_hours`(MI cTn 상승·하강은 '의사·검사실 판정 입력'으로만) · **bridge 가 시각을 고정 합성값으로 보냄** |
| 적용 조건·예외 | 부분 | `uncertain_if_any`(예외 → 불확실) · `applicability`·`applicability_exclusions`(일부 리터럴, 대부분 텍스트) |
| 미확인·상충 | 있음 | 사실 TRUE/FALSE/CONFLICT/UNKNOWN · 경로 상태 MET/NOT_MET_OBSERVED/CONFLICT/UNKNOWN · `missing`(경로별 미확인 리터럴) |
| 기각 규칙 | 있음 | `refuting`(자동 배제 아님 표기) |

**첫 시제품 후보(출처 확인됨, yaml 의 source id·location·quote 기준):**
1. 급성 폐색전증 `pe.yaml` — ESC 2019(B09-ESC19 §4.11): 기준 2(C1 CTPA 분절 이상 결손 ∧ 임상 확률 중간·높음 / C2 V/Q 고확률) · 기각 4. AND·OR·기각 규칙·범주형 관찰이 다 있음. 단, 임상 확률은 엔진이 계산하지 않고 입력으로 받음.
2. 제2형 당뇨병 `t2d.yaml` — ADA 2026(B09-ADA26 Table 2.1): 수치 기준 4 · `COUNT_DISTINCT min 2` · 예외 `uncertain_if_any`. n개 이상·수치·예외 시험에 적합.
3. 철결핍 `iron_deficiency.yaml` — WHO 페리틴 지침(B09-WHOFER): 수치(페리틴 <70) + 염증 시 기준 변경(ANY 염증 = 기록 또는 CRP >5).
- 심근경색(UDMI4)은 시간 조건(상승·하강)이 핵심인데 기존 구현이 판정 입력으로만 받으므로 첫 시제품에서 제외 권장.
- **10질환 밖은 출처 확인 기준이 없음 — 새 기준을 만들지 않는다.**

**추가 구현 필요:** (1) 코어 관측(시각 포함) → 기준 리터럴 직접 대응(bridge 의 합성 시각 제거) (2) 경로별 리터럴 상태를 근거 장부 항목 ID(eid·oid)와 연결 (3) 판단 시점 이전 관측만 사용.

## B. 최소 결손 집합 탐색 — 기존 기능 일부, 핵심 알고리즘 미구현

- 기존(코드 확인): `assess_pack()` 의 경로별 `missing`(그 경로에서 PRESENT/ABSENT 가 아닌 리터럴 목록)과 `NOT_MET_OBSERVED`(ABSENT 리터럴이 있는 경로). → **'경로별 미확인 조건 목록'까지는 있음.**
- 없음: 최소 조합 계산 · 결정 항목 계산 · ANY/COUNT 내부 전개 · 상충 리터럴 처리.
- 집합 피복(`graph_b19.g_cover`, BASE-11 복합질환)은 '관측 소견을 설명하는 질환 집합'을 고르는 것이고, 최소 결손 집합(기준을 충족·불충족으로 확정하는 데 필요한 미확인 조건)과 다른 문제다 — 재사용하지 않는다.
- 구현할 것(두 가지를 분리):
  1. **충족 최소 결손**: 각 충족 경로(OR 의 가지)에서 아직 PRESENT 가 아닌 리터럴의 최소 조합(ABSENT 가 있는 경로는 제외, ANY 는 가지 중 하나, COUNT min k 는 k−현재 충족 수).
  2. **결정 항목**: 미확인 리터럴 x 의 가상값(양성·음성) 각각으로 판정을 다시 계산해 판정이 확정(MET 또는 모든 경로 NOT_MET)되는지. 예: A∧(B∨C), A 충족·B·C 미확인 → B 양성 = 확정 충족, B 음성 = C 미확인으로 남음(확정 아님).
  - 2 는 아래 C 의 가상 응답 재평가 구조로 계산(같은 판정기를 사본 입력으로 재실행).

## C. 가상 응답 기반 재평가·질문 선택

- **이번 구현:** `vcore.core.with_hypothetical(case, obs)` — 원 case 를 바꾸지 않고 가상 관측(origin=HYPOTHETICAL)을 덧붙여 같은 `verify()` 를 다시 실행. 근거 장부 항목에 `hypothetical` 표시.
- 기존(코드 확인): BASE-19 `prepare(inp, prev)` + `retract`·`confirmed`(정정·철회·확인 답 반영 재계산) · 9단계 재확인(x8) · 10단계 재경고 억제(sig).
- 질문 선택 기존: `medmap_core()`(BASE-16 수식: 의사 가설 h 와 대안의 P(x|·) 대칭 로그비 가중합, 수치 = 모든 비교 대상에 빈도가 있을 때만) · 서열 모드(한쪽 지지·다른 쪽 명시 반대일 때만 2점) · S_C 기록 통계 보조. 81회차 감사: 질문 생성 SUPPORTED 5/185 · NEEDS_CHECK 7/177 — 빈도가 있는 소견이 드물어 수치 질문이 거의 안 나옴.
- 응답 확률: HPO 빈도 band(있을 때만) · S_C(기록 조건부 긍정률). **확률이 없으면 만들지 않고** 결정 항목(B-2)처럼 '판정을 바꾸는가'만 쓰는 비확률 방식이 기본.
- 정보이득 비교군: `exp/base16_eval/tools/b16_sim.py`(이름만 확인 — 착수 시 본문 확인).

## D. 추가로 구현해야 할 핵심 알고리즘(우선순위)
1. 기준 리터럴 ↔ 근거 장부 직접 대응(A 의 추가 구현 1·2) — 3번(조건 논리) 의 입력.
2. 충족 최소 결손 + 결정 항목(B) — 4번.
3. 결정 항목 기반 질문 순위(확률 없을 때) + 빈도 있을 때 기존 수식 비교(C) — 5번.
4. 근거 장부를 후보 질환마다 적용한 대안·추가 질환 검토(설명 부족 소견은 비임상 후보 표시 제외 후) — 6번.
5. 제품 `previous` 이력 → 판단 갱신(코어 재실행 + 변화 비교) — 7번.

## E. 실제 제품 연결에 필요한 작업
- 지금: `vcore.product_adapter.review_product_body(body)` 가 제품 요청 JSON 으로 근거 장부를 만듦(시험 16 통과). **제품 서버에는 연결 안 함**(제품 worktree 수정 금지 규칙 — 사용자 승인 필요).
- 연결 시: `api_cdss.py` 에 새 경로(예: POST `/v1/integration/verify/ledger`) 추가 · 연구 경로 환경변수(기존 `MEDMAP_TRACK_A_CDSS` 방식) · 판단 단계·이유 입력 필드 추가(계약 변경 — 친구 앱·의사 웹 동의 필요) · 의사 웹 판단 검토 화면에 근거 장부 A~E 표시.
- 제품 관찰 코드는 MM: 약 8종 + 검사 약어 13종만 개념 대응 — 대화 추출(한국어) 연결 없이는 근거 장부가 거의 비어 있음.

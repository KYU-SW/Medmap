# 제품 연결 계약 v0.3 (호출 함수 준비 완료 · 제품 서버·의사 웹 연결 안 함)

## 호출 함수(연구 worktree `vcore/product_adapter.py`)
| 함수 | 입력 | 출력 |
|---|---|---|
| `review_product_body(body)` | 제품 ReviewBody(+선택 `verification`) | 근거 장부 + `view` |
| `select_questions(body, top_k=3)` | 같음 | `view` · `questions`(최우선 확인 정보) · `all_ranked` · `excluded`(제외 사유) · `accuracy` |
| `apply_answers(body, answers, answered_at)` | 같음 + 실제 응답(제품 관측 형식) + 응답 확인 시각 | `original_review`(판단 시점, 보존) · `updated_review`(응답 시점) · `changes`(무엇이 바뀌었는지, 응답 oid 추적) |

## 요청 확장(현재 제품 계약에 없는 필드 — 선택)
```json
"verification": {
  "target_hypothesis_id": "w1",            // 현재 유효 가설이 여러 개면 필수(없으면 TARGET_HYPOTHESIS_REQUIRED + 가설 목록 반환)
  "stage": "SUSPECTED|WORKING|CONFIRMED|RULED_OUT",
  "reasons": [{"text": "...", "value": 7.0, "unit": "%", "b09_test": "HBA1C", "observed_at": "..."}]   // 의료진이 직접 적은 이유만
}
```
- 검사(`labs[]`)는 `available_at`(결과 확인 시각)이 없으면 사용하지 않음(채취 시각으로 대체 안 함 — v0.3 수정). 관찰(`observations[]`)은 기존 제품·BASE-10B 계약대로 `available_at` 없으면 `at`(기록 시각) — `available_at_basis` 로 표시.
- 모든 시각은 시간대 포함(BASE-10B 계약). 시간대 없는 출처는 사례 단위 `timezone` + 근거 표기(예: MIMIC 명목 시간대).

## 응답(`select_questions`) 주요 필드
- `view.criteria[]`: `state`(MET/NOT_MET/UNDETERMINED/NOT_APPLICABLE) · 충족·불충족·미확인·상충 조건 · `paths_to_met`/`paths_to_not_met`/`paths_to_met_min_count` · `accuracy`(EXACT/PARTIAL/APPROXIMATE/MISMATCH) · `semantic_exact` · `exhaustive_check`
- `view.flags`(겹침) · `criteria_run_status`/`criteria_run_error`(실패 명시) · `withheld_by_category`(TIME_AFTER_JUDGMENT·RESULT_TIME_UNKNOWN·CONFLICT·UNIT·CONCEPT_LINK·NOT_PATIENT·HYPOTHESIS_NOT_OBSERVATION·EXCLUDED_OBSERVATION·PENDING_OR_NOT_DONE·NOT_USED_BY_CRITERIA) · `base10b_input_dropped`
- `questions[]`: `condition`·`label`·`how_to_check`·`method`(PATIENT_QUESTION/RECORD_CHECK/RESULT_CHECK/TEST_ORDER) · `reason` · `by_answer`(응답별 기준 상태·기각 상태·남은 최소 확인·인용 대조·계산 방식) · `decides_all`/`decides_any` · `worst_remaining` · `probability_used:false` · `source_ref`(기준 출처) · `evidence_oids`

## 제품 서버 연결에 남은 작업(사용자 승인 필요 — 제품 worktree 수정 금지 규칙)
1. `cdss-integration/integration/medmap_integration/api_cdss.py` 에 경로 추가: `POST /v1/integration/verify/questions` → `select_questions`, `POST /v1/integration/verify/answers` → `apply_answers` (연구 경로 환경변수 — 기존 `MEDMAP_TRACK_A_CDSS` 방식).
2. Pydantic `ReviewBody` 에 `verification` 선택 필드 추가(기존 호출 호환).
3. 의사 웹 판단 검토 화면: `view`(사실 대조·근거·기준 상태·부족 조건) + `questions`(확인 요청·이유·응답별 예상) + 응답 입력 → `apply_answers` 결과로 갱신(원 검토 보존 표시).
4. 의사 웹·친구 앱 계약 동의(필드 추가), 실제 음성·대화 추출 → 관측 변환(현재 시연 어휘 24개) 연결.

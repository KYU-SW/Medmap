# JV84 판단 검증 코어 — 제품 연결 입출력 계약(초안, 2026-12-07 84회차)

제품 worktree(`cdss-integration`)는 변경하지 않았다. 아래는 연구 코어를 제품 서버가 호출할 때의 계약과 실행 예시(`tools/api_example.py` → `outputs/api_example.json`, 합성 사례)다.

## 1. 호출
```python
from jv import pipeline as P, acquire as AQ
out  = P.run2(case)                       # 판단 검증(사실 대조·근거 가치·단계 충분성·부족 이유·대안·동반)
plan = AQ.plan(case, out, "T3")           # 질문·검사 통합 계획(양방향 구별 포함)
upd  = P.update2(case, out, new_obs, review_at)   # 실제 응답·검사 결과 반영(이전 결과 보존) → 다시 AQ.plan(case2, upd["updated"], "T3")
```

## 2. 입력 `case`
| 필드 | 형식 | 필수 | 설명 |
|---|---|---|---|
| case_id | str | 예 | 제품 쪽 식별자(해시 권장) |
| timezone | str(IANA) | 아니오 | 시간대 없는 시각을 해석할 사례 시간대. 없으면 시간대 없는 값은 시간대 있는 값과 비교하지 않음(비교 불가) |
| judgment.disease_text 또는 disease_cid | str | 예(하나) | 의료진 판단 질환 |
| judgment.stage | SUSPECTED·WORKING·CONFIRMED·RULED_OUT·WITHDRAWN | 예 | 판단 단계 |
| judgment.at | ISO-8601 | 예(없으면 시점 검증 불가 상태) | 판단 시각 |
| judgment.reasons[] | {text, value?, unit?, b09_test?, cid?, polarity?} | 아니오 | 의료진이 제시한 이유(없으면 NO_CITED_REASON) |
| observations[] | 아래 | 예 | 환자 관측 |
관측: `obs_type(symptom_finding·lab·test·disease)` · `b09_code` 또는 `b09_test` 또는 `cid` · `polarity(PRESENT·ABSENT·UNCERTAIN)` · `value·unit·ref` · `test_status(RESULTED·PENDING·NOT_DONE)` ·
`observed_at`(채취·관측 시각) · `available_at`(결과 확인 가능 시각 — 없으면 판단 시점 근거로 쓰지 않음, 채취 시각으로 대체 안 함) · `subject(PATIENT·FAMILY·OTHER)` · `specimen_id` · `record_status(FINAL·PRELIMINARY·CORRECTED)`·`corrects`.

## 3. 출력 `out`(run2) 주요 필드
`states`(판단 상태, 여러 개 가능) · `state_trace`(판정 계산 추적) · `cited_fact_checks` · `evidence_value`(관측별 가치 분류·실제 기록 우도비) · `reasons`(D1–D12) ·
`missing_conditions`(필수·대체 경로) · `alternatives`·`comorbidity`(역할 A·B·C·D, 공유·특이 근거) · `argument`(논증 설명·불일치 표시) · `urgent` · `limits` · `explanation`.

## 4. 출력 `plan`(AQ.plan) — 질문·검사
- `problems[]`: {id, type(CITE·CURRENT·NEXT_STAGE·CONFLICT·DISC·COMORB·SAFETY·KNOWLEDGE), why}
- `situations{problem: A·B·C·D·E·F}`(지시 9절) · `safety_first`
- `questions[]`: {key, method(PATIENT_QUESTION·RECORD_REVIEW·RESULT_CHECK·CLINICIAN_ASSESSMENT·KNOWLEDGE), method_q(Q1–Q7), addresses[문제], by_answer_current{응답: closes_current·criteria_after·min_remaining_after·why}, pairs[{alt, labels, discrimination, stat}], cannot_resolve[문제]}
- `tests[]`: {names, keys, info_items, kind(NEW_TEST_REVIEW·EXISTING_RESULT_CHECK), test_status(CURRENT_REVIEW·CONDITIONAL·RESULT_CHECK·NOT_SUPPORTED_NOW·APPLICABILITY_UNKNOWN·UNJUDGEABLE), why, addresses, situations, applicability, by_answer_current, distinguish[], limits[], sources[], final_decision="의료진"}
- `not_applicable_tests[]`(적용 조건 불충족 — 제안하지 않음) · `unproposed_test_conditions[]`(기준 조건이지만 지침 검사 항목 정의 없음)

## 5. 보장·한계
- 확률·비용 가중치 없음. 우도비 = 실제 기록 원 개수(기록 조건부, 증상만). 검사 시행은 자동 확정하지 않음.
- 지식 묶음 10질환 밖 질환은 후보(D)로만 — 진단 기준·검사 경로를 만들지 않음.
- 제한 환자 자료를 제품 쪽으로 보내지 않음(연구 코어는 로컬 실행).

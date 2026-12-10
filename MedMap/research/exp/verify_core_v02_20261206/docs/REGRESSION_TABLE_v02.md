# 회귀 확인 — DiagBench 공개 DEV(505 사례 · 오류 0 · 8초, `outputs/regress_v02b`)

같은 입력·같은 의사 판단 개념(기존 엔진 연결 h). 시간 정보 없음 → 모든 관측을 판단 이전으로 봄. 진단 기준 호출 끔. 플래그는 겹침.

| 기존 상태(n) | SUPPORT_FOUND | PATIENT_EVIDENCE_INSUFFICIENT | KNOWLEDGE_MISSING | JUDGMENT_LINK_FAILED | CONFLICT_FOUND | NEEDS_FURTHER_CHECK |
|---|---|---|---|---|---|---|
| SUPPORTED(185) | 28 | 124 | 23 | 10 | 0 | 123 |
| NEEDS_CHECK(177) | 16 | 108 | 34 | 19 | 0 | 123 |
| INSUFFICIENT(126) | 0 | 0 | 112 | 14 | 1 | 74 |
| OPPOSE(17) | 2 | 13 | 2 | 0 | 14 | 14 |

| 기존 상태 | 기존 임상 지지 0 → 지지 확인 | 기존 언급만 → 지지 확인 | 기존 임상 지지 ≥1 → 지지 확인 | 최종 일치: 지지 확인 / 그 외 |
|---|---|---|---|---|
| SUPPORTED | 1/141 | 1/64 | 27/44 | 24/28 · 75/157 |
| NEEDS_CHECK | 0/156 | 0/41 | 16/21 | 11/16 · 70/161 |
| INSUFFICIENT | 0/126 | 0/28 | 0/0 | 0/0 · 45/126 |
| OPPOSE | 0/13 | 0/2 | 2/4 | 1/2 · 7/15 |

제외 사유(관측 수): SUPPORTED {'AMBIGUOUS_SENSE': 125, 'NEGATED_CONCEPT': 42} · NEEDS_CHECK {'NEGATED_CONCEPT': 40, 'AMBIGUOUS_SENSE': 91} · INSUFFICIENT {'AMBIGUOUS_SENSE': 82, 'NEGATED_CONCEPT': 13} · OPPOSE {'AMBIGUOUS_SENSE': 9, 'NEGATED_CONCEPT': 4}

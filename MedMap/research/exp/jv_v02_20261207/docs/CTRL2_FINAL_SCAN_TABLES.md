# JV v0.2 run2 통제 평가(ctrl2_final_SCAN, 대안 모드 SCAN) — 사례 49

| 모듈 | 통과 |
|---|---|
| ALT | 3/3 |
| ALT_NOISE | 2/2 |
| CITED | 14/14 |
| COMORB | 2/2 |
| CONSIST | 48/49 |
| DQ_ALT | 1/1 |
| DQ_NONE | 1/1 |
| QUESTION | 1/1 |
| Q_EMPTY | 7/7 |
| REASON | 17/17 |
| RECORD | 3/3 |
| STATE | 41/41 |
| TEST | 9/9 |
| T_EMPTY | 7/7 |
| T_LIMITS | 2/2 |
| UPDATE | 3/3 |
| URGENT | 2/2 |

전체 과정: 49/49

출력 양(사례 평균): A/B 대안 0.41 · 공통 소견만 후보 1.3 · 현재 검증 질문 1.02 · 구별 질문 1.08 · 현재 검사 1.76 · 구별 검사 1.04

## 실패

- 8 PE 의심·CTPA 정상 + 임상확률 낮음(기각 조합): {"CONSIST": {"ok": false, "arg_states": ["CONTRARY_EVIDENCE", "RELATED_UNCLEAR"], "states": ["CONTRARY_EVIDENCE", "SUPPORTED"]}}

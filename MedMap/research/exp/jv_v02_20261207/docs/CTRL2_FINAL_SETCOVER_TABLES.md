# JV v0.2 run2 통제 평가(ctrl2_final_SETCOVER, 대안 모드 SETCOVER) — 사례 49

| 모듈 | 통과 |
|---|---|
| ALT | 2/3 |
| ALT_NOISE | 2/2 |
| CITED | 14/14 |
| COMORB | 0/2 |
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

전체 과정: 46/49

출력 양(사례 평균): A/B 대안 0.31 · 공통 소견만 후보 2.0 · 현재 검증 질문 1.02 · 구별 질문 0.92 · 현재 검사 1.76 · 구별 검사 0.92

## 실패

- 8 PE 의심·CTPA 정상 + 임상확률 낮음(기각 조합): {"CONSIST": {"ok": false, "arg_states": ["CONTRARY_EVIDENCE", "RELATED_UNCLEAR"], "states": ["CONTRARY_EVIDENCE", "SUPPORTED"]}}
- 10 PE 의심·LVEF 30 + 심부전 징후 기록: {"ALT": {"ok": false, "got": ["MM:MYOCARDIAL_INFARCTION"]}}
- 11 T2D 확정(기준 충족) + 페리틴 20(철결핍 기준): {"COMORB": {"ok": false, "got": []}}
- D d4 PE 확정(CTPA+확률 높음) + LVEF 30 + 심부전 징후 — 심부전 동반 검토: {"COMORB": {"ok": false, "got": []}}

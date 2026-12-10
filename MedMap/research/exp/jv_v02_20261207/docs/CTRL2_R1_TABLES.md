# JV v0.2 run2 통제 평가(ctrl2_r1, 대안 모드 B19) — 사례 49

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
| Q_EMPTY | 6/7 |
| REASON | 17/17 |
| RECORD | 3/3 |
| STATE | 41/41 |
| TEST | 9/9 |
| T_EMPTY | 6/7 |
| T_LIMITS | 2/2 |
| UPDATE | 3/3 |
| URGENT | 2/2 |

전체 과정: 47/49

출력 양(사례 평균): A/B 대안 13.67 · 공통 소견만 후보 137.4 · 현재 검증 질문 1.02 · 구별 질문 14.86 · 현재 검사 1.76 · 구별 검사 1.18

## 실패

- 8 PE 의심·CTPA 정상 + 임상확률 낮음(기각 조합): {"CONSIST": {"ok": false, "arg_states": ["CONTRARY_EVIDENCE", "RELATED_UNCLEAR"], "states": ["CONTRARY_EVIDENCE", "SUPPORTED"]}}
- 21 PE 확정·CTPA 분절 결손 + 확률 높음: {"Q_EMPTY": {"ok": false, "got": [], "dq": ["cTn 99 백분위 상한 초과 1회 이상(검사실 기준)", "cTn 상승·하강(유의 변화 — 검사실·의사 판정)", "MM:ISCHAEMIC_SYMPTOMS"]}, "T_EMPTY": {"ok": false, "got": [], "dt": ["MM:MYOCARDIAL_INFARCTION:I1", "MM:MYOCARDIAL_INFARCTION:I2", "MM:MYOCARDIAL_INFARCTION:I3"]}}

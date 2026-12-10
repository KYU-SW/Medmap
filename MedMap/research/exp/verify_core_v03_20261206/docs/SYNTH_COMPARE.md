# 합성 비교 — 질문 선택 방법(논리 수준, 세계 수 기준, 무작위 논리식 147개 + 실제 기준 논리 구조)

| 방법 | 사례 | 세계 | 질문1 후 결정 세계 | 질문2 후 결정 세계 | 질문1 후 남은 최소 확인 합 | 질문2 후 합 |
|---|---|---|---|---|---|---|
| RANDOM | 147 | 1584 | 550 (34.7%) | 968 (61.1%) | 1082 | 632 |
| YAML_ORDER | 147 | 1584 | 602 (38.0%) | 1016 (64.1%) | 982 | 568 |
| MDS_ONLY | 147 | 1584 | 766 (48.4%) | 1252 (79.0%) | 866 | 332 |
| MOST_CONNECTED | 147 | 1584 | 790 (49.9%) | 1260 (79.5%) | 842 | 324 |
| NEW | 147 | 1584 | 806 (50.9%) | 1260 (79.5%) | 842 | 324 |

## 실제 기준 논리 구조(T2D·PE·철결핍)

| 기준/상태 | 방법 | 질문1 | 세계 | 질문1 후 결정 | 질문2 후 결정 |
|---|---|---|---|---|---|
| 제2형 당뇨병/전부 미확인 | RANDOM | ogtt2h_ge_200 | 64 | 0 | 16 |
| 제2형 당뇨병/전부 미확인 | YAML_ORDER | hba1c_ge_6_5 | 64 | 0 | 16 |
| 제2형 당뇨병/전부 미확인 | MDS_ONLY | hba1c_ge_6_5 | 64 | 0 | 16 |
| 제2형 당뇨병/전부 미확인 | MOST_CONNECTED | hba1c_ge_6_5 | 64 | 0 | 16 |
| 제2형 당뇨병/전부 미확인 | NEW | hba1c_ge_6_5 | 64 | 0 | 16 |
| 제2형 당뇨병/첫 조건만 충족 | RANDOM | random_pg_ge_200 | 32 | 0 | 8 |
| 제2형 당뇨병/첫 조건만 충족 | YAML_ORDER | fpg_ge_126 | 32 | 16 | 24 |
| 제2형 당뇨병/첫 조건만 충족 | MDS_ONLY | fpg_ge_126 | 32 | 16 | 24 |
| 제2형 당뇨병/첫 조건만 충족 | MOST_CONNECTED | fpg_ge_126 | 32 | 16 | 24 |
| 제2형 당뇨병/첫 조건만 충족 | NEW | fpg_ge_126 | 32 | 16 | 24 |
| 폐색전증/전부 미확인 | RANDOM | vq_high_probability | 8 | 4 | 6 |
| 폐색전증/전부 미확인 | YAML_ORDER | ctpa_segmental_or_proximal_defect | 8 | 0 | 2 |
| 폐색전증/전부 미확인 | MDS_ONLY | vq_high_probability | 8 | 4 | 6 |
| 폐색전증/전부 미확인 | MOST_CONNECTED | vq_high_probability | 8 | 4 | 6 |
| 폐색전증/전부 미확인 | NEW | vq_high_probability | 8 | 4 | 6 |
| 폐색전증/첫 조건만 충족 | RANDOM | pe_prob_intermediate_or_high | 4 | 2 | 4 |
| 폐색전증/첫 조건만 충족 | YAML_ORDER | pe_prob_intermediate_or_high | 4 | 2 | 4 |
| 폐색전증/첫 조건만 충족 | MDS_ONLY | pe_prob_intermediate_or_high | 4 | 2 | 4 |
| 폐색전증/첫 조건만 충족 | MOST_CONNECTED | pe_prob_intermediate_or_high | 4 | 2 | 4 |
| 폐색전증/첫 조건만 충족 | NEW | pe_prob_intermediate_or_high | 4 | 2 | 4 |
| 철결핍/전부 미확인 | RANDOM | ferritin_lt_70 | 16 | 8 | 12 |
| 철결핍/전부 미확인 | YAML_ORDER | ferritin_below_lab_ref | 16 | 0 | 12 |
| 철결핍/전부 미확인 | MDS_ONLY | ferritin_below_lab_ref | 16 | 0 | 12 |
| 철결핍/전부 미확인 | MOST_CONNECTED | ferritin_lt_70 | 16 | 8 | 12 |
| 철결핍/전부 미확인 | NEW | ferritin_lt_70 | 16 | 8 | 12 |
| 철결핍/첫 조건만 충족 | RANDOM | ferritin_lt_70 | 8 | 8 | 8 |
| 철결핍/첫 조건만 충족 | YAML_ORDER | ferritin_lt_70 | 8 | 8 | 8 |
| 철결핍/첫 조건만 충족 | MDS_ONLY | ferritin_lt_70 | 8 | 8 | 8 |
| 철결핍/첫 조건만 충족 | MOST_CONNECTED | ferritin_lt_70 | 8 | 8 | 8 |
| 철결핍/첫 조건만 충족 | NEW | ferritin_lt_70 | 8 | 8 | 8 |

세계 수(확률 가중 없음). 같은 후보(미확인 조건)·같은 예산(1·2 질문). 실제 임상 유용성 아님 — 논리적 해결 범위 비교.

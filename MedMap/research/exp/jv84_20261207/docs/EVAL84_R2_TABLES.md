# 84회차 평가(eval84_r2) — 자체 개발 시험

## 양방향 구별 D0–D3(관측 × 질환 쌍 정답)

| 방식 | 통과 |
|---|---|
| D0 | 2/7 |
| D1 | 7/7 |
| D2 | 1/7 |
| D3 | 7/7 |

- b01 MM:MYOCARDIAL_INFARCTION LAB:TROPONIN_I_HS|TROPONIN_T_HS: D0=X [] · D1=O ['FAVORS_ALT', 'POSITIVE_IN_BOTH', 'REFUTES_ALT'] · D2=X [] · D3=O ['FAVORS_ALT', 'POSITIVE_IN_BOTH', 'REFUTES_ALT']
- b01 MM:MYOCARDIAL_INFARCTION CODE:OBS:DDIMER_INTERPRETATION: D0=O [] · D1=O ['NONSPECIFIC_ONE_SIDE'] · D2=O [] · D3=O ['NONSPECIFIC_ONE_SIDE']
- b01 MM:MYOCARDIAL_INFARCTION CODE:OBS:CTPA_RESULT: D0=X [] · D1=O ['FAVORS_CURRENT'] · D2=X [] · D3=O ['FAVORS_CURRENT']
- b01 MM:MYOCARDIAL_INFARCTION CODE:MM:NEW_ISCHAEMIC_ECG_CHANGES: D0=X [] · D1=O ['FAVORS_ALT'] · D2=X [] · D3=O ['FAVORS_ALT']
- b02 MM:COPD_EXACERBATION CODE:MM:HX_COPD_DIAGNOSED: D0=O ['FAVORS_ALT'] · D1=O ['COEXISTENCE_REVIEW', 'FAVORS_ALT'] · D2=X [] · D3=O ['COEXISTENCE_REVIEW', 'FAVORS_ALT']
- b02 MM:COPD_EXACERBATION LAB:BNP: D0=X [] · D1=O ['FAVORS_CURRENT'] · D2=X [] · D3=O ['FAVORS_CURRENT']
- b02 MM:COPD_EXACERBATION CODE:OBS:LVEF: D0=X [] · D1=O ['FAVORS_CURRENT'] · D2=X [] · D3=O ['FAVORS_CURRENT']

## 전체 사례 × 질문·검사 정책 T0–T3

| 항목 | T0 | T1 | T2 | T3 |
|---|---|---|---|---|
| ALT | 2/2 | 2/2 | 2/2 | 2/2 |
| ALT_NOISE | 1/1 | 1/1 | 1/1 | 1/1 |
| CAND | 1/1 | 1/1 | 1/1 | 1/1 |
| COMORB | 1/1 | 1/1 | 1/1 | 1/1 |
| PROB_FORB | — | 2/2 | 2/2 | 2/2 |
| PROB_REQ | — | 5/5 | 5/5 | 5/5 |
| Q_FIRST | 0/1 | 1/1 | 1/1 | 1/1 |
| Q_METHOD | 0/3 | 3/3 | 3/3 | 3/3 |
| Q_NONE | 1/1 | 1/1 | 1/1 | 1/1 |
| Q_REQ | 2/5 | 5/5 | 4/5 | 5/5 |
| ROLE | 2/2 | 2/2 | 2/2 | 2/2 |
| STATE | 9/9 | 9/9 | 9/9 | 9/9 |
| T_FORB | 2/3 | 3/3 | 3/3 | 3/3 |
| T_NONE | 3/3 | 3/3 | 3/3 | 3/3 |
| T_STATUS | 3/4 | 0/4 | 4/4 | 4/4 |
| UPDATE | 3/3 | 3/3 | 2/3 | 3/3 |
| 모든 평가 가능 항목 동시 만족 | 13/18 | 14/18 | 16/18 | 18/18 |
| 사례당 확인 항목(질문+활성 새 검사) | 5.22 | 1.56 | 1.94 | 3.44 |
| 사례당 활성 새 검사(현재·조건부) | 3.06 | 0.0 | 0.89 | 1.89 |
| 사례당 실행 초 | 18.21 | 19.42 | 18.78 | 19.43 |

- 2 PE 의심·흉통+호흡곤란+임상확률 중간 — 의심 합리, 확정 부족(CTPA 검토): T1 실패 ['T_STATUS']
- 3 T2D 확정·A1C 일치 + FPG 140 인용(기록 130) — 질환 타당, 인용 틀림: T0 실패 ['Q_REQ', 'Q_METHOD']
- 5 심부전 의심·호흡곤란+악화 — COPD 악화(지침 감별) 구별 질문(COPD 병력): T2 실패 ['Q_REQ']
- 6 PE 의심·임상확률 높음 — 질문 응답과 무관하게 CTPA: T1 실패 ['T_STATUS']
- 7 T2D 의심·무작위 혈당 250 — 고혈당 증상 응답에 따라 확인 검사 불필요: T0 실패 ['T_STATUS']; T1 실패 ['T_STATUS']
- 9 T2D 의심·A1C 인용, 기록은 결과 대기 — 대기 결과 확인(새 A1C 검사 아님): T0 실패 ['Q_REQ', 'Q_METHOD']
- 13 PE 의심·흉통, 임상확률 미확인 — D-dimer 적용 조건 미확인, 임상확률 평가 먼저: T0 실패 ['Q_REQ', 'Q_METHOD', 'T_FORB']
- 14 PE 의심·혈역학 불안정 — 의료진 즉시 검토가 질문보다 우선: T0 실패 ['Q_FIRST']
- 16 PE 의심·흉통 → 실제 응답 임상확률 중간 → MI 감별·확정 경로 불확실성 남음: T2 실패 ['UPDATE']
- 17 COPD 의심·호흡곤란+흡연 노출 — 확률 없이 논리로: 폐활량 검사 필요: T1 실패 ['T_STATUS']

## 대안 후보 E0–E3

| 방식 | 필수 대안 | 동반 질환 포함 | 근거 없는 대안 없음 | 10개 밖 출처 있는 후보 | 사례당 제시 수 |
|---|---|---|---|---|---|
| E0 | 2/2 | 0/1 | 1/1 | 1/1 | 2.8 |
| E1 | 2/2 | 1/1 | 0/1 | 1/1 | 250.2 |
| E2 | 2/2 | 1/1 | 1/1 | 1/1 | 1.4 |
| E3 | 2/2 | 1/1 | 1/1 | 1/1 | 1.4 |

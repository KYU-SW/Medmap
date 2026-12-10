# EXP-DO-03A 합성 구조 검증 결과 (자동 생성)

- 실행: 20261124_200430 · 결과 파일 `outputs/results_synthetic_20261124_200430.json` · 소요 8.01 s · Python 3.12.3
- **데이터: 합성 시나리오만(구조 검증용, 전문가 미검증). 임상 성능 아님. 실데이터 실험 BLOCKED(승인 없음).**
- relations.yaml SHA a1a45f015530b8ac (FREEZE a1a45f015530b8ac) · 02B 저장소 해시 8033320fc2aaf48b
- 결정론: 반복 동일 True · 모듈 실행 순서 무관 True
- 실데이터 가드: 02A 차단 시도 기록 0건, 02B 가드 설치 True

## 1. M0~M3 비교표 (PE 표시 범주: REVIEW / HOLD / NOT_SHOWN / NOT_RUN)

| 시나리오 | 설계(COPD/PE) | 모듈 상태 copd / pe | M0a | M0b | M0c | M1 | M2 | M3 | 기대 일치 |
|---|---|---|---|---|---|---|---|---|---|
| S01 COPD 만(PE 구별 단서 모두 확인 음성, D- | True/NONE | SUPPORTED / WEAKENED | NOT_SHOWN(NO_SIGNAL) | NOT_SHOWN(NO_ADDITIONAL_SIGNAL) | NOT_SHOWN(NO_SIGNAL) | NOT_SHOWN | HOLD | HOLD | True |
| S02 PE 만(COPD 기록 없음, 흉막성 흉통·좌측 하 | False/CUE | NOT_APPLICABLE / SUPPORTED | NOT_RUN(NOT_RUN) | NOT_SHOWN(NOT_APPLICABLE) | NOT_RUN(NOT_RUN) | REVIEW | REVIEW | REVIEW | True |
| S03 COPD + PE 동시(공유 소견 + 객혈 + 우측 | True/CUE | SUPPORTED / SUPPORTED | REVIEW(SIGNAL) | REVIEW(COEXISTENCE_REVIEW) | REVIEW(SIGNAL) | REVIEW | REVIEW | REVIEW | True |
| S04 공통 증상만(호흡곤란·빈호흡·빈맥·저산소, 구별 단 | True/CONSIDER | SUPPORTED / UNKNOWN | REVIEW(SIGNAL) | HOLD(HOLD_MISSING_INFORMATION) | NOT_SHOWN(NO_SIGNAL) | NOT_SHOWN | HOLD | HOLD | True |
| S05 새 검사 정보 추가(T0+60: D-dimer 양성 | True/CONSIDER | SUPPORTED / UNKNOWN | REVIEW(SIGNAL) | HOLD(HOLD_MISSING_INFORMATION) | NOT_SHOWN(HOLD) | NOT_SHOWN | HOLD | HOLD | True |
| S06 중요 검사 미실시(D-dimer 미시행, 객혈 언급 | True/CONSIDER | SUPPORTED / UNKNOWN | REVIEW(SIGNAL) | HOLD(HOLD_MISSING_INFORMATION) | NOT_SHOWN(HOLD) | NOT_SHOWN | HOLD | HOLD | True |
| S07 기존 질병으로 설명되는/안 되는 근거 혼재(호흡곤란 | True/CUE | SUPPORTED / SUPPORTED | REVIEW(SIGNAL) | REVIEW(COEXISTENCE_REVIEW) | NOT_SHOWN(NO_SIGNAL) | REVIEW | REVIEW | REVIEW | True |
| S08 충돌 근거(객혈: 분류 기록 PRESENT, 의사  | True/CUE | SUPPORTED / CONFLICT | NOT_SHOWN(NO_SIGNAL) | HOLD(HOLD_MISSING_INFORMATION) | NOT_SHOWN(NO_SIGNAL) | REVIEW | REVIEW | REVIEW | True |
| S09 같은 원인 중복 근거(객혈 2문서 + 같은 원천 행 | True/CUE | SUPPORTED / SUPPORTED | REVIEW(SIGNAL) | REVIEW(COEXISTENCE_REVIEW) | REVIEW(SIGNAL) | REVIEW | REVIEW | REVIEW | True |
| S10 비적용 지침 포함(D-dimer 음성인데 검사 전  | True/CUE | SUPPORTED / SUPPORTED | REVIEW(SIGNAL) | REVIEW(COEXISTENCE_REVIEW) | REVIEW(SIGNAL) | REVIEW | REVIEW | REVIEW | True |
| S11 시간에 따라 기존·새 증상 변화(T0: 평소 호흡곤 | True/CUE | SUPPORTED / SUPPORTED | REVIEW(SIGNAL) | REVIEW(COEXISTENCE_REVIEW) | REVIEW(SIGNAL) | REVIEW | REVIEW | REVIEW | True |
| S12 새 질병 고려 필요하나 확정 근거 부족(과거 VTE | True/CONSIDER | SUPPORTED / UNKNOWN | NOT_SHOWN(NO_SIGNAL) | HOLD(HOLD_MISSING_INFORMATION) | NOT_SHOWN(HOLD) | NOT_SHOWN | HOLD | HOLD | True |

M2 와 M3 의 처분(RETAINED/HELD)은 정의상 같다(M3 는 처분을 바꾸지 않고 KG·근거 분류·경고 정책만 더한다).

## 2. 지표 A 후보 유지

| 방법 | A1 PE 검토 유지(CUE) | A2 PE 가시 유지(CUE+CONSIDER) | A3 M0a 가 놓친 후보 유지 | A4 동시 유지 | A5 PE 단서 없는데 검토 표시 | 미실행 |
|---|---|---|---|---|---|---|
| M0a | 5/6 (0.833) | 8/10 (0.8) | - | 5/6 (0.833) | 0 | S02 |
| M0b | 5/7 (0.714) | 10/11 (0.909) | S08, S12 | 6/6 (1.0) | 0 | - |
| M0c | 4/6 (0.667) | 4/10 (0.4) | - | 4/6 (0.667) | 0 | S02 |
| M1 | 7/7 (1.0) | 7/11 (0.636) | S08 | 6/6 (1.0) | 0 | - |
| M2 | 7/7 (1.0) | 11/11 (1.0) | S08, S12 | 6/6 (1.0) | 0 | - |
| M3 | 7/7 (1.0) | 11/11 (1.0) | S08, S12 | 6/6 (1.0) | 0 | - |

## 3. 지표 B 경고 (12 시나리오 합계)

| 방법/정책 | 전체 | INFORMATION | REVIEW | URGENT | DEFERRED | 중복 | 구별 정보 없는 경고 | 검토 가치 비율 |
|---|---|---|---|---|---|---|---|---|
| M1 | 112 | 98 | 14 | 0 | 0 | 59 | 5 | 0.125 |
| M2 | 112 | 98 | 14 | 0 | 0 | 59 | 5 | 0.125 |
| M3_RAW | 112 | 98 | 14 | 0 | 0 | 59 | 5 | 0.125 |
| M3_RULE | 110 | 98 | 12 | 0 | 0 | 57 | 5 | 0.109 |
| M3 | 23 | 12 | 7 | 0 | 4 | 0 | 0 | 0.304 |

- B5 경고 감소율(A1 동일할 때만): M3 GROUPED vs RAW_PER_FIRING = -0.795, vs RAW_PER_RULE = -0.791
- URGENT_REVIEW 0 은 '긴급 아님'이 아니라 출처 있는 긴급도 기준이 지식에 없어 부여하지 않은 것이다.
- 의사가 판정한 '불필요 경고' 수: NOT_EVALUABLE(전문가 판정 없음). 중복·구별 정보 없는 경고는 대리 지표.

### 시나리오별 경고 수 (M1 / M2 / M3_RULE / M3)

| 시나리오 | M1 | M2 | M3_RULE | M3 GROUPED | M3 수준 |
|---|---|---|---|---|---|
| S01 | 6 | 6 | 6 | 2 | {'INFORMATION': 2} |
| S02 | 7 | 7 | 7 | 1 | {'REVIEW_RECOMMENDED': 1} |
| S03 | 13 | 13 | 13 | 2 | {'INFORMATION': 1, 'REVIEW_RECOMMENDED': 1} |
| S04 | 14 | 14 | 14 | 2 | {'INFORMATION': 1, 'DEFERRED': 1} |
| S05 | 15 | 15 | 15 | 2 | {'INFORMATION': 1, 'DEFERRED': 1} |
| S06 | 8 | 8 | 8 | 2 | {'INFORMATION': 1, 'DEFERRED': 1} |
| S07 | 9 | 9 | 9 | 2 | {'INFORMATION': 1, 'REVIEW_RECOMMENDED': 1} |
| S08 | 7 | 7 | 7 | 2 | {'INFORMATION': 1, 'REVIEW_RECOMMENDED': 1} |
| S09 | 9 | 9 | 7 | 2 | {'INFORMATION': 1, 'REVIEW_RECOMMENDED': 1} |
| S10 | 6 | 6 | 6 | 2 | {'INFORMATION': 1, 'REVIEW_RECOMMENDED': 1} |
| S11 | 8 | 8 | 8 | 2 | {'INFORMATION': 1, 'REVIEW_RECOMMENDED': 1} |
| S12 | 10 | 10 | 10 | 2 | {'INFORMATION': 1, 'DEFERRED': 1} |

## 4. 지표 C 근거 통합 · D 환자 KG

- C1 출처 보존(귀속 간선): 196/196
- C2 설계 의존 묶음 탐지: 1/1 (소표본 — 비율 해석 금지)
- C3 시간 순서 보존·시점 이후 제외: 17/17 사례
- C4 지지·반박 연결 정확도: NOT_EVALUABLE(독립 참조 없음). 대리 — 01B coexistence_audit 잔여 분류와 일치: 60/64 범주쌍
- C5 설계 충돌 탐지: 1/1
- D1 KG 생성 17/17 · D2 02B 검증기 FORMAL_ERROR 0 · 03A 판단층 문제 0 · D3 환자 간 혼입 0
- C4 대리 불일치 사례: {'S08': ['MISSING_DISCRIMINATOR ↔ unknown_evidence(PE)'], 'S10': ['MISSING_DISCRIMINATOR ↔ unknown_evidence(PE)'], 'S10b': ['MISSING_DISCRIMINATOR ↔ unknown_evidence(PE)'], 'S10c': ['MISSING_DISCRIMINATOR ↔ unknown_evidence(PE)']}

## 5. 추가 실험

### A 독립 실행만 vs 단순 합집합

| 시나리오 | 독립 출력 | 합집합 항목 | 서로 다른 관측 | 여러 모듈에 중복된 관측 | 출처 보존 |
|---|---|---|---|---|---|
| S01 | {'copd': 'SUPPORTED', 'pe': 'WEAKENED'} | 6 | 4 | 1 | True |
| S02 | {'copd': 'NOT_APPLICABLE', 'pe': 'SUPPORTED'} | 7 | 5 | 2 | True |
| S03 | {'copd': 'SUPPORTED', 'pe': 'SUPPORTED'} | 13 | 6 | 3 | True |
| S04 | {'copd': 'SUPPORTED', 'pe': 'UNKNOWN'} | 14 | 5 | 4 | True |
| S05 | {'copd': 'SUPPORTED', 'pe': 'UNKNOWN'} | 15 | 6 | 4 | True |
| S06 | {'copd': 'SUPPORTED', 'pe': 'UNKNOWN'} | 8 | 3 | 2 | True |
| S07 | {'copd': 'SUPPORTED', 'pe': 'SUPPORTED'} | 9 | 4 | 2 | True |
| S08 | {'copd': 'SUPPORTED', 'pe': 'CONFLICT'} | 6 | 3 | 1 | True |
| S09 | {'copd': 'SUPPORTED', 'pe': 'SUPPORTED'} | 9 | 6 | 1 | True |
| S10 | {'copd': 'SUPPORTED', 'pe': 'SUPPORTED'} | 6 | 3 | 1 | True |
| S11 | {'copd': 'SUPPORTED', 'pe': 'SUPPORTED'} | 8 | 5 | 1 | True |
| S12 | {'copd': 'SUPPORTED', 'pe': 'UNKNOWN'} | 10 | 5 | 2 | True |

### B 합집합(M1) vs 비배타 경로(M2) — PE 표시

| 시나리오 | M1 | M2 | M2 미확인 경로 수(PE) |
|---|---|---|---|
| S01 | NOT_SHOWN | HOLD | 9 |
| S02 | REVIEW | REVIEW | 9 |
| S03 | REVIEW | REVIEW | 9 |
| S04 | NOT_SHOWN | HOLD | 10 |
| S05 | NOT_SHOWN | HOLD | 9 |
| S06 | NOT_SHOWN | HOLD | 12 |
| S07 | REVIEW | REVIEW | 11 |
| S08 | REVIEW | REVIEW | 12 |
| S09 | REVIEW | REVIEW | 11 |
| S10 | REVIEW | REVIEW | 12 |
| S11 | REVIEW | REVIEW | 11 |
| S12 | NOT_SHOWN | HOLD | 10 |

### C 비배타 경로(M2) vs + 환자 KG(M3, 같은 경고 정책 RAW)

| 시나리오 | 처분 동일 | 경고 동일 | 공유 근거 노드 | 충돌 기록 | 비적용 규칙 기록 | 판단층 간선 |
|---|---|---|---|---|---|---|
| S01 | True | True | 1 | - | 1 | 25 |
| S02 | True | True | 2 | - | 2 | 40 |
| S03 | True | True | 3 | - | 2 | 61 |
| S04 | True | True | 4 | - | 2 | 70 |
| S05 | True | True | 4 | - | 2 | 73 |
| S06 | True | True | 2 | - | 2 | 34 |
| S07 | True | True | 2 | - | 2 | 40 |
| S08 | True | True | 1 | ['RECORD_CONFLICT'] | 2 | 22 |
| S09 | True | True | 1 | - | 2 | 31 |
| S10 | True | True | 1 | - | 2 | 28 |
| S11 | True | True | 1 | - | 2 | 28 |
| S12 | True | True | 2 | - | 2 | 43 |

### D 중복 제거·경고 그룹화 전후 (M3, 12 시나리오 합계)

- M3_RAW: 전체 112, 중복 59, 구별 정보 없는 경고 5, REVIEW 14, DEFERRED 0
- M3_RULE: 전체 110, 중복 57, 구별 정보 없는 경고 5, REVIEW 12, DEFERRED 0
- M3: 전체 23, 중복 0, 구별 정보 없는 경고 0, REVIEW 7, DEFERRED 4
- 정책 간 A1(PE 검토 유지) 동일: True

### E 새 질병 모듈 추가(데이터 파일만)

- 엔진 코드 SHA 실행 전후 동일: True
- COPD·PE 출력(정규 JSON) 추가 전후 동일: 13/13 사례
- COPD·PE 모듈 지식 해시(핵심 저장소 vs 확장 저장소) 동일: {'copd': True, 'pe': True}

| 시나리오 | 추가 모듈 상태 (status, executable, 사유) |
|---|---|
| S01 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S02 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S03 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S04 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S05 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S06 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S07 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S08 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S09 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S10 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S11 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| S12 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',))} |
| LC1 | {'ckd': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'iron_deficiency_anemia': ('UNKNOWN', False, ('NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE',)), 'lung_cancer': ('SUPPORTED', True, ('INDEPENDENT_GROUP:G:MM:LUNG_ADENOCARCINOMA',))} |

| 모듈 | 버전 | 파일 SHA | 지식 해시 | 단언 수 |
|---|---|---|---|---|
| copd | 0.1.0 | 25840199881605f3 | 9d84b540cf3e3db8 | 29 |
| pe | 0.1.0 | cc74bb6cb23d5c00 | 3070daf75c6cd026 | 45 |
| ckd | 0.1.0 | 3146a8197323c722 | a1f28b8eea355c68 | 20 |
| iron_deficiency_anemia | 0.1.0 | c251e89988255c51 | 4bc26ea76f69c46c | 20 |
| lung_cancer | 0.1.0 | f659e0846e8299b0 | fdc249fddc53f985 | 23 |

E3 PE 모듈에서 R035(객혈) 제거 → COPD 출력 불변 여부와 PE 상태 변화

| 시나리오 | COPD 동일 | PE 전 | PE 후 |
|---|---|---|---|
| S01 | True | WEAKENED | WEAKENED |
| S02 | True | SUPPORTED | SUPPORTED |
| S03 | True | SUPPORTED | SUPPORTED |
| S04 | True | UNKNOWN | UNKNOWN |
| S05 | True | UNKNOWN | UNKNOWN |
| S06 | True | UNKNOWN | UNKNOWN |
| S07 | True | SUPPORTED | SUPPORTED |
| S08 | True | CONFLICT | UNKNOWN |
| S09 | True | SUPPORTED | SUPPORTED |
| S10 | True | SUPPORTED | UNKNOWN |
| S11 | True | SUPPORTED | SUPPORTED |
| S12 | True | UNKNOWN | UNKNOWN |

### F 비적용 규칙 제외 시 후보 삭제 여부 (+ 조건 무시 비교 — 정답 아님)

| 사례 | PE 상태 | 처분 | 적용 조건 미충족 관계 | 조건 무시 시 PE 상태 |
|---|---|---|---|---|
| S10 | SUPPORTED | RETAINED | R041, R050 | CONFLICT |
| S10b | UNKNOWN | HELD_UNKNOWN | R041, R050 | WEAKENED |
| S10c | WEAKENED | HELD_WEAKENED | R041 | WEAKENED |
| S12 | UNKNOWN | HELD_UNKNOWN | R041, R050 | UNKNOWN |

## 6. 성능 (CPU, 합성 입력, 반복 5회 중앙값)

| 시나리오 | KG 생성 ms | 모듈 실행 ms | M3 통합 ms | 최대 메모리 KiB |
|---|---|---|---|---|
| S01 | 2.69 | 0.32 | 45.55 | 1696.9 |
| S02 | 2.84 | 0.41 | 45.53 | 1687.3 |
| S03 | 2.71 | 0.41 | 44.58 | 1719.4 |
| S04 | 2.97 | 0.42 | 45.43 | 1753.7 |
| S05 | 2.96 | 0.45 | 45.17 | 1726.6 |
| S06 | 2.6 | 0.32 | 46.56 | 1734.3 |
| S07 | 2.66 | 0.34 | 44.87 | 1701.3 |
| S08 | 2.87 | 0.34 | 45.19 | 1707.1 |
| S09 | 2.89 | 0.35 | 45.08 | 1699.8 |
| S10 | 2.78 | 0.32 | 45.73 | 1710.0 |
| S11 | 2.94 | 0.4 | 44.87 | 1698.3 |
| S12 | 2.82 | 0.39 | 44.71 | 1723.6 |

모듈 수 증가(S03, PE 모듈 데이터 복제 = 합성 부하): k=2: 0.49 ms, k=4: 1.05 ms, k=8: 2.18 ms, k=16: 4.36 ms, k=32: 9.92 ms, k=64: 20.57 ms

근거 수 증가(합성 중복 근거): n=10: KG 2.8 ms / 모듈 0.8 ms, n=100: KG 3.5 ms / 모듈 1.6 ms, n=1000: KG 11.3 ms / 모듈 15.0 ms

## 7. M0 코드 SHA

- graph_engine.py: `6fe925eaa7c34259`
- do01_baselines.py: `54dbfaf593ce3fad`
- asof_adapter.py: `e8ff76a30cbf8c89`
- knowledge_pe_copd.py: `f7e46d7e61070ef1`
- coexistence_audit.py: `d1c887f05bf7cb84`
- baseline_m1.py: `6986b2ae21c74cbb`
- knowledge_loader.py: `f38896b53cbe2d65`
- relations.yaml: `a1a45f015530b8ac`
- patient_kg.py(02B): `2392c60461e646d0`
- product diagnosis.py(worktree): `0af411f21c3754a4`

제품 DiagnosisEngine 판정: M0 로 사용하지 않음(NOT_COMPARABLE_INPUT_OUTPUT). 연구 기준선 M0a/M0b/M0c 를 M0 후보로 명시

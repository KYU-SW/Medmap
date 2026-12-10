# EXP-DO-04A 결과 보고서 — 실제 의료 지식 확장과 기존 엔진 연결

입력: `outputs/run_20261125_1157` (사례 46, 사전 기대 48개 중 통과 47). 합성 전용·실데이터 없음. 엔진 md04 무수정(sha256 fbd8cfd406f09c76… = 04 v3 와 동일). I0 = 04-B1(모듈 독립), I1 = 04-B6(통합 논증+제약), I1s = 04-B3(통합 단순).
단일 에이전트 수행, 별도 심사 없음. 자체 검증이며 독립 검증 아님. 의료 전문가 검증 없음(ACTIVE_RESEARCH ≠ 임상 사용 가능).

## 1. 15개 질문 답

| # | 질문 | 판정 | 요약 |
|---|---|---|---|
| 1 | 기존 지식의 부족 | CONFIRMED | 01B 46관계 중 USE 23·CONTEXT_ONLY 18·DO_NOT_USE 5. 관계 유형은 공유 비특이·설명 범위·검토 단서·위험요인 위주({'CAN_EXPLAIN': 9, 'DISCRIMINATING_FOR_REVIEW': 8, 'COEXISTENCE_PLAUSIBLE': 3, 'SHARED_NONSPECIFIC': 4, 'RISK_FACTOR': 6, 'TEST_APPLICABILITY': 8, 'NOT_INFORMATIVE': 6, 'ONTOLOGY_CONSTRAINT': 2}). 다른 질병 결론을 조건·예외로 쓰는 규칙 0, 수치 해석 규칙 0, 행동은 '일반 사용' 한 종류(04 part_d) |
| 2 | 확보한 공식 자료 | CONFIRMED | 이번 원문 직접 확인: GOLD 2026 v1.1(p.41–44, 로컬 다운로드·sha256·재배포 금지), ICD-10-CM FY2026 J41–J44. 재사용(이전 원문 확인): ESC 2019 PE, KDIGO 2022, ADA·KDIGO 합의 2022, FDA metformin 라벨, ADA 2025 §9. 로컬 용어: UMLS 2026AA(LOINC 21개·RxNorm 6개 코드 존재 확인), SNOMED 20260901. knowledge/sources.yaml |
| 3 | 추가한 지식 | CONFIRMED | 규칙 33개(실행 가능 28: ACTIVE_RESEARCH 26, CONFLICT_REVIEW 2; 참고 1, 미검증 1, 사용 금지 3). 검사 개념 20종(lab_concepts.yaml), 행동 유형 14종(action_ontology.yaml), ICD-9 보완 2코드 |
| 4 | 실제 판단에 쓰인 수 | CONFIRMED(합성) | 실행 가능 28개 중 K1·I1 에서 1사례 이상 성립 또는 검토 보류에 쓰임 23개(아래 §3 표) |
| 5 | 검사 정보 활용 | 부분(SUPPORTED_EXPLORATORY) | L5 연결: eGFR(임계·지속), D-dimer(검사실 기준·FEU/DDU 일치 → 기존 R050), RR·HR·SaO2(Rome 중증도). L4 까지만: BNP·NT-proBNP·트로포닌(출처 있는 용도는 감별 평가 도구 — 진단 규칙은 PROHIBITED). 보존만: SpO2·SBP·DBP·체온·HbA1c·혈당·크레아티닌·ECG |
| 6 | COPD·PE 교차 관계 | SUPPORTED_EXPLORATORY | TYPE D 5개(GOLD26: ECOPD → PE·폐렴·심부전·심근경색/부정맥·기흉 평가 고려), TYPE C 1개(ESC19 §4.1: 기존 폐질환 + 호흡곤란 악화 → PE 평가 고려, 다른 모듈 결론 사용). 진단 지지 관계는 추가하지 않음(근거 없음) |
| 7 | 통합 후 판단 변경 | CONFIRMED(합성, 행동 권고 한정) | K1 I0→I1 변화 5사례: CP03, DC03, DC05, DC06, P03A-S08. 질병 판단 상태(SUPPORTED 등) 변화는 없음 |
| 8 | 원인 구분 | CONFIRMED | 2×2 로 분리(§2). 통합 효과는 모두 '다른 모듈 결론이 조건이 됨'(CP03 기존 호흡기 질환, DC03·DC05·DC06 CKD 상태) 또는 표시(S08). 논증(I1)과 단순 통합(I1s) 판단 차이 0 → 같은 효과를 단순 전체 규칙 엔진으로도 얻음 |
| 9 | DM·CKD 행동·권고 | CONFIRMED(합성) | 행동 분리로 '일반 metformin 권고 + 신규 시작 검토' 동시 표시 해소(DC05: 시작=REVIEW, 일반 권고 없음; DC06: 유지+이익·위험 검토, 시작 상충 없음; DC07: 중단). 원문 재검토 결과 eGFR 30–44 신규 시작은 KDIGO(Fig 27) vs FDA §2.3·ADA 2025 §9 의 실제 상충(같은 대상·같은 행동·반대 방향, 우선순위 진술 없음), eGFR<30 금기는 적용 조건이 다른 권고(충돌 아님) |
| 10 | ICD-9 매핑 | 부분 해결 | M4A-MAP2: 491.20·491.22 를 COPD 질병군 포함(ICD-10-CM J44 포함어와 용어 일치)으로 추가, EXACT 아님. 492.x 미해결(ICD-10-CM 이 J43 으로 분리). 실데이터 재실행 안 함 → 전달률 개선 주장 안 함 |
| 11 | C23 경고 안전성 | 그대로 실패 + 별도 지표 | 결론 단위(04 사전 정의): 실패 유지. 근거(규칙) 단위: ACCEPTED 근거 소실 0(tests). 소급 성공 처리 안 함 |
| 12 | 엔진 변경 필요량 | CONFIRMED | md04 엔진 0줄 변경. 독립 확장 계층 2개(검사 해석: 임계·검사실 기준·지속 기간·k-of-n 3값 연산 / 로더: 검토 상태 어댑터·행동 온톨로지 제약 생성). 질병별 예외문 없음 |
| 13 | 실데이터에서 활용 가능 지식 | NOT_EVALUABLE(실행 안 함) | 01A·R1 이 이미 추출하는 정보로 가능해 보이는 것: D-dimer(단위·기준 범위 원천 확인 필요), HR·RR, COPD 진단 기록(M4A-MAP2), H1 가설. §5 표 |
| 14 | 데이터 부족으로 못 쓰는 지식 | BLOCKED | 호흡곤란 '악화' 기록, 사전확률 문서화, 호흡곤란 VAS, ECOPD 의사 가설(H2), SaO2(동맥혈), CRP(01A 미추출), 반복 eGFR·UACR(코호트·시점 확인 필요) |
| 15 | 다음 알고리즘 개선 | — | (1) 모듈 경계를 넘는 결론 전달은 단순 전체 규칙 엔진으로 충분 → 04B 는 단순 엔진 기본 + 상충 시에만 논증 (2) 행동 literal 간 관계(일반↔구체)를 엔진 공통 연산으로 (3) 경고 안전 지표를 근거 단위로 사전 등록 (4) 시간 연산(지속·반복)을 해석 계층에서 엔진 조건으로 |

상태 분리: 임상 성능 NOT_EVALUABLE · 구조적 작동 CONFIRMED(합성) · 유지보수성 SUPPORTED_EXPLORATORY · 신규성 주장 없음(지식 추가는 신규성 아님).

## 2. 2×2 비교(공통 모듈 판단 + 행동 범주 REC/REVIEW)

| 비교 | 변화 사례 수 | 사례 |
|---|---|---|
| K0I0->K1I0(지식) | 24 | CP02, CP04, CP07, CP07b, CP08, DC06, DC07, LA05, LA09, P03A-LC1, P03A-S03, P03A-S04, P03A-S05, P03A-S05_T0, P03A-S06, P03A-S07, P03A-S08, P03A-S09, P03A-S10, P03A-S10b, P03A-S10c, P03A-S11, P03A-S11_T0, P03A-S12 |
| K0I1->K1I1(지식,통합엔진) | 27 | CP02, CP03, CP04, CP07, CP07b, CP08, DC03, DC05, DC06, DC07, LA05, LA09, P03A-LC1, P03A-S03, P03A-S04, P03A-S05, P03A-S05_T0, P03A-S06, P03A-S07, P03A-S08, P03A-S09, P03A-S10, P03A-S10b, P03A-S10c, P03A-S11, P03A-S11_T0, P03A-S12 |
| K1I0->K1I1(통합) | 5 | CP03, DC03, DC05, DC06, P03A-S08 |
| K1I1s->K1I1(논증 vs 단순) | 1 | P03A-S08 |

통합 효과(K1 I0→I1) 상세:

| case | K1I0->K1I1(통합) |
|---|---|
| CP03 | {"action_cat": {"do:CONSIDER:pe_evaluation": [null, "REC"]}} |
| DC03 | {"action_cat": {"do:INITIATE:metformin": [null, "REC"], "do:INITIATE:sglt2i": [null, "REC"]}} |
| DC05 | {"action_cat": {"do:INITIATE:metformin": [null, "REVIEW"], "do:INITIATE:sglt2i": [null, "REC"]}} |
| DC06 | {"action_cat": {"do:CONTINUE:metformin": [null, "REC"]}} |
| P03A-S08 | {"alerts": [[1, 0], [0, 1]]} |

- 지식 효과(K0→K1)의 대부분은 ECOPD 가설(H1 실험 부여)이 있는 03A 시나리오에서 감별 평가 고려 5종이 생긴 것 — 의사 가설이 아니므로 실제 진료 판단 분석이 아님(EXPERIMENTAL 표시).
- K0·K1 의 DM·CKD 모듈 구성이 달라(0.1.0 단일 vs ckd04a+t2d04a) 그 질병 판단은 '공통 모듈' 비교에서 빠진다 — 행동 범주로만 비교.

## 3. 추가 지식 목록과 사용

| module | rule | review_status | relation_type | purpose | source | used_cases_K1I1 |
|---|---|---|---|---|---|---|
| ckd04a | K01 | ACTIVE_RESEARCH | nan | DIAGNOSIS_SUPPORT | CON22 | 3 |
| ckd04a | K02 | ACTIVE_RESEARCH | nan | DIAGNOSIS_SUPPORT | CON22 | 0 |
| ckd04a | K03 | ACTIVE_RESEARCH | nan | GENERAL_EXPLANATION | POLICY | 8 |
| ckd04a | K04 | ACTIVE_RESEARCH | nan | DIAGNOSIS_SUPPORT | POLICY | 8 |
| ckd04a | K05 | ACTIVE_RESEARCH | nan | DIAGNOSIS_SUPPORT | CON22 | 11 |
| copd | CX01 | ACTIVE_RESEARCH | TYPE_D | ADDITIONAL_TEST_CONSIDERATION | GOLD26 | 21 |
| copd | CX02 | ACTIVE_RESEARCH | TYPE_D | ADDITIONAL_TEST_CONSIDERATION | GOLD26 | 21 |
| copd | CX03 | ACTIVE_RESEARCH | TYPE_D | ADDITIONAL_TEST_CONSIDERATION | GOLD26 | 21 |
| copd | CX04 | ACTIVE_RESEARCH | TYPE_D | ADDITIONAL_TEST_CONSIDERATION | GOLD26 | 21 |
| copd | CX05 | ACTIVE_RESEARCH | TYPE_D | ADDITIONAL_TEST_CONSIDERATION | GOLD26 | 21 |
| copd | CX06 | ACTIVE_RESEARCH | TYPE_F | TEST_RESULT_INTERPRETATION | GOLD26 | 1 |
| copd | CX07 | ACTIVE_RESEARCH | TYPE_F | GENERAL_EXPLANATION | UMLS26 | 29 |
| copd | CX08 | REFERENCE_ONLY | TYPE_B | RISK_FACTOR | ESC19 | 0 |
| pe | PX01 | ACTIVE_RESEARCH | TYPE_C | ADDITIONAL_TEST_CONSIDERATION | ESC19 | 1 |
| pe | PX02 | PROHIBITED | TYPE_F | TEST_RESULT_INTERPRETATION | POLICY | 0 |
| pe | PX03 | PROHIBITED | TYPE_F | TEST_RESULT_INTERPRETATION | POLICY | 0 |
| pe | PX04 | PROHIBITED | TYPE_F | TEST_RESULT_INTERPRETATION | POLICY | 0 |
| pe | PX05 | UNVALIDATED | TYPE_F | MONITORING | ESC19 | 0 |
| t2d04a | M01 | ACTIVE_RESEARCH | TYPE_C | TREATMENT_CONSIDERATION | KD22 | 2 |
| t2d04a | M02 | ACTIVE_RESEARCH | TYPE_C | TREATMENT_CONSIDERATION | KD22 | 1 |
| t2d04a | M03 | CONFLICT_REVIEW | TYPE_E | TREATMENT_CAUTION | FDA-MET | 1 |
| t2d04a | M04 | CONFLICT_REVIEW | TYPE_E | TREATMENT_CAUTION | ADA25-S9 | 1 |
| t2d04a | M05 | ACTIVE_RESEARCH | TYPE_C | TREATMENT_CAUTION | FDA-MET | 1 |
| t2d04a | M06 | ACTIVE_RESEARCH | TYPE_C | TREATMENT_CONTRAINDICATION | FDA-MET | 1 |
| t2d04a | M07 | ACTIVE_RESEARCH | nan | TREATMENT_CONTRAINDICATION | FDA-MET | 1 |
| t2d04a | M08 | ACTIVE_RESEARCH | nan | TREATMENT_CONTRAINDICATION | FDA-MET | 1 |
| t2d04a | M09 | ACTIVE_RESEARCH | nan | TREATMENT_CAUTION | FDA-MET | 0 |
| t2d04a | S01 | ACTIVE_RESEARCH | TYPE_C | TREATMENT_CONSIDERATION | KD22 | 2 |
| t2d04a | S02 | ACTIVE_RESEARCH | TYPE_C | TREATMENT_CONSIDERATION | KD22 | 0 |
| t2d04a | S03 | ACTIVE_RESEARCH | nan | TREATMENT_CONSIDERATION | KD22 | 0 |
| t2d04a | S04 | ACTIVE_RESEARCH | nan | TREATMENT_CAUTION | KD22 | 0 |
| t2d04a | T00 | ACTIVE_RESEARCH | nan | DIAGNOSIS_SUPPORT | POLICY | 14 |
| t2d04a | T01 | ACTIVE_RESEARCH | nan | GENERAL_EXPLANATION | KD22 | 14 |

- 재실행 행동 범주 ↔ cells_2x2.csv 일치: 46/46.

## 4. 검사 정보 L0~L5(사례에 등장한 개념)

| concept | L0_raw | L1_contract | L2_standard | L3_record | L4_engine_input | L5_rule_used |
|---|---|---|---|---|---|---|
| BNP | True | True | True | True | True | False |
| DDIMER | True | True | True | True | True | True |
| EGFR | True | True | True | True | True | True |
| HR | True | True | True | True | True | True |
| NTPROBNP | True | True | True | True | True | False |
| RR | True | True | True | True | True | True |
| SAO2 | True | True | True | True | True | True |
| SPO2 | True | True | True | True | False | False |
| TROPONIN_I_HS | True | True | True | True | True | False |

- L4 = 해석 literal 생성, L5 = 실행 가능 규칙이 그 literal 사용. BNP·NT-proBNP·트로포닌의 L5 거짓은 의도(진단 사용 금지, 출처 있는 용도는 다른 질환 감별 평가).
- 사례에 안 나온 개념(SBP·DBP·체온·HbA1c·혈당·크레아티닌·CRP·VAS·ECG)은 표에 없음 — CRP·VAS 는 Rome k-of-n 항목(규칙 연결됨), 나머지는 보존만.

## 5. 실데이터에 필요한 정보(규칙별, EXP-DO-04-R1 준비)

| 규칙 | 필요한 환자 정보 | 기존 자료(01A·R1)에서 | 시점 | 단위 | 의사 초기 판단 기록 | 문제 유형 |
|---|---|---|---|---|---|---|
| copd CX01–05 | ECOPD 상태 | H1 실험 부여만, H2 없음 | 가설 시각 | — | 필요(H2) | B(정보 없음) |
| copd CX06 | VAS·RR·HR·SaO2·CRP | RR·HR 있음, VAS·SaO2·CRP 미추출 | 확인 가능 | 확인 필요 | 아니오 | A(SaO2·CRP 추출 가능성)·B(VAS) |
| copd CX07 → pe PX01 | COPD 진단 기록 + 호흡곤란 '악화' | 진단 코드 있음(M4A-MAP2), 악화 표현 없음 | 코드 시각 | — | 아니오 | B(노트 추출 필요) |
| pe R050 + D-dimer 해석 | D-dimer 값·단위·basis·검사실 기준, 사전확률 문서화 | 값·단위 일부, 기준 범위·basis 확인 필요, 사전확률 문서 없음 | 확인 가능 | 확인 필요 | 필요 | A(값·기준)·B(사전확률) |
| ckd04a K01–K02 | 반복 eGFR·UACR(≥90일) | Ext-PE 코호트에 없음(확인 필요) | 필요 | 필요 | 아니오 | 확인 필요 |
| t2d04a M01–S04 | T2D·CKD 진단, eGFR, 현재 복용약, 조영 예정, 이식 여부 | COPD·PE 코호트와 다른 자료 필요 | 필요 | 필요 | 아니오 | B(이번 코호트 밖) |

## 6. 사전 기대 결과

| category | pass |
|---|---|
| COPD_PE | 16/16 |
| DM_CKD | 15/16 |
| LAB | 16/16 |

실패(수정하지 않고 보존):

| case | check | error |
|---|---|---|
| DC05 | K0(0.1.0) 은 일반 do:metformin RECOMMENDED 와 신규 시작 검토가 함께 나옴 — 04 문제 재현 | nan |

- DC05 의 K0 검사는 기대값 설정 오류: K0 에는 검사 해석 계층이 없어 원 eGFR 로는 0.1.0 규칙이 발화할 수 없다. 04 v3(DK1)에서는 eGFR literal 을 직접 입력해 '일반 do:metformin 권고 + 신규 시작 REVIEW' 동시 표시를 확인했다 — 이번 같은 원 입력 조건에서는 재현 불가.

## 7. 남은 한계

- 모든 사례 구현자 작성·합성. 전문가 검증·독립 반례 없음.
- 통합 효과는 '모듈 경계를 어디에 두느냐'에 달려 있다(T2D 모듈이 CKD 진단 기록을 직접 읽게 설계하면 DC05·DC06 차이는 없어진다). 단순 전체 규칙 엔진도 같은 결과.
- ESC 2019 원문은 이번에 재열람하지 못함(OUP 403 기록) — PX01 근거는 01B 발췌 재사용. 트로포닌 위험도 규칙은 UNVALIDATED.
- PERSISTENCE 의 90일은 '3개월'의 연구자 조작적 정의. SpO2→SaO2 대체 허용 여부 미확인(대체 안 함).
- ADA 2026 판 변경 여부 미확인. FDA 상표 원 라벨 문구 동일 여부 미확인.

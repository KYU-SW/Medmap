# 공식 지침 원문 대조표(BASE-03, 자동 생성)

원문: 로컬 PDF(ZIP 제외) — 인용은 PyMuPDF 추출 텍스트와 정규식 대조(verify_quotes.py). 발행 상태는 2026-11-29 KDIGO 공식 페이지 재확인(sources_b03.yaml).

| 출처 | 문서 | 버전 | 발행 상태 | 실행 규칙 근거 사용 |
|---|---|---|---|---|
| KDIGO-AKI-2012 | KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl 2012;2(1):1-138 | 2012-03 (Kidney Int Suppl vol 2 issue 1); KDIGO 업로드 2019/01 | FINAL | 예 |
| KDIGO-CKD-2024 | KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of Chronic Kidney Disease. Kidney Int 2024;105(4S):S117-S314 | 2024-04 (Kidney Int vol 105 issue 4S); KDIGO 업로드 2026/04 | FINAL | 예 |
| NKF-CKDEPI-2021 | National Kidney Foundation. CKD-EPI Creatinine Equation (2021) 웹 페이지 | 접근 2026-11-29(BASE-02) | FINAL | 예 |
| KDIGO-AKI-AKD-2027-DRAFT | KDIGO 2027 AKI/AKD Guideline Public Review Draft — Summary of Recommendations and Practice Points | 표지 DRAFT MARCH 2026 | PUBLIC_REVIEW_DRAFT | 아니오 |
| KDIGO-CKD-2027-FU-DRAFT | KDIGO 2027 CKD Guideline Focused Update (Medications Management) Public Review Draft — Summary | 표지 DRAFT OCTOBER 2026 | PUBLIC_REVIEW_DRAFT | 아니오 |
| B03-OPDEF | BASE-03 연구자 조작적 정의(지침이 수치·방법을 정하지 않은 부분의 구현 선택) — 의학 근거 아님 | base03-opdef-1 | RESEARCHER_OPERATIONAL_DEFINITION | 아니오 |

| 지식 id | 모듈 | 종류 | 관계 | 출처·위치 | 원문 인용 | 인용 대조 | 실행 상태 | 규칙 | 필요 정보·제한 |
|---|---|---|---|---|---|---|---|---|---|
| AKI-K01 | aki_b03 | DEFINITION | DIAGNOSTIC_CRITERION | KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11) | Increase in SCr by ≥0.3 mg/dl (≥26.5 lmol/l) within 48 hours; or | FOUND_ON_STATED_PAGE | EXECUTABLE | A01;A02;A03 | 입력: serum_creatinine_series,urine_output_intervals,body_weight  |
| AKI-K02 | aki_b03 | DIAGNOSTIC_CRITERION | DIAGNOSTIC_CRITERION | KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11) | Increase in SCr to ≥1.5 times baseline, which is known or presumed to have occurred within the prior 7 days | FOUND_ON_STATED_PAGE | EXECUTABLE | A02 | '추정(presumed)' 은 임상 판단 — 엔진은 측정 기저치 7일 안만 충족, 그보다 오래된 기저치는 UNCERTAIN |
| AKI-K03 | aki_b03 | DIAGNOSTIC_CRITERION | DIAGNOSTIC_CRITERION | KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11) | Urine volume <0.5 ml/kg/h for 6 hours | FOUND_ON_STATED_PAGE | EXECUTABLE | A03 | 소변량·체중 입력이 있을 때만. 소변량 미확인 = 정상 아님(UNKNOWN) |
| AKI-K04 | aki_b03 | SEVERITY_STAGE | STAGING_ONLY | KDIGO-AKI-2012 Table 2 p.8(pdf 11) | AKI is staged for severity according to the following criteria (Table 2) | FOUND_ON_STATED_PAGE | EXECUTABLE | A10;A11;A12;A13;A14;A15;A16;A17 |  |
| AKI-K05 | aki_b03 | SEVERITY_STAGE | STAGING_ONLY | KDIGO-AKI-2012 Ch 2.1 p.20(pdf 23) | patients should be staged according to the criteria that give them the highest stage | FOUND_ON_STATED_PAGE | EXECUTABLE | A10;A11;A12;A13;A14;A15;A16;A17 | 엔진은 '최소 n단계' literal(STAGE_GE_n) — 최종 단계 = 성립한 최대 n, 미확인 기준이 남으면 '더 높을 수 있음' 표시 |
| AKI-K06 | aki_b03 | SEVERITY_STAGE | STAGING_ONLY | KDIGO-AKI-2012 Ch 2.1 p.21(pdf 24) | provided that they ﬁrst satisfy the deﬁnition of AKI in Recommendation 2.1.1 | FOUND_ON_STATED_PAGE | EXECUTABLE | A14 |  |
| AKI-K07 | aki_b03 | SEVERITY_STAGE | STAGING_ONLY | KDIGO-AKI-2012 Table 2 pdf 11 | In patients <18 years, decrease in eGFR to <35 ml/min per 1.73 m2 | FOUND_ON_STATED_PAGE | REGISTERED_ONLY | - | 소아 eGFR 식 미구현(성인 CKD-EPI 2021 만) — 적용 대상 밖 표시 |
| AKI-K08 | aki_b03 | TEST_INTERPRETATION | BASELINE_SELECTION | KDIGO-AKI-2012 Ch 2.4 p.30(pdf 33) | the lowest SCr obtained during a hospitalization is usually equal to or greater than the baseline | FOUND_ON_STATED_PAGE | EXECUTABLE | A02 | 판단 시점 가용 측정값 중 7일 창 최저값으로 구현(B03-OPDEF baseline_rule) |
| AKI-K09 | aki_b03 | TEST_INTERPRETATION | BASELINE_SELECTION | KDIGO-AKI-2012 Ch 2.4 p.29(pdf 32) | Baseline SCr can be estimated using the Modiﬁcation of Diet in Renal Disease (MDRD) Study equation assuming that baseline eGFR is 75 ml/min per 1.73 | FOUND_ON_STATED_PAGE | REGISTERED_ONLY | - | 사용자 지시: 과거 검사값이 없으면 임의 정상값을 만들어 쓰지 않음. 지침도 미확인 CKD 를 AKI 로 오분류할 위험을 서술(p.29) |
| AKI-K10 | aki_b03 | TEST_INTERPRETATION | RETROSPECTIVE_INFERENCE | KDIGO-AKI-2012 Ch 2.4 p.28(pdf 31) | In Case F, baseline SCr can be inferred to be below the day 1 value because of the subsequent clinical course | FOUND_ON_STATED_PAGE | REGISTERED_ONLY | - | 이번 구현은 지표 측정 이전 값만 기저치로 사용(소급 추론 미구현) — BASE-04 후보 |
| AKI-K11 | aki_b03 | CAUSE | CAUSE_OF | KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11) | The cause of AKI should be determined whenever possible | FOUND_ON_STATED_PAGE | EXECUTABLE | A20 | 원인 평가 권고만 — 원인 확정 규칙 없음 |
| AKI-K12 | aki_b03 | FOLLOWUP_TEST | CAUSE_EVALUATION | KDIGO-AKI-2012 Table 5 p.22(pdf 25) | Urinary tract obstruction | FOUND_ON_STATED_PAGE | EXECUTABLE | A21;A22;A23 | 신전성(관류 저하)·신성(사구체·간질·미세혈관)·신후성(폐쇄) 분류는 Table 5 항목 대응(연구자 정리). 입력으로 원인을 확정하지 않음 |
| AKI-K13 | aki_b03 | RISK_FACTOR | RISK_FACTOR_NOT_DIAGNOSTIC | KDIGO-AKI-2012 Table 6 p.23(pdf 26) | Causes of AKI: exposures and susceptibilities for | FOUND_ON_STATED_PAGE | EXECUTABLE | A30;A31;A32 | risk: 결론만 — 진단 지지(sup)로 쓰지 않음. 표의 나머지 항목은 입력 개념 없어 등록만 |
| AKI-K14 | aki_b03 | TEMPORAL_REASSESSMENT | REASSESSMENT | KDIGO-AKI-2012 Rec 2.3.2·2.3.4 p.8(pdf 11) | Evaluate patients 3 months after AKI for resolution, new onset, or worsening of pre-existing CKD | FOUND_ON_STATED_PAGE | EXECUTABLE | A24;A25 |  |
| AKI-K15 | aki_b03 | DIFFERENTIAL | COEXISTENCE_ALLOWED | KDIGO-AKI-2012 Ch 2.4 p.30(pdf 33) | CKD and AKI may coexist | FOUND_ON_STATED_PAGE | EXECUTABLE | - | 상호 배타 제약 없음(시험 G). 감별 목록은 보고 층 출력 |
| AKI-K16 | aki_b03 | SAFETY | CONTRAST | KDIGO-AKI-2012 Rec 4.1·4.1.1 p.10(pdf 13) | evaluate for CI-AKI as well as for other possible causes of AKI | FOUND_ON_STATED_PAGE | EXECUTABLE | A40 |  |
| AKI-K17 | aki_b03 | UNKNOWN_INFORMATION | ABSENCE_NOT_REFUTING | B03-OPDEF 사용자 지시 + 3값 논리(md04 FactState) | - | 인용 없음 | EXECUTABLE | - | 해석 확장이 UNKNOWN 사유를 남김 |
| AKI-K18 | aki_b03 | FOLLOWUP_QUESTION | CAUSE_EVALUATION | KDIGO-AKI-2012 Table 5·6 | - | 인용 없음 | REGISTERED_ONLY | - | 질문 문항·응답 개념 없음 — 제품 질문 IG 와 연결은 BASE-06 |
| AKI-K19 | aki_b03 | SYMPTOM_SIGN | NOT_DIAGNOSTIC | KDIGO-AKI-2012 Rec 2.1.1 | - | 인용 없음 | REGISTERED_ONLY | - | 정의 기준이 SCr·소변량만 — 증상으로 지지하지 않음 |
| SAF-K01 | renal_safety_b03 | SAFETY | CONTRAST | KDIGO-AKI-2012 Rec 4.2.1 p.10(pdf 13) | screen for pre-existing impairment of kidney function in all patients | FOUND_ON_STATED_PAGE | EXECUTABLE | SF01;SF02 |  |
| SAF-K02 | renal_safety_b03 | SAFETY | CONTRAST | KDIGO-CKD-2024 PP 4.4.1.2 pdf 50(S165) | The intravenous administration of radiocontrast media can be managed in accordance with | FOUND_ON_STATED_PAGE | EXECUTABLE | SF03;SF04 |  |
| SAF-K03 | renal_safety_b03 | SAFETY | CONTRAST | KDIGO-CKD-2024 PP 4.4.2.1 pdf 50(S165) | preferentially offer them American College of Radiology group II and III | FOUND_ON_STATED_PAGE | EXECUTABLE | SF05 |  |
| SAF-K04 | renal_safety_b03 | SAFETY | DOSING | KDIGO-CKD-2024 PP 4.2.1–4.2.5 pdf 49–50 | Consider GFR when dosing medications cleared by the kidneys | FOUND_ON_STATED_PAGE | REGISTERED_ONLY | - | 약물별 신배설 여부·용량 기준 표(공식 라벨) 미확보 — 약물 일반 규칙 없음. 메트포르민은 04A t2d04a 규칙(FDA 라벨 eGFR 기준) 그대로 |
| SAF-K05 | renal_safety_b03 | SAFETY | EGFR_VS_CRCL | KDIGO-CKD-2024 PP 4.2.2 pdf 49 | validated eGFR equations using SCr are appropriate for drug | FOUND_ON_STATED_PAGE | EXECUTABLE | - | 해석 확장이 CrCl literal 을 eGFR 에서 만들지 않음(시험 safety_crcl_not_substituted) |
| SAF-K06 | renal_safety_b03 | SAFETY | DOSING | FDA-MET §2.3·§2.4·§4(04A) | - | 인용 없음 | EXECUTABLE | t2d04a:M01–M09(기존) | 04A 기존 규칙 재사용 — BASE-03 수정 없음 |
| CKD-K01 | ckd04a(확장) | DEFINITION | DIAGNOSTIC_CRITERION | KDIGO-CKD-2024 Nomenclature pdf 11 | CKD is deﬁned as abnormalities of kidney structure or function, present for a minimum of 3 months, with implications for health | FOUND_ON_STATED_PAGE | EXECUTABLE | ckd04a:K01;ckd04a:K02 | 기존 K01(eGFR<60 지속)·K02(ACR≥30 지속)가 같은 기준 — 출처는 CON22(04A). KDIGO 2024 Table 1 과 대조 일치 |
| CKD-K02 | ckd04a(확장) | DIAGNOSTIC_CRITERION | DIAGNOSTIC_CRITERION | KDIGO-CKD-2024 Table 1 pdf 22 | Criteria for chronic kidney disease (either of the following present for a minimum of 3 months) | FOUND_ON_STATED_PAGE | PARTIAL | ckd04a:K01;ckd04a:K02 | GFR·ACR 만 실행. 요 침사·혈뇨·세뇨관 이상·조직·영상·이식 병력은 입력 개념 없음(등록만) |
| CKD-K03 | ckd04a(확장) | TEMPORAL_REASSESSMENT | CHRONICITY | KDIGO-CKD-2024 PP 1.1.3.1 pdf 34(S149) | Proof of chronicity (duration of a minimum of 3 months) can be established by | FOUND_ON_STATED_PAGE | PARTIAL | ckd04a:K01;C31 | 반복 측정(i·vi)만 실행, 영상·조직·병력(iii–v)은 입력 없음 |
| CKD-K04 | ckd04a(확장) | EXCLUSION_CONDITION | SINGLE_MEASUREMENT_NOT_CHRONIC | KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149) | Do not assume chronicity based upon a single abnormal level for eGFR and ACR | FOUND_ON_STATED_PAGE | EXECUTABLE | C30;C31 |  |
| CKD-K05 | ckd04a(확장) | SEVERITY_STAGE | STAGING_ONLY | KDIGO-CKD-2024 pdf 11 | classiﬁed based on Cause, Glomerular ﬁltration rate (GFR) category (G1–G5), and Albuminuria category (A1–A3) | FOUND_ON_STATED_PAGE | EXECUTABLE | C10;C11;C12;C13;C14;C15 | G1·G2 만으로 CKD 진단하지 않음(전제 state:MM:CKD_PRESENT) |
| CKD-K06 | ckd04a(확장) | SEVERITY_STAGE | STAGING_ONLY | KDIGO-CKD-2024 pdf 11 | - | 인용 없음 | EXECUTABLE | C20;C21;C22 |  |
| CKD-K07 | ckd04a(확장) | TEST_INTERPRETATION | INTERPRETATION_LIMIT | KDIGO-CKD-2024 pdf 61(S176) | estimation from SCr concentration include non–steady-state | FOUND_ON_STATED_PAGE | EXECUTABLE | C10;C11;C12;C13;C14;C15 | 적용 조건 -scr_not_steady_state: 크레아티닌 비정상 상태가 PRESENT → 규칙 비적용, 미확인 → 보류(PENDING). 안정 상태가 확인될 때만 G 병기 |
| CKD-K08 | ckd04a(확장) | TEST_INTERPRETATION | EGFR_EQUATION | KDIGO-CKD-2024 Rec 1.2.4.1·PP 1.2.4.2 pdf 39 | Use of race in the computation of eGFR should be avoided | FOUND_ON_STATED_PAGE | EXECUTABLE | - | 계산 = exp_do07 lib_07(NKF 계수), 보고값 출처 표시. 범주는 계산값 우선, 둘이 범주가 다르면 표시 |
| CKD-K09 | ckd04a(확장) | FOLLOWUP_TEST | TESTING | KDIGO-CKD-2024 PP 1.1.1.1·1.1.1.2 pdf 34 | using both urine albumin measurement and assessment of glomerular ﬁltration rate (GFR) | FOUND_ON_STATED_PAGE | EXECUTABLE | C32 |  |
| CKD-K10 | ckd04a(확장) | CAUSE | CAUSE_OF | KDIGO-CKD-2024 pdf 11 'Cause' | - | 인용 없음 | REGISTERED_ONLY | - | 원인 분류 입력 없음(진단 기록 경로는 04A dx_ckd 만) |
| CKD-K11 | ckd04a(확장) | DIFFERENTIAL | COEXISTENCE_ALLOWED | KDIGO-CKD-2024 PP 1.1.3.2 | - | 인용 없음 | EXECUTABLE | C30 |  |

인용 대조 29건, 상태 OK, 불일치 0건.

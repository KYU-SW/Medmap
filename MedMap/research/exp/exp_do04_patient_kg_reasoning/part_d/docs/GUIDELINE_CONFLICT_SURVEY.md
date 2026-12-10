# EXP-DO-04 PART D1 — 실제 지침 충돌 질병 조합 조사 (2026-11-25)

- 작성: 담당 D. 공식 진료지침·공식 의약품 허가 문서의 공개 본문만 읽음. 로그인·결제·환자 데이터 접근 없음.
- **목적 구분(중요)**: 이 조사는 EXP-DO-04 의 **논증·제약조건 추론 알고리즘을 검증할 '실제 충돌이 있는' 지식**을 찾는 것이다. COPD+PE 진단 연구(01B·02A·03A)와 목적이 다르다. 다른 질병 조합에서 충돌 해결이 잘 된다고 해서 **COPD+PE 진단 성능이 좋아진다는 뜻이 아니다.**
- 출발점: 03A-R1 `research_c/GUIDELINE_CONFLICTS.md` 결론 — COPD+PE 에서는 공식 지침 원문으로 확인된 치료 권고의 정면 충돌을 찾지 못함(C1 산소·C2 양압 환기는 '공존 시 실행 매개변수 근거 부재'). 이 결론을 인정하고 다시 조사하지 않는다.

## 0. 확인 수준 표기

| 표기 | 뜻 |
|---|---|
| ORIGINAL | 공식 본문(PDF·허가 문서 XML·공식 웹 본문)을 이번에 직접 읽고 문장 확인. 쪽·절 번호 기록 |
| ORIGINAL-EXTRACT | 공식 본문 웹페이지를 요약 도구(WebFetch)로 읽어 인용 확보. 페이지 일부(앞 100k 자)만 읽힘 |
| ABSTRACT | 초록·공식 요약만 |
| SECONDARY | 2차 자료(지침 집필진의 해설 논문, 검색 요약, 다른 문서 재인용) |
| 미확인 | 원문 접근 실패(403·로그인·유료) 또는 확인 안 함 |

권고 분류 어휘(과제 지정): **(가) 실제로 양립 불가능한 권고 / (나) 적용 조건이 다른 권고 / (다) 환자 상태에 따라 달라지는 권고 / (라) 단순 주의사항 / (마) 전문의 개별 판단 필요**.

## 1. 결론 요약

1. **선정 조합: 제2형 당뇨병(T2D) + 만성콩팥병(CKD)** — 약물 선택 영역. 근거 수준: 핵심 문장 전부 ORIGINAL(KDIGO 2022 지침 PDF, ADA·KDIGO 2022 합의문 PDF, FDA 허가 metformin·eplerenone 라벨 XML). ADA 2025 Standards 는 ORIGINAL-EXTRACT.
2. **실제로 양립 불가능한 권고 1건 확인(가)**: *eGFR 30–44 환자에서 metformin 새로 시작*.
   - KDIGO 2022 Figure 27(p. S26, Practice Point 4.1.3 부속 그림): eGFR 30–44 → "Initiate at half the dose and titrate upwards to half of maximum recommended dose".
   - FDA metformin 라벨 §2.3: "Initiation of Metformin Hydrochloride Tablets in patients with an eGFR between 30 – 45 mL/minute/1.73 m2 is not recommended."
   - ADA Standards of Care 2025 §9 본문(번호 권고 아님): "metformin should not be started in those whose eGFR is <45 mL/min/1.73 m2" [ORIGINAL-EXTRACT].
   - 같은 대상·같은 행동에 반대 방향. 단, **강도가 다르다**: KDIGO 쪽은 등급 없는 '제안 접근'(그림), 라벨 쪽은 '권장하지 않음'(금기 아님). 어느 쪽이 우선한다는 **출처 있는 진술은 찾지 못함** → `priority_over` 비움, 판정 UNRESOLVED_REVIEW(의료진 검토). ADA·KDIGO 합의문 Table 4 는 "information presented reflects the package inserts rather than guidance from this consensus report" 라고 적어 **두 계열이 다른 근거임을 스스로 구분**한다(p. 984).
3. 질문 받은 사례 '**T2D → metformin 1차 권고**' vs '**eGFR<30 → metformin 금기**'는 **(가)가 아니다.**
   - KDIGO Rec 4.1.1 은 권고 문장 자체에 "eGFR ≥30" 이 들어 있다 → **(나) 적용 조건이 다른 권고**. eGFR<30 이면 규칙이 INACTIVE 일 뿐 충돌이 생기지 않는다.
   - eGFR 조건 없는 일반 권고(ADA 2022 9.4a "generally includes metformin")와 라벨 금기 사이에서만 겉보기 충돌이 생긴다. 라벨이 "contraindicated" 로 명시하므로 **강제 제약(FORBIDDEN_IF)** + 일반 권고의 **exceptions(undercut, 출처 = 라벨 §4)** 로 표현한다. 이것은 '우선순위로 이기는 것'이 아니라 '적용 자체를 막는 안전 조건'이다. `priority_over` 로 표현하지 않는다(라벨이 지침보다 우선한다는 진술이 원문에 없음).
4. 추가로 확인된 긴장: **eplerenone 라벨의 고혈압 적응증 금기 "Type 2 diabetes with microalbuminuria"**(ORIGINAL) vs KDIGO Practice Point 1.4.5 "A steroidal MRA should be used for ... refractory hypertension"(계열 수준). 약제 특이 금기 vs 계열 권고 → **(나)+(마)**. 계열→약제 매핑 출처를 모듈에 넣지 않았으므로 자동 충돌로 만들지 않음.
5. 다른 조합(심부전+CKD, 심방세동+출혈, 관상동맥질환+출혈 고위험, 고혈압+기립성 저혈압)은 **공식 원문 접근 실패(ESC·OUP 403)** 로 SECONDARY 수준까지만 확인. 확인 범위 안에서는 모두 (나)(다)(마)이고 (가)는 확인되지 않음 — **'충돌 없음' 증명이 아니라 '확인 못 함'**.

## 2. 조합별 조사표

### 2-1. T2D + CKD (선정) — 출처 목록

| id | 출처 | 발행 | URL | 확인 |
|---|---|---|---|---|
| KD22 | KDIGO 2022 Clinical Practice Guideline for Diabetes Management in Chronic Kidney Disease. Kidney Int 2022;102(5S):S1–S127 | 2022-11 | https://kdigo.org/wp-content/uploads/2022/10/KDIGO-2022-Clinical-Practice-Guideline-for-Diabetes-Management-in-CKD.pdf | ORIGINAL(PDF 128쪽, 권고 요약절 S20–S26 + 본문 S80 직접 확인, Figure 27 은 그림 렌더링으로 확인) |
| CON22 | de Boer IH, Khunti K, Sadusky T, Tuttle KR, Neumiller JJ, Rhee CM, Rosas SE, Rossing P, Bakris G. Diabetes management in chronic kidney disease: a consensus report by the ADA and KDIGO. Kidney Int 2022;102:974–989. doi:10.1016/j.kint.2022.08.012 | 2022 | https://kdigo.org/wp-content/uploads/2023/04/Diabetes-Management-in-Chronic-Kidney-Disease-Consensus-Report-by-the-ADA-and-KDIGO.pdf | ORIGINAL(PDF 16쪽) |
| FDA-MET | Metformin hydrochloride tablets 처방 정보(FDA SPL, set id 4670d280-53c3-4c51-b3c5-26d71e47bddc, 재포장사 라벨, effectiveTime 2024-08-08) | 2024 | https://nctr-crs.fda.gov/fdalabel/services/spl/set-ids/4670d280-53c3-4c51-b3c5-26d71e47bddc/spl-doc | ORIGINAL(§1, §2.3, §2.4, §4, §5.1) — 제네릭·재포장 라벨. 오리지널 상표 라벨과 문구 동일 여부는 확인 필요 |
| FDA-DSC16 | FDA Drug Safety Communication: FDA revises warnings regarding use of the diabetes medicine metformin in certain patients with reduced kidney function (2016-04-08) | 2016 | fda.gov 원 URL 2곳 모두 404(2026-11-25) | SECONDARY(검색 요약·재인용). 같은 내용이 FDA-MET 라벨 §2.3·§2.4 에 반영되어 있어 라벨을 1차 출처로 쓴다 |
| ADA25-S9 | ElSayed NA 등(ADA Professional Practice Committee). 9. Pharmacologic Approaches to Glycemic Treatment: Standards of Care in Diabetes—2025. Diabetes Care 2025;48(Suppl 1). doi:10.2337/dc25-s009 | 2024-12 | https://pmc.ncbi.nlm.nih.gov/articles/PMC11635045/ | ORIGINAL-EXTRACT(앞 100k/280k 자). 저자 목록은 확인 필요 |
| ADA25-S11 | 11. Chronic Kidney Disease and Risk Management: Standards of Care in Diabetes—2025. Diabetes Care 2025;48(Suppl 1). doi:10.2337/dc25-s011 | 2024-12 | https://pmc.ncbi.nlm.nih.gov/articles/PMC11635029/ | ORIGINAL-EXTRACT(앞 100k/155k 자) |
| FDA-EPL | Eplerenone tablets 처방 정보(DailyMed set id 3a3047f2-0155-4a07-955f-839a312cf879, effectiveTime 2026-08-28) | 2026 | https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=3a3047f2-0155-4a07-955f-839a312cf879 | ORIGINAL(§4, §2.3) |
| ADA26 | Standards of Care in Diabetes—2026 | 2025-12 | Europe PMC 에서 §9·§11 2026판 레코드 미검색 | 미확인 — 2026판에서 아래 문구가 바뀌었는지 확인 필요 |

### 2-2. T2D + CKD — 권고 단위 표

| no | 주제 | 출처·위치 | 원문(짧은 인용, 의역은 [의역]) | 분류 | 근거 |
|---|---|---|---|---|---|
| DK1 | metformin 사용 | KD22 Rec 4.1.1, p. S26 | "We recommend treating patients with T2D, CKD, and an eGFR ≥30 ml/min per 1.73 m2 with metformin (1B)." | (나) | eGFR 조건이 권고 안에 있음 |
| DK2 | metformin 1차 | CON22 Table 1(ADA 2022 9.4a 재수록), p. 981 | "First-line therapy depends on comorbidities ... and generally includes metformin and comprehensive lifestyle modification (A)." | (나)/(다) | eGFR 조건 없음. ADA 2025 §9 번호 권고에는 이 문장이 없음(ORIGINAL-EXTRACT: 번호 권고 중 metformin 언급은 9.30 비용 항목뿐) → 모듈에서 DEPRECATED |
| DK3 | eGFR<30 금기 | FDA-MET §4 | "Severe renal impairment (eGFR below 30 mL/min/1.73 m2)" (contraindicated) | 강제 안전 조건 | 라벨 금기 → FORBIDDEN_IF |
| DK4 | eGFR<30 중단·미시작 | KD22 Figure 27, p. S26 / 본문 p. S80 | "Stop metformin; do not initiate metformin"(eGFR<30) / "Treatment should be discontinued when the eGFR declines to <30 ... or when the patient is initiated on dialysis, whichever is earlier." | DK3 과 같은 방향 | 지침·라벨 일치 |
| DK5 | **eGFR 30–44 시작** | KD22 Figure 27, p. S26 | "Initiate at half the dose and titrate upwards to half of maximum recommended dose"(eGFR 30–44 칸) | **(가)** | DK6·DK7 과 반대 방향 |
| DK6 | **eGFR 30–45 시작** | FDA-MET §2.3 | "Initiation ... in patients with an eGFR between 30 – 45 mL/minute/1.73 m2 is not recommended." | **(가)** | 금기 아님('not recommended') |
| DK7 | eGFR<45 시작 | ADA25-S9 본문 "Glucose-Lowering Therapy for People With CKD" | "metformin should not be started in those whose eGFR is <45 mL/min/1.73 m2" | **(가)** | 번호 권고 아님(본문) |
| DK8 | eGFR<45 계속 사용 | FDA-MET §2.3 | "whose eGFR later falls below 45 ..., assess the benefit risk of continuing therapy" | (마) | 이익·위험 평가 = 의사 판단 |
| DK9 | 감량 | KD22 PP 4.1.3 p. S26 / 본문 p. S80; CON22 합의 문장 p. 982 | "Adjust the dose of metformin when the eGFR is <45 ..., and for some patients when the eGFR is 45–59" / "The maximum dose should be halved when the eGFR declines to 30–45" / 합의: "reduced to 1000 mg daily ... eGFR 30–44" | (다) | 용량 수준은 이번 모듈 범위 밖(행동 단위만) |
| DK10 | 조영제 | FDA-MET §2.4 | "Discontinue ... at the time of, or prior to, an iodinated contrast imaging procedure in patients with an eGFR between 30 and 60 ...; in patients with a history of liver disease, alcoholism, or heart failure; or ... intra-arterial iodinated contrast. Re-evaluate eGFR 48 hours after ...; restart ... if renal function is stable." | (다) | 조건부 일시 중단 |
| DK11 | eGFR 감시 | KD22 PP 4.1.2 p. S26 | "Increase the frequency of monitoring when the eGFR is <60" | (라) | 감시 주의사항 |
| DK12 | SGLT2i 시작 | KD22 Rec 1.3.1 p. S21; ADA25-S11 11.5a | "We recommend treating patients with T2D, CKD, and an eGFR ≥20 ... with an SGLT2i (1A)." | (나) | |
| DK13 | SGLT2i 계속 | KD22 PP 1.3.6 p. S21 | "reasonable to continue an SGLT2i even if the eGFR falls below 20 ..., unless it is not tolerated or kidney replacement therapy is initiated." | (다) | 시작 조건과 계속 조건이 다름 — 충돌 아님 |
| DK14 | SGLT2i 이식 | KD22 PP 1.3.7 p. S21 | "the recommendation to use SGLT2i does not apply to kidney transplant recipients" | 예외(undercut) | 원문이 명시한 예외 |
| DK15 | SGLT2i 일시 중단 | KD22 PP 1.3.3 p. S21 | "reasonable to withhold SGLT2i during times of prolonged fasting, surgery, or critical medical illness" | (다) | |
| DK16 | SGLT2i 약제별 시작 하한 | CON22 Table 4 p. 984 | dapagliflozin "Initiation not recommended with eGFR <25"; empagliflozin "<20"; canagliflozin stage 4 "Initiation not recommended"(**표는 2022년 라벨 반영이라 명시**) | (나)(약제 특이) | 계열 권고(≥20) vs 약제 라벨(≥25 등). 현재 라벨 문구 미확인 → 모듈 미포함 |
| DK17 | ACEi/ARB | KD22 Rec 1.2.1 p. S20 | "initiated in patients with diabetes, hypertension, and albuminuria, and ... titrated to the highest approved dose that is tolerated (1B)" | (나) | |
| DK18 | ACEi/ARB 계속 | KD22 PP 1.2.3 p. S20; ADA25-S11 11.4d | "Continue ACEi or ARB therapy unless serum creatinine rises by more than 30% within 4 weeks" | 예외 명시 | |
| DK19 | ACEi/ARB 감량·중단 | KD22 PP 1.2.6 p. S21 | "Reduce the dose or discontinue ... in the setting of either symptomatic hypotension or uncontrolled hyperkalemia despite the medical treatment outlined in Practice Point 1.2.5" | (다)/(마) | |
| DK20 | 임신 | KD22 PP 1.2.4 p. S20 | "discontinue these agents in women who are considering pregnancy or who become pregnant" | 예외 명시 | |
| DK21 | RAS 이중 차단 | KD22 PP 1.2.7 p. S21 | "Use only one agent at a time to block the RAS. The combination of an ACEi with an ARB ... is potentially harmful." | 강제 안전 조건 | MUTEX |
| DK22 | 비스테로이드 MRA | KD22 Rec 1.4.1 p. S22; ADA25-S11 11.5c | "We suggest a nonsteroidal MRA ... for patients with T2D, an eGFR ≥25 ..., normal serum potassium concentration, and albuminuria (≥30 mg/g ...) despite maximum tolerated dose of RAS inhibitor (2A)." | (나) | 칼륨 '정상' 수치는 권고 문장에 없음 → 모듈에 수치 넣지 않음 |
| DK23 | 스테로이드 MRA | KD22 PP 1.4.5 p. S22 | "A steroidal MRA should be used for treatment of heart failure, hyperaldosteronism, or refractory hypertension, but may cause hyperkalemia or a reversible decline in glomerular filtration" | (나)+(라) | |
| DK24 | eplerenone 금기 | FDA-EPL §4 | 모든 환자: "serum potassium >5.5 mEq/L at initiation, creatinine clearance ≤30 mL/min"; 고혈압 치료 시: "Type 2 diabetes with microalbuminuria", "Creatinine clearance <50 mL/min" 등 | 강제 안전 조건 | DK23(계열 권고) 과 약제 특이 금기 → (마) |
| DK25 | GLP-1 RA | KD22 Rec 4.2.1 p. S26 | "who have not achieved individualized glycemic targets despite use of metformin and SGLT2i treatment, or who are unable to use those medications, we recommend a long-acting GLP-1 RA (1B)" | (나) | DK1·DK12 의 결과에 의존(순차) |
| DK26 | CKD 정의(진단) | CON22 p. 975 | "CKD is defined as persistent eGFR <60 ml/min/1.73 m2, albuminuria (ACR ≥30 mg/g), or other markers of kidney damage ... persistence for at least 3 months is therefore required" | 진단 규칙 | hyp: 결론 |

### 2-3. 기타 조합(SECONDARY 이하 — 모듈화하지 않음)

| 조합 | 확인한 권고 | 출처·확인 | 분류(확인 범위 내) | 비고 |
|---|---|---|---|---|
| 심방세동 + 출혈 고위험 | ESC 2024 AF: CHA2DS2-VA ≥2 에서 DOAC 경구 항응고 권고, 1점은 고려; 출혈 위험 점수로 항응고 시작·중단을 결정하지 말고 교정 가능한 출혈 위험인자를 다루라 | Rienstra M 등. Spotlight on the 2024 ESC/EACTS management of AF guidelines. Europace 2024;26:euae298. doi:10.1093/europace/euae298 (p. 4) [SECONDARY — 지침 집필진 해설]. 원 지침 Van Gelder IC 등 Eur Heart J 2024;45:3314. doi:10.1093/eurheartj/ehae176 — **미확인(403)**. 권고 등급 미확인 | (다)(마): 출혈 위험은 항응고 '보류'가 아니라 '위험인자 교정' 조건 | apixaban 라벨 §4 "Active pathological bleeding" 금기 [ORIGINAL, DailyMed set e9481622…, 2026-08-17] → '활동성 출혈 + AF' 는 metformin 사례와 같은 **FORBIDDEN_IF 형** 구조. 지침 원문 미확인이라 모듈화 보류 |
| 관상동맥질환(ACS) + 출혈 고위험 | ESC 2023 ACS: 고출혈위험(ARC-HBR 정의)에서 1개월 DAPT 후 단일 항혈소판 고려(IIb, B로 보고됨) | 검색 요약·2차 리뷰 [SECONDARY]. 원 지침 Byrne RA 등 Eur Heart J 2023;44:3720. doi:10.1093/eurheartj/ehad191 — **미확인** | (다): 기본 DAPT 기간 권고와 HBR 단축 권고는 적용 조건이 다름 | 등급·문구 원문 확인 필요 |
| 심부전 + CKD | HFrEF 4제(ACEi/ARNI, BB, MRA, SGLT2i) Class I(ESC 2021). MRA 시작 시 칼륨·eGFR 조건은 원문 미확인 | 검색 요약 [SECONDARY]. 원 지침 McDonagh TA 등 Eur Heart J 2021;42:3599. doi:10.1093/eurheartj/ehab368 — **미확인** | (나)(다) 예상 — 단 확인 못 함 | eplerenone 라벨 금기(CrCl ≤30, K >5.5) [ORIGINAL] 는 확인 → 지침 원문 확보 시 T2D+CKD 모듈과 같은 패턴으로 모듈화 가능 |
| 고혈압 + 기립성 저혈압 | ESC 2024 고혈압: 목표 수축기 120–129 이나 치료 전 증상성 기립성 저혈압·85세 이상 등은 개인화된 완화 목표(예 <140/90) 고려로 보고됨 | 검색 요약 [SECONDARY]. 원 지침 McEvoy JW 등 Eur Heart J 2024;45:3912 — **미확인(403)** | (다): 같은 목표 권고 안에 예외 조건 내장 | 원문 문구 확인 필요 |
| COPD + PE | 03A-R1 GUIDELINE_CONFLICTS.md 결론 재사용 | 기존 | (나)(마). 정면 충돌 없음 | 재조사하지 않음 |

## 3. 표현 판단 — exceptions/priority 인가, FORBIDDEN_IF 인가

| 경우 | 표현 | 근거 |
|---|---|---|
| 권고 문장 안에 조건이 있음(KD22 Rec 4.1.1 의 eGFR ≥30) | `conditions` | 조건 미충족 = 규칙 INACTIVE. 충돌을 만들지 않는다 |
| 일반 권고 + 다른 출처의 '금기'(DK2 vs DK3) | 일반 권고의 `exceptions: [egfr_lt_30]`(출처 = 라벨 §4) **및** `constraints: FORBIDDEN_IF` | 'contraindicated' 는 선호로 이기고 지는 대상이 아니라 행동 집합에서 제외해야 하는 안전 조건. ASPIC+ 로는 undercut(규칙 적용 차단) 또는 strict 규칙의 반박(엄격 결론은 반박당하지 않음)으로 같은 결과 |
| 동급 권고의 반대 방향(DK5 vs DK6·DK7) | 둘 다 DEFEASIBLE, `priority_over` 비움 | 우선순위 출처 없음 → grounded 의미론에서 UNDECIDED → 의료진 검토. 임의 '최신 우선·구체 우선·라벨 우선' 금지 |
| 원문이 명시한 적용 제외(PP 1.3.7 이식, PP 1.2.3 크레아티닌 30%) | `exceptions` | 원문 문구가 예외를 직접 진술 |
| 같은 행동을 동시에 하면 해로움(PP 1.2.7) | `MUTEX` | 원문 "potentially harmful" |

## 4. 분류 집계(T2D+CKD, 26 권고 단위)

| 분류 | 건수 | id |
|---|---|---|
| (가) 실제로 양립 불가능 | 3 문장 → 1 충돌 쌍(KDIGO vs FDA·ADA) | DK5, DK6, DK7 |
| (나) 적용 조건이 다른 권고 | 9 | DK1, DK2, DK12, DK16, DK17, DK22, DK23, DK25, (DK24 와 DK23 의 관계) |
| (다) 환자 상태에 따라 달라짐 | 5 | DK9, DK10, DK13, DK15, DK19 |
| (라) 단순 주의사항 | 1 | DK11 (+ DK23 의 위험 문구) |
| (마) 전문의 개별 판단 | 2 | DK8, DK24–DK23 관계 |
| 강제 안전 조건·명시 예외 | 7 | DK3, DK4, DK14, DK18, DK20, DK21, DK24 |
| 진단 규칙 | 1 | DK26 |

(한 항목이 두 분류에 걸치는 경우가 있어 합계가 26 과 다를 수 있다.)

## 5. 사용 제한

- 이 조사·모듈은 **알고리즘 검증용 소형 지식**이다. 임상 사용 불가. 용량·감시 간격 같은 실행 세부는 모듈에서 뺐다.
- 판본 위험: ADA 2026, 현행 상표 라벨(Glucophage 등) 문구 미확인. 제네릭 재포장 라벨을 썼다.
- (가) 판정은 '문장 수준 반대 방향'이다. 실제 임상에서 두 권고를 어떻게 조정하는지는 전문의 판단(EXPERT_VALIDATION_04.md 항목 Q4)으로 확인해야 한다.

## 6. 미확인 목록

- ESC 2024 AF·2023 ACS·2021 HF(+2023 focused update)·2024 고혈압 원문(OUP·escardio 403).
- FDA 2016 Drug Safety Communication 원문(fda.gov 404, 아카이브 접근 불가).
- ADA Standards 2026 §9·§11, ADA 2025 §9·§11 의 뒷부분(요약 도구가 앞부분만 읽음), ADA 2025 저자 목록.
- SGLT2i 약제별 현행 라벨의 시작 eGFR 하한.
- NICE NG28(제2형 당뇨병)·NICE CKD 지침 — 이번 조사에서 접근 시도 안 함(03A-R1 에서 NICE 403 이력).
- KDIGO 가 Figure 27 의 eGFR 30–44 시작 제안과 FDA 라벨 차이를 본문에서 직접 논의하는지 — 본문 p. S80–S81 범위에서는 찾지 못함(전체 검색 아님).

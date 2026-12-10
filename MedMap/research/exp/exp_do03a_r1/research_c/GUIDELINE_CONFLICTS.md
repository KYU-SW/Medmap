# EXP-DO-03A-R1 PART C — 지침 충돌 근거 조사 (사양 §18)

- 작성 2026-11-24. 공식 페이지·초록·공개 본문 읽기만. 다운로드·로그인·유료 없음. 가상 권고 생성 없음.
- 확인 수준: [원문] / [원문-발췌](본문 웹페이지를 요약 도구로 읽어 직접 인용 확보, 권고 등급표는 이미지라 미판독) / [초록] / [검색요약] / [기억](인용 전 확인 필요). 표기 규칙은 ALGORITHMS.md 와 같다.
- 01B KNOWLEDGE_AUDIT.md 의 출처 번호(S01~S25)를 그대로 쓴다. 새 출처는 G-번호.
- 구분 원칙(사양): ① 진단 근거 겹침 ② 복수 진단 동시 가능 ③ 치료 권고 실제 충돌 ④ 검사 적용 조건 충돌·불충족. **공존 ≠ 충돌.** '최신 우선', '구체 우선' 같은 임의 해결 규칙은 쓰지 않으며, 근거 없으면 `해결 불가 → 의료진 검토`.

## 0. 결론 요약

- **COPD vs PE 사이에 공식 지침 원문으로 확인된 '치료 권고의 정면 충돌'(한쪽이 하라는 것을 다른 쪽이 하지 말라는 것)은 이번 조사에서 찾지 못했다.** 단, 확인 범위가 ESC 2019 본문 발췌 + GOLD 2026 Pocket Guide(01B 원문 확인분)로 제한적이다 — GOLD 전체 보고서·NICE NG115·ERS/ATS NIV 본문은 접근 실패(403·크기 초과·구독).
- 확인된 것은 대부분 ①·②(진단 근거 겹침, 공존 가능)과 ④(검사 적용 조건 불충족 — D-dimer·임상 점수·조영제 CT)이다.
- ③ 후보로 **실행 조건 수준의 긴장 2건**이 있다: (C2) 양압 환기 — ESC 는 RV 부전 동반 고위험 PE 에서 PEEP 신중·가능하면 NIV/HFNC 선호, COPD 고탄산 호흡부전의 NIV 권고([기억])와 같은 방향이지만 양압의 '정도'에 대한 공존 환자 근거 없음. (C1) 산소 목표 — ESC 는 시작 기준(SaO2 < 90%)만, COPD 쪽 목표 88-92%([기억]). 둘 다 **정면 충돌이 아니라 공존 시 실행 매개변수 근거 부재** → 의료진 검토로 분류.
- 지침 권고와 연구 결과 사이의 긴장 1건: GOLD 는 악화 평가 1단계에 PE 징후 평가를 넣지만([원문] S01), SLICE RCT 는 입원 COPD 악화에서 능동 PE 탐색 전략이 90일 결과를 개선하지 못했다([초록] S06). 대상·개입이 달라 '충돌'로 단정 불가.

## 1. 선행 연구 — 다중질환 지침 통합·충돌 처리

| # | 연구 | 확인 | 방법 핵심 | 충돌 처리·우선순위 | 평가 | MedMap 관련 |
|---|---|---|---|---|---|---|
| G1 | Galopin A, Bouaud J, Pereira S, Séroussi B. An ontology-based CDSS for the management of patients with multiple chronic disorders. Stud Health Technol Inform 2015;216:275-279. doi:10.3233/978-1-61499-564-7-275. PMID 26262054 | [초록] | 지침 내용을 온톨로지 안의 규칙으로 모델링, 환자 자료를 여러 추상 수준에서 맞춤 | 여러 지침 권고의 결정 충돌을 "subsumption graph of the patient profiles" 로 해결 — 즉 **환자 프로파일 포섭(구체성) 기반** | 시제품 1 사례 예시, 정량 없음 | 구체성 원칙을 설계 선택으로 씀. MedMap 은 사양상 '구체 우선' 임의 적용 금지 → 같은 기법을 쓰려면 지침 자체의 적용 범위 진술을 출처로 붙여야 함 |
| G2 | Galopin A 등. Clinical practice guidelines consistency for patients with multimorbidity: T2DM and hypertension. Stud Health Technol Inform 2015;210:344-348. PMID 25991163 | [초록] | 두 지침이 다루는 환자 프로파일과 권고 행동을 온톨로지로 비교, 겹침·잠재 불일치 검출 | 탐지만(해결 기전 없음) | 사례 1: 공통 프로파일 1개, **불일치 권고 0**(약물 병용 가능) | '겹침 ≠ 불일치'를 실증한 사례 — 공존≠충돌 원칙과 같음 |
| G3 | Kogan A, Peleg M, Tu SW, Allon R, Khaitov N, Hochberg I. GoCom. J Biomed Inform 2020;112:103587. PMID 33035704 | [초록] | 단일 질환 CIG(PROforma)를 환자 자료로 실행, 질환별 목표 트리, Controller 가 목표 충돌 탐지 후 대안 계획 생성 | 탐지 범위: 같은 약물 계층의 시작 vs 중단, 상반 생리 효과 목표(혈압 ↓ vs ↑)에 "currently limited to" | 의대생 연구: 완전성 0.31→0.78(P<0.0001), 정확성 0.68→0.83(P=0.001); 임상의 3명이 3 사례 확인 | 목표 기반 충돌 탐지. 우선순위는 지침 권고에서 설명 생성(가중치 언급 없음) |
| G4 | Wilk S, Michalowski W, Michalowski M, Farion K, Hing MM, Mohapatra S. Mitigation of adverse interactions in pairs of CPGs using constraint logic programming. J Biomed Inform 2013;46:341-353. PMID 23376273 | [초록] | 두 지침 논리 모델 + 불완전 환자 자료, CLP | 상호작용 연산자로 약물-약물·약물-질병 상호작용 탐지, 수정 연산자로 완화. 비용·우선순위 언급 없음 | 2 시나리오(십이지장궤양 + TIA), 수치 없음 | 하드 제약 방식(ALGORITHMS C) |
| G5 | Michalowski M, Wilk S, Michalowski W, Carrier M. MitPlan. Artif Intell Med 2021;112:102002. PMID 33581823 | [초록] | PDDL 계획, 임상 행동을 지속 행동(durative)으로, 계획 지평은 의사가 지정 | "patient preferences and action costs" 로 최적화 — **비용 값의 출처는 초록에 없음(확인 필요)** | 예시·임상 사례, 수치 없음 | 시간 계획 통합. 가중치 문제(ALGORITHMS D) |
| G6 | Zamborlini V 등. Analyzing interactions on combining multiple clinical guidelines. Artif Intell Med 2017;81:78-93. PMID 28410780 | [초록] | 확장 TMR 표현, 재사용 가능한 상호작용 탐지 규칙 | 탐지 중심(완화 단계 없음) | 유방암 재활 사례, "considered promising", 정량 없음 | 상호작용 유형 분류 참고 |
| G7 | Anselma L, Piovesan L, Terenziani P. Temporal detection and analysis of guideline interactions. Artif Intell Med 2017;76:40-62. doi:10.1016/j.artmed.2017.01.001 | [검색요약] | 행동·목표·효과·상호작용을 시간 위에 두고 질적·양적 시간 제약 전파 | 시간 겹침이 있을 때만 상호작용 | 확인 필요 | 실행 시점·시간 계획 통합(사양 §18). MedMap 의 as-of 시간 관문과 결합 후보 |
| G8 | Bowles J, Caminati M, Cha S, Mendoza J. A framework for automated conflict detection and resolution in medical guidelines. Sci Comput Program 2019;182:42-63. doi:10.1016/j.scico.2019.07.002 | [초록](Lancaster eprints 레코드) | BPMN 지침 → 형식 모델, Isabelle/HOL 정확성, SMT(Z3) 불일치 탐지 | 최적화로 "medication efficacy and the degree of severity" + 시간 겹침 기준 충돌 최소화 — **효능·중증도 값 출처 미확인** | 확인 필요 | 가중치 최적화형(ALGORITHMS D) |
| G9 | Riaño D, Ortega W. Computer technologies to integrate medical treatments to manage multimorbidity. J Biomed Inform 2017;75:1-13. PMID 28942139 | [초록] | 리뷰: 치료 통합 기술 분류, 성숙도·장단점, 고려 사항 10개 | — | — | 분류 체계 참고 |
| G10 | Van Woensel W 등(Peleg M 교신 공동체). A community-of-practice-based evaluation methodology for knowledge intensive computational methods… J Biomed Inform 2023;142:104395. PMID 37201618 | [초록-서지] | 다중질환 지침 통합 방법들(Wilk·Piovesan·Riaño·Terenziani·Peleg 그룹 공동) 평가 방법론 | — | 확인 필요 | 평가 프로토콜 참고(전문가 검증 계획, PART D 와 연결) |
| G11 | 논증 기반 의료 추론: Fox 등 PROforma·논증(2007 [기억]); Xiao, Zhou, Fox 2022 Math Biosci Eng 19:10445 [초록-서지]; Hunter & Williams 2012 Artif Intell Med(다결과 근거 집계, 3 지침에서 우월 치료가 권고 치료와 일치) [검색요약]; Grando 등 2012 JBI 45:938, 2013 AIM 58:1 [초록-서지]; CONSULT(AAMAS 2019 시연) [검색요약]; ASPIC-G(AAMAS 2018) [검색요약] | 혼합 | ALGORITHMS E | 선호·우선순위는 근거 강도·목표에서 옴(세부 확인 필요) | 대부분 시연·소규모 | EXP-DO-04 첫 구현 후보 |
| G12 | Jafarpour B, Abidi SSR(지침 병합, OWL+SWRL, 2013~2016 [기억]); López-Vallverdú JA, Riaño D, Collado A. Rule-based combination of comorbid treatments(2012 [기억]) | [기억] | 규칙·온톨로지 병합 | 확인 필요 | 확인 필요 | 확인 필요 |

- 우선순위·예외 연구에서 공통으로 보이는 점: 해결 규칙은 (a) 환자 프로파일 구체성(G1), (b) 목표 충돌의 대안 계획(G3), (c) 비용·효능·중증도 최적화(G5·G8), (d) 논증 선호(G11)에서 온다. **(c) 의 값 출처는 초록 수준에서 모두 확인되지 않았다.** (a) 는 원칙 자체가 설계 선택이다.
- MedMap 에 그대로 옮길 수 있는 것: 탐지 구조(G2·G3·G6), 시간 제약(G7), 해결 불가 시 보류(논증 grounded). 옮기면 안 되는 것: 출처 없는 비용·가중치(G5·G8), 근거 없는 구체성 우선(G1 을 일반 원칙으로).

## 2. COPD vs PE — 권고 단위 표

열: 기준 id / 구분(①~④) / 출처·위치 / 원문(짧은 직접 인용 또는 01B 확인 문장) / 대상군 / 적용 조건 / 예외 / 근거 수준 / 확인 / 사용 제한.

### 2-1. 진단 근거 겹침(①)·복수 진단 가능(②) — 충돌 아님

| id | 구분 | 출처·위치 | 원문 | 대상군 | 적용 조건 | 예외 | 근거 수준 | 확인 | 사용 제한 |
|---|---|---|---|---|---|---|---|---|---|
| K1 | ① | S02 ESC 2019 §4.1 | "In patients with pre-existing heart failure or pulmonary disease, worsening dyspnoea may be the only symptom indicative of PE" | PE 의심 성인 | 기존 폐질환 | — | 지침 본문 서술(권고 아님) | [원문-발췌] | 구별 기준 아님(겹침 근거) |
| K2 | ① | S02 ESC §3.3 | 가스교환 장애는 "normally mild, except in patients with pre-existing cardiorespiratory disease" | 급성 PE | — | 기존 심폐질환 | 병태생리 서술 | [원문-발췌] | 저산소 정도로 PE 를 가늠하지 못함 |
| K3 | ① | S01 GOLD 2026 Pocket p.41·그림 4.2 | 악화 정의: 호흡곤란 증가, 빈호흡·빈맥 동반 가능; Rome 중등도 기준 RR ≥ 24, HR ≥ 95, SaO2 < 92% | ECOPD | — | — | 전략 보고서 | [원문](01B) | Rome 수치는 중증도 분류, 'COPD 로 설명 불가' 기준 아님 |
| K4 | ② | S01 GOLD p.41 KEY POINTS | 폐렴·PE·급성 심부전·기흉이 악화 유사 증상을 흉내 내거나 악화시킬 수 있음 | ECOPD | — | — | 전략 보고서 | [원문](01B) | 공존 허용 근거(01B R020) |
| K5 | ② | S01 GOLD 그림 4.1 1단계·그림 4.3 | 악화 평가에 PE 징후 평가 포함; 평가 도구로 임상 확률(객혈·DVT·암·수술·골절), D-dimer, CT 혈관조영 | ECOPD | — | — | 전략 보고서 | [원문](01B) | 평가 순서·임계값은 GOLD 가 정하지 않음 |
| K6 | ②·④ | S02 ESC Table 7(§5.5) | 원형 PESI: "Chronic pulmonary disease" +10 points (단순형 sPESI 에는 이 항목 없음) | 확진 PE 의 예후 분류 | PE 확진 후 | — | 검증된 예후 점수 | [원문-발췌] | COPD 공존이 PE 위험 분류를 올리는 **조건 상호작용** — 충돌 아님 |

### 2-2. 검사 적용 조건 충돌·불충족(④)

| id | 구분 | 출처·위치 | 원문 | 대상군 | 적용 조건 | 예외 | 근거 수준 | 확인 | 사용 제한 |
|---|---|---|---|---|---|---|---|---|---|
| T1 | ④ | S19 ACP BPA6 | "Clinicians should not obtain a d-dimer measurement in patients with a high pretest probability of PE" | 성인 PE 의심 | 고확률 | — | 실무 권고(형식적 SR 아님) | [초록](01B) | 고확률이면 D-dimer 음성도 배제 근거 아님 |
| T2 | ④ | S02 ESC 그림 5 각주 b | "plasma D-dimer measurement is of limited use in suspected PE occurring in hospitalized patients" | 입원 환자 PE 의심 | — | — | 지침 | [원문-발췌](01B) | 입원 COPD 악화에 해당 |
| T3 | ④ | S14 ADJUST-PE + S02 §4.4.1 | 나이 보정 기준치(나이 × 10 µg/L, 50세 초과) | **ED 외래**, 비고확률/unlikely | 비고확률 | — | 전향 관리 연구 | [초록]/[원문-발췌](01B) | 입원 COPD 악화로 옮기면 안 됨 → T4 |
| T4 | ④ | S07 SLICE 사후분석 | 입원 COPD 악화에서 나이 보정 시 민감도 94.1% → 76.5%, 실패율 증가 | 입원 ECOPD(368명) | — | — | RCT 중재군 사후분석(표본 계산 없음) | [초록](01B) | **T3 과 대상군 불일치 = 검사 조건 충돌**. 해결 근거 없음 → 의료진 검토 |
| T5 | ④ | S11·S13(R055·R056) | Wells·YEARS 의 "PE 가 가장 가능성 높은 진단/대체 진단 없음" 주관 항목 | 원 대상 PE 의심 | 의사 판단 기록 필요 | ECOPD 가 대체 진단으로 존재 | 도출·관리 연구 | [초록](01B) | as-of 자료로 계산 불가 → 점수 기반 판정 보류 |
| T6 | ④ | S08 | 원인 불명 COPD 악화에서 Geneva 저확률의 9.2%(95% CI 4.7-15.9) PE | 단일기관 입원 | — | — | 코호트 | [초록](01B) | Geneva 의 COPD 내 검증 제한(R054) |
| T7 | ④ | S02 ESC Table 6, §4.6 | CTPA: "contraindicated in severe renal failure"; iodine contrast "limited use in iodine allergy and hyperthyroidism"; V/Q 선호 대상: "history of contrast medium-induced anaphylaxis, and patients with severe renal failure" | PE 의심 | — | — | 지침 표 | [원문-발췌](이번) | CKD·조영제 과민이 있으면 CTPA 대신 V/Q 고려. **COPD 환자에서 V/Q 해석 제한 진술은 ESC 발췌 본문에서 찾지 못함 → 확인 필요**(PIOPED 계열 근거 [기억]). COPD+조영제 금기 동시 존재 시 검사 선택 근거 없음 → 의료진 검토 |
| T8 | ④ | S15·S16·S17(R057·R058) | PERC 는 ED 외래·gestalt 저확률(<15%) 전제 | ED 외래 저위험 | 8항목 전부 | — | 도출·검증·RCT | [초록](01B) | COPD 악화 입원 집단에 쓰지 않음(DO_NOT_USE) |

### 2-3. 치료·처치 권고 — 충돌 후보(③) 검토

| id | 구분 판정 | PE 쪽 출처·원문 | COPD 쪽 출처·원문 | 대상군·조건 | 판정 근거 | 사용 제한 |
|---|---|---|---|---|---|---|
| C1 산소 | **공존(같은 방향) + 매개변수 근거 부재** — 충돌 아님 | S02 ESC §6.1.1: "Administration of supplemental oxygen is indicated in patients with PE and SaO2 <90%." [원문-발췌] 상한 목표 진술은 발췌에서 찾지 못함 | 악화 시 목표 SpO2 88-92%(조절 산소): GOLD·BTS 2017(O'Driscoll BR 등 Thorax 2017;72 Suppl 1:ii1-ii90, PMID 28507176 — 서지 [초록-서지], 수치 [기억]); NICE QS10 statement 6 — 검색 요약에서 88-92% 확인 [검색요약], 페이지 403 | PE: 확진 PE. COPD: 고탄산 위험 악화 | ESC 는 시작 기준만, COPD 는 목표 범위 → 두 권고가 모순되지 않음. 공존 환자의 목표에 대한 직접 근거는 찾지 못함 | 공존 환자 목표 = 의료진 판단. 시스템이 수치 목표를 고르지 않음 |
| C2 양압 환기 | **실행 조건 긴장(정면 충돌 아님) → 해결 불가·의료진 검토** | S02 ESC §6.1.1: "positive end-expiratory pressure should be applied with caution"; "When feasible, non-invasive ventilation or oxygenation through a high-flow nasal cannula should be preferred"; 삽관은 NIV 를 견디지 못할 때만 [원문-발췌]. 맥락: 양압이 정맥 환류를 줄여 RV 부전 저박출을 악화시킬 수 있음(고위험 PE) | ERS/ATS NIV 지침(Rochwerg B 등 Eur Respir J 2017;50:1602426, PMID 28860265): COPD 악화가 권고 대상 조건 중 하나 [초록]. 고탄산 호흡성 산증(pH 기준)에서 bilevel NIV 강한 권고 — [기억], 본문 접근 실패(403·비OA) | PE 쪽은 고위험(혈역학 불안정·RV 부전) PE 맥락 | 두 지침 모두 NIV 를 삽관보다 선호(같은 방향). 긴장은 '양압의 정도(PEEP/EPAP)' — COPD+고위험 PE 공존 대상 근거를 찾지 못함 | 근거 수준 비교 불가 → 우선순위 없음 → UNRESOLVED_REVIEW |
| C3 항응고 | **공존 — 충돌 근거 없음** | S02 ESC §6.2.1: "anticoagulation should be initiated while awaiting the results of diagnostic tests" (고·중간 임상 확률) [원문-발췌] | GOLD 의 입원 악화 혈전 예방(헤파린) 언급 [기억 — 확인 필요]. COPD 지침이 항응고를 금지하는 진술은 찾지 못함 | PE 고·중간 확률 | 반대 방향 권고 없음. ESC Section 8.2 출혈 위험인자 목록에 COPD 언급 없음(발췌 범위) [원문-발췌] | 출혈 위험·흡입/전신 스테로이드와의 상호작용 지침 근거 없음 → 표시하지 않음 |
| C4 전신 스테로이드·기관지확장제 | **충돌 근거 없음** | ESC 2019 발췌 본문에 corticosteroid·bronchodilator·beta-agonist 언급 "not found" [원문-발췌] | GOLD 악화 시 전신 스테로이드·단시간 기관지확장제 [기억](01B 범위 밖) | — | PE 지침이 이 약제를 제한하지 않음(발췌 범위) | 확인 범위 한정(ESC 본문 361k 자 중 요약 도구 결과) |
| C5 PE 능동 탐색 | **지침 vs 연구 결과 긴장 — 지침 간 충돌 아님** | — | S01 GOLD 그림 4.1: 악화 평가 1단계에 PE 징후 평가 [원문](01B). S06 SLICE: 능동 탐색 전략이 90일 복합 결과 개선 없음(29.7% vs 29.2%) [초록](01B) | 입원 ECOPD | 평가 권고 vs 체계적 탐색 전략은 같은 개입이 아님 | '검사 권고 경고'를 만들 근거로 쓰지 않음(01B R073) |

## 3. MedMap 처리 규칙(이 조사에서 나온 것만)

| 구분 | 처리 |
|---|---|
| ① 진단 근거 겹침 | 03A·시연의 OVERLAP_SHARED_EVIDENCE — 두 질병 설명 유지, 경고 아님 |
| ② 복수 진단 가능 | 후보 유지(기존 질환이 새 질병을 자동 배제하지 않음) |
| ④ 검사 조건 불충족·충돌 | 규칙 UNCONFIRMED/UNMET + 필요 정보 표시. 대상군 불일치(T3 vs T4)는 TEST_CONDITION_CONFLICT 로 기록, 해결 불가 |
| ③ 치료 권고 | 현재 지식(relations.yaml)에 치료 관계 0 → NOT_EVALUABLE. C1·C2 를 지식화하려면 지식 담당이 원문(ESC 권고표 등급·ERS/ATS 본문·GOLD 전체판)을 [원문] 으로 확인한 뒤 relations 형식으로 추가해야 함. 그 전에는 시스템이 치료 권고를 표시·선택하지 않음 |
| 우선순위 | 출처 있는 비교 진술 0건 → 모든 충돌 UNRESOLVED_REVIEW |

## 4. 확인 필요

- ESC 2019 권고 등급(Class/Level): 권고표가 이미지라 미판독(01B K6 과 같음).
- GOLD 2026 전체 보고서·Pocket Guide 의 산소 목표·혈전 예방·NIV·스테로이드 문장: PDF 가 10 MB 초과로 이번 도구로 못 읽음(01B 는 같은 Pocket Guide 를 원문 확인했으나 해당 문장은 기록 없음).
- NICE NG115·QS10: 403. ERS/ATS NIV 2017 본문: 비OA·403. BTS 2017 산소 지침 본문: 구독.
- COPD 에서 V/Q 스캔 진단 제한 근거(PIOPED 계열): 확인 필요.
- G7·G8·G11·G12 의 초록 원문 대조.

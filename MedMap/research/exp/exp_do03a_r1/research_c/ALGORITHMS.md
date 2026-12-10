# EXP-DO-03A-R1 PART C — 충돌 해결·통합 알고리즘 조사 (사양 §16 A~H)

- 작성 2026-11-24. 범위: 문헌·공식 페이지·초록 읽기만(다운로드·로그인·유료 없음). 코드 실험은 `demo/` 합성 시연만.
- 확인 수준: **[원문]** 본문 직접 / **[원문-발췌]** 본문 웹페이지를 요약 도구로 읽어 짧은 직접 인용 확보 / **[초록]** 공식 초록·서지 레코드(Europe PMC) / **[검색요약]** 검색 엔진 결과 요약에서만 확인(초록 수준 미만) / **[기억]** 이번에 확인 못 함 — 인용 전 원문 확인 필요.
- 01B `docs/PRIOR_ART.md` P1~P17(PCT·Noisy-OR·QMR-DT·Reiter·GDE·MaxSAT 진단·ABEL·Richens 등)은 **재조사하지 않고 참조**한다. 아래에서 `PA-P#` 로 표기.
- 원칙(사양 §15·§23): 기존 방법을 무시하고 발명을 주장하지 않는다. 출처 없는 가중치·확률·우선순위는 쓰지 않는다.

## 0. 요약 판정 (MedMap EXP-DO-04 적합성)

| 항목 | 방법 | 판정 | 한 줄 이유 |
|---|---|---|---|
| A | 온톨로지 정렬·그래프 매칭 | **조건부 적합(EXACT·공식 계층만)** | 02B 가 이미 EXACT 코드·IS_A 단언·금지 매핑을 가진다. 자동 유사도 매칭은 '출처 없는 정렬'이 되어 부적합 |
| B | 비배타 결정 트리·규칙 그래프 | **적합(이미 부분 구현)** | 03A decision_path 가 비배타 경로. 남은 것은 규칙 적용 조건 평가의 5상태화(§17-3) |
| C | 제약 충족(CSP) | **조건부 적합(하드 제약만)** | 검증된 금지 제약(R060·R061·DO_NOT_USE)·적용 조건은 하드 제약으로 그대로 표현 가능. 최적화는 불필요 |
| D | Weighted MaxSAT·ILP·CP 최적화 | **현재 부적합(구조 시연만)** | 목적함수 가중치 출처가 MedMap 지식에 0건. 의료 사례도 가중치 출처가 초록에 없음(확인 필요) |
| E | 논증(Dung AF·ASPIC+·defeasible logic) | **적합 — EXP-DO-04 첫 구현 추천** | 우선순위가 없을 때 '해결 불가 보류(UNDECIDED)'가 의미론상 자연스럽게 나온다. 출처 있는 우선순위만 선호로 넣을 수 있다 |
| F | TMS·ATMS | **적합(증분 갱신 부분)** | 새 검사 결과 시 영향 범위만 재계산·정당화 철회. 03A 는 매번 전체 재계산 |
| G | 베이지안·요인 그래프 | **현재 불가(매개변수 없음)** | BAYES_PARAMETERS.md: 공존 소견 분포·COPD 내 우도비 대부분 '공존 자료 없음/검증 필요' |
| H | 그래프 탐색·증분 계산 | **적합(성능·영향 범위 보조)** | 개념→규칙 색인 + 영향 간선만 재평가(시연에서 전체 재계산과 동일 확인) |

---

## A. 온톨로지 정렬·그래프 매칭

| 항목 | 내용 |
|---|---|
| 입력 | 두 지식 원천(예: 01B relations.yaml 개념, 02B 모듈 개념, HPO/SNOMED 코드), 환자 관측 개념 |
| 자료구조 | 개념 노드(코드 집합), 매핑 표(주어·술어·목적어·근거·신뢰도; SSSOM 형식 [기억]: `skos:exactMatch / broadMatch / narrowMatch / relatedMatch`), 계층(IS_A DAG) |
| 계산 | (1) 표준 ID 정렬: 같은 코드(UMLS CUI·SNOMED·HPO)면 EXACT. (2) 상하위: 계층 조상·자손 질의(DAG 도달성). (3) 구조 유사도: 이름·동의어 문자열 유사도 + 이웃 구조 전파(similarity flooding, Melnik 2002 [기억]), 논리 정합성 수리(LogMap, Jiménez-Ruiz & Cuenca Grau 2011 [기억]; AgreementMakerLight, Faria 2013 [기억]) (4) 의미 충돌: 정렬 후 논리 불일치(disjoint 위반) 검사 |
| 출력 | 매핑 집합(관계 종류·근거·출처), 불일치 목록 |
| 복잡도 | 표준 ID 정렬: 해시 조인 O(n+m). 계층 질의: 조상 계산 O(깊이·분기) 또는 사전 계산 이행 폐포 O(V·E). 구조 유사도 매칭: 후보 쌍 O(n·m) × 반복(대형 온톨로지는 색인·블로킹 필수). 논리 수리: 일반적으로 NP-난해 부분 포함 [기억] |
| 장점 | 표준 ID·공식 계층은 재현·감사 가능. SSSOM 은 매핑마다 근거·작성자·도구 기록 |
| 단점 | 자동 유사도 매칭은 오류율이 있고(OAEI largebio 트랙에서도 정밀도·재현율 1 아님 [기억]) 근거가 '알고리즘 점수'라서 MedMap 원칙(출처 있는 지식)과 충돌. 상위→하위 유도는 의미 오류(01B R060: 일반 흉통→흉막성 흉통 금지) |
| 의료 적용 조건 | 매핑 방향 제약(하위→상위만 유효), 후조합(일측·부위 수식어)은 별도 개념, 동의어라도 대상군·정의(예: 'tachycardia' 의 기준값 HR>100 vs ≥95)가 다르면 EXACT 금지(KNOWLEDGE_AUDIT §4.2) |
| 데이터 요구 | 공식 용어 배포본(HPO hp.obo, SNOMED CT RF2 — 02B 에 로컬 존재), 전문가 검토 매핑 표 |
| MedMap 재사용 | 02B `core_copd_pe.yaml` 의 EXACT 코드·`IS_A`(CORE-H001·H002, OFFICIAL_TERMINOLOGY_HIERARCHY)·`MUST_NOT_MAP_TO`(R060·R061), 02B 후조합 규칙(일측). 시연 `step2_align` 이 EXACT 만 통합하고 NARROWER/BROADER/BLOCKED 를 별도 기록 |
| 판정 | **조건부 적합**: 표준 ID·공식 계층·금지 매핑만. 자동 유사도 정렬은 '후보 생성 → 전문가 검토'까지만 |

## B. 비배타 결정 트리·규칙 그래프

| 항목 | 내용 |
|---|---|
| 입력 | 규칙 집합(조건 → 결론), 환자 사실 |
| 자료구조 | 규칙 그래프(조건 노드 → 규칙 → 결론), Arden Syntax MLM(규칙 단위 모듈, HL7 [기억]), PROforma 작업 네트워크(Fox & Sutton 2003 [기억]; GoCom 이 PROforma 사용 [초록]), CQL 식(HL7 [기억]) |
| 계산 | 전방 연쇄(forward chaining). 비배타: 첫 일치에서 멈추지 않고 모든 규칙을 평가(배타 결정 트리와 차이). Rete 알고리즘(Forgy 1982, AIJ 19:17-37 [기억])으로 부분 일치 캐시 |
| 출력 | 발동 규칙 목록·결론 집합(서로 다른 질병 결론 공존 허용) |
| 복잡도 | 단순 평가 O(규칙 수 × 조건 수). Rete 는 사실 변경당 영향 노드만 갱신(최악은 같음, 메모리는 부분 일치 저장) |
| 장점 | 설명 가능(규칙 경로 그대로), 질병별 모듈화 쉬움 |
| 단점 | 규칙 간 상충을 해결하는 의미론이 없음(충돌 해결 전략 = 규칙 순서·특이성·최신성 같은 임의 정책, OPS5 류 [기억]). 깊이·발동 수가 확률처럼 오해됨 |
| 의료 적용 조건 | 규칙마다 원 대상군·적용 조건·예외를 구조화해야 함(예: R050 D-dimer 음성은 비고확률에서만). 미확인 ≠ 음성 |
| 데이터 요구 | 출처 있는 규칙(01B relations.yaml), 구조화 조건(02B RESOLUTION) |
| MedMap 재사용 | 03A `engine.evaluate` decision_path(경로마다 satisfied/unconfirmed, 깊이·점수 없음), 02B reasoning_use 술어 선언. 시연 `step3_applicability`(5상태: MET/UNMET/UNCONFIRMED/CONFLICT/TEMPORAL_NA)·`step4_active_paths` |
| 판정 | **적합(이미 부분 구현)**. 충돌 해결은 B 단독으로 불가 → E 와 결합 |

## C. 제약 충족 (CSP)

| 항목 | 내용 |
|---|---|
| 입력 | 변수(예: 규칙 활성 여부, 권고 채택 여부), 정의역, 하드 제약 |
| 자료구조 | 제약 그래프, 도메인 집합 |
| 계산 | 전파(arc consistency AC-3, O(e·d³) [기억]) + 백트래킹 탐색. 의료 사례: Wilk 등 2013 — 두 진료지침 논리 모델 + 환자 자료에 CLP 로 약물-약물·약물-질병 상호작용 탐지, 수정(revision) 연산자로 완화, 실현 가능한 치료 또는 실패 보고. 평가는 두 임상 시나리오(십이지장궤양 + TIA), 수치 없음 [초록] |
| 출력 | 실현 가능한 할당(또는 불가능 증명 = 충돌 핵심 집합) |
| 복잡도 | 일반 CSP NP-완전. MedMap 규모(규칙 ≤ 수십, 질병 2~수 개)에서는 전파만으로 충분 |
| 장점 | '반드시 지켜야 할 안전 조건'을 하드 제약으로 강제, 불가능하면 최소 충돌 집합(MUS)으로 설명 가능 |
| 단점 | 제약 자체(상호작용 지식)가 출처 있어야 함. 하드 제약끼리 충돌하면 해 없음 → 그 자체가 의료진 검토 사유 |
| 의료 적용 조건 | 하드 제약은 '검증된 금지'만(공식 금기·지침의 명시 금지). 권고 강도 차이를 제약으로 바꾸면 안 됨 |
| 데이터 요구 | 금지·금기 목록(출처·대상군), 환자 사실 |
| MedMap 재사용 | 01B DO_NOT_USE·ONTOLOGY_CONSTRAINT(R057 PERC·R058·R060·R061·R062), 02B MUST_NOT_MAP_TO, 03A guards. 시연: 금지 매핑을 정렬 단계 하드 제약으로 강제(`BLOCKED_BY_HARD_CONSTRAINT`) |
| 판정 | **조건부 적합(하드 제약만)** |

## D. Weighted MaxSAT · ILP · CP 최적화

| 항목 | 내용 |
|---|---|
| 입력 | 하드 절(clause)/제약 + 가중치 붙은 소프트 절/목적함수 |
| 자료구조 | CNF(MaxSAT), 선형 부등식 행렬(ILP), 제약 모델(CP, MiniZinc 등 [기억]) |
| 계산 | 하드 만족 + 위반 소프트 가중치 합 최소화. 핵심 유도(core-guided) MaxSAT(Fu & Malik 2006 등 [기억]), 분기한정 ILP |
| 출력 | 최적 할당 + 목적값 |
| 복잡도 | NP-난해(일반). 실무 크기는 솔버가 빠름. 진단 영역 사용은 PA-P9(MaxSAT 기반 진단 — 최소 카디널리티 진단 열거) 참조 |
| 의료 적용 사례 | (1) Bowles, Caminati, Cha, Mendoza 2019 Sci Comput Program 182:42-63 — 지침을 BPMN 모델로, Isabelle/HOL 로 정확성 검사, SMT(Z3) 로 불일치 탐지, 최적화 솔버로 "medication efficacy and the degree of severity" 및 시간 겹침 기준 충돌 최소화 [초록]. **가중치(효능·중증도 값)의 출처는 초록에 없음 → 확인 필요.** (2) Kovalov & Bowles 2016 — Z3 최적화로 충돌 수·중증도 최소 약물 집합 [검색요약]. (3) Michalowski 등 2021 MitPlan, Artif Intell Med 112:102002 — PDDL 계획, "patient preferences and action costs" 로 최적화, 비용 값의 출처는 초록에 없음 [초록]. (4) 답 집합 프로그래밍(ASP)으로 동반질환 치료 충돌 탐지·수리, 후보 치료마다 벌점으로 순위 [검색요약 — 서지·벌점 출처 확인 필요] |
| '출처 없는 가중치' 문제 | 목적함수의 가중치가 해를 결정한다. 가중치를 바꾸면 '최적 권고'가 바뀌는데, 그 값이 문헌·지침에서 오지 않으면 결과는 **작성자 선호의 계산**이다. 위 사례들의 초록은 가중치를 '사용'한다고만 하고 근거를 밝히지 않는다(본문 확인 필요). MedMap 지식에는 출처 있는 가중치·비용·효용 값이 0건(03A M4_BAYES_DESIGN, 01B relations.yaml meta). 따라서 사양 §16-D 대로 **구조 시연만** 가능하고, 가중치 민감도 분석(가중치 스윕)으로 '결론이 가중치에 얼마나 좌우되는가'만 보고할 수 있다 |
| 장점 | 하드 안전 제약 + 최적화를 한 모델로, 최적성 보장 |
| 단점 | 가중치 정당성 문제. 동점·근접 해의 차이가 임상적으로 의미 있는지 판단 불가. '해결 불가'를 표현하려면 별도 장치 필요(최적해는 항상 하나 나옴) |
| 데이터 요구 | 출처 있는 효용·위해 크기(예: GRADE 근거표의 효과 크기), 환자 선호 — 현재 없음 |
| MedMap 재사용 | C 의 하드 제약 표현. 가중치 없는 형태(하드만)는 C 와 같음 |
| 판정 | **현재 부적합 — 구조 시연만**(가중치 출처 확보 전 구현 금지) |

## E. 논증 (Argumentation, Defeasible Reasoning)

| 항목 | 내용 |
|---|---|
| 입력 | 논증(전제 → 결론, 사용 규칙), 공격 관계(반박 rebut: 결론 충돌 / 약화 undercut: 규칙 적용 자체 부정 / 전제 공격 undermine), 선호(우선순위) |
| 자료구조 | Dung 추상 논증 틀 AF = (Args, Attacks) 방향 그래프(Dung 1995, Artif Intell 77:321-357 [기억]). ASPIC+: 엄격·취소 가능 규칙 + 선호에서 AF 를 생성(Modgil & Prakken 2014, Argument & Computation 5:31-62 [기억]). Defeasible logic: 엄격 규칙·취소 가능 규칙·패배자(defeater) + 규칙 우선순위 관계(Nute 1994 [기억]; Antoniou·Governatori 계열 [기억]) |
| 계산 | 의미론: grounded(유일, 가장 회의적 — 반복 고정점), preferred·stable(여러 확장 가능). 선호 반영: 선호 열세 논증의 공격을 무효화(ASPIC+ defeat). Defeasible logic 은 우선순위로 상충 규칙 중 하나 채택, 우선순위 없으면 둘 다 결론 못 냄(skeptical) |
| 출력 | 논증별 IN/OUT/UNDECIDED 표지, 수용 결론, **해결 불가(UNDECIDED)** |
| 복잡도 | grounded: 다항(선형에 가까운 고정점; 단순 구현 O(|A|·|R|)·반복 ≤ |A|). preferred 확장 자격 판정 등은 NP/coNP 계열 [기억]. defeasible logic(명제)은 선형 시간 [기억] |
| 의료 적용 사례 | (1) Fox 등 PROforma·논증 기반 결정(Fox J et al. IEEE Intell Syst 2007 [기억]); Xiao, Zhou, Fox 2022 Math Biosci Eng 19:10445 "argumentation, recommendation, and explanation in CDS" [초록-서지]. (2) Hunter & Williams 2012 Artif Intell Med — 여러 결과지표의 임상시험 근거를 논증으로 집계, 약한 근거는 메타 논증으로 반박, 3개 지침에서 '우월' 치료가 지침 권고 치료와 일치 [검색요약]. (3) Grando, Glasspool, Boxwala 2012 J Biomed Inform 45:938 목표 기반 지침 유연 실행 논증 논리; Grando 등 2013 Artif Intell Med 58:1 가설 생성·설명 [초록-서지]. (4) CONSULT(Kökciyan, Sassoon, Modgil, Parsons, Sklar 등, AAMAS 2019 시연) — 메타 수준 논증 틀, 논증·공격 스킴, 혈압 관리 예시 [검색요약]. (5) ASPIC-G(Oliveira, Dauphin, Satoh, Tsumoto, Novais AAMAS 2018) — ASPIC+ 에 목표를 넣어 다중질환 결정 [검색요약]. (6) Čyras·Toni 등 ABA 기반 설명 가능 지침 CDS(medRxiv 2022 preprint) [초록-서지] |
| 장점 | (a) 우선순위가 없으면 대칭 공격 → grounded UNDECIDED = 사양의 'UNRESOLVED_REVIEW' 와 정확히 대응. (b) 출처 있는 우선순위만 선호로 추가 가능(선호마다 출처 필드). (c) 적용 조건 미충족 = undercut 으로 자연 표현. (d) 결론마다 논증 트리로 설명 |
| 단점 | 선호 출처가 없으면 대부분 UNDECIDED 로 끝남(정보는 많지 않지만 정직). preferred/stable 은 여러 확장 → 표시 정책 필요. 의료 사례 대부분이 초록 수준 시연·소규모 사례 평가 |
| 의료 적용 조건 | '최신 지침 우선', '구체 규칙 우선' 같은 일반 원칙을 임의로 넣지 않음(사양 §18). lex specialis 류 원칙도 출처(지침 자체의 적용 범위 진술)가 있을 때만 |
| 데이터 요구 | 공격 관계는 지식에서 기계적으로 생성(지지 vs 약화 같은 목표 질병), 선호는 출처 있는 비교 진술 |
| MedMap 재사용 | 03A conflict_resolution(SUPPORT_VS_WEAKEN·RECORD_CONFLICT 기록, auto_resolved=False) → 논증 입력. 시연 `step7_select` + `grounded` |
| 판정 | **적합 — EXP-DO-04 첫 구현 추천**(grounded + 출처 있는 선호만, ASPIC+ 형태로 규칙 적용 조건을 undercut 으로) |

## F. TMS · ATMS

| 항목 | 내용 |
|---|---|
| 입력 | 노드(믿음), 정당화(justification: 전제 노드 집합 → 결론), 가정(assumption), 모순(nogood) |
| 자료구조 | JTMS: 노드마다 IN/OUT 과 지지 정당화(Doyle 1979, Artif Intell 12:231-272 [기억]). ATMS: 노드마다 **label** = 그 노드를 유도하는 최소 가정 집합들의 집합(환경), nogood 데이터베이스(de Kleer 1986, Artif Intell 28:127-162 [기억, 서지는 검색 결과로 확인]) |
| 계산 | 새 사실·철회 시 영향 받는 정당화만 재전파(JTMS). ATMS 는 모든 문맥을 동시에 유지해 문맥 전환 시 재계산 없음 |
| 출력 | 현재 믿음 집합, 각 결론의 근거 가정, 모순 가정 조합 |
| 복잡도 | JTMS 갱신: 영향 부분 그래프 크기에 비례(최악 전체). ATMS label 크기는 가정 수에 지수적일 수 있음 [기억] |
| 의료 적용 사례 | Downing & Shrager 1988 "Assumption-Based Diagnostician" — 의학 개념을 명제 논리로 컴파일해 ATMS 해석으로 진단 설명 생성, ATMS 단순성 때문에 진단 추론의 암묵 가정을 많이 형식화해야 한다고 언급 [검색요약]. 임상 배치 사례는 이번 검색에서 찾지 못함. GDE(PA-P8)가 ATMS 로 다중 고장 충돌 집합 관리 |
| 장점 | '새 검사 결과가 오면 무엇을 취소·재계산해야 하는가'(사양 §16-F)를 정확히 답함. 정당화 철회 시 원래 상태 복귀 보장 |
| 단점 | ATMS 의 문맥 폭발. 의료 자료는 시간 의존(as-of) — 시간 축은 별도 처리 필요 |
| 의료 적용 조건 | 판단 시점 이후 근거 차단(02B 시간 관문)과 결합. 가정 = '악화 가설', '비고확률 기록' 같은 상태·조건 |
| 데이터 요구 | 규칙 의존 관계(개념 → 규칙 색인) — 지식에서 기계적으로 생성 |
| MedMap 재사용 | 03A 는 매번 전체 재평가(정확성은 결정론 테스트로 확인). 시연 `IncrementalEngine`: 개념·조건·상태 → 간선 색인으로 영향 간선만 재평가, 관측 철회 시 이전 결과 복귀 테스트, 전체 재계산과 summary 동일 테스트 |
| 판정 | **적합(증분 부분)**. 전면 ATMS 는 현재 규모에 과함 — 색인 기반 JTMS 수준 권장 |

## G. 베이지안 네트워크·요인 그래프

| 항목 | 내용 |
|---|---|
| 입력 | 변수·구조(DAG 또는 요인), CPT/요인 매개변수, 관측 |
| 자료구조 | BN(조건부 확률표), 요인 그래프(이분 그래프: 변수–요인, Kschischang, Frey, Loeliger 2001 IEEE TIT [기억]), Noisy-OR(PA-P1·P2) |
| 계산 | 정확 추론(변수 제거·접합 트리: 트리폭에 지수), 근사(루피 BP·변분 — PA-P2 Jaakkola & Jordan 1999) |
| 출력 | 사후 확률, explaining away |
| 복잡도 | 정확 추론 NP-난해(일반), 트리폭 w 에서 O(n·d^w) |
| 장점 | 공존·explaining away·의존 근거를 정량 처리 |
| 단점 | 매개변수 출처 필요. 논문 값을 서로 다른 대상군에서 가져와 CPT 로 조합하면 대상군 불일치·의존 이중 계산(사양 §19 금지) |
| 의료 적용 조건 | 같은 대상군(COPD 악화 의심, 판단 시점 일치)에서 측정된 우도비·유병률. 공존 시 소견 분포 |
| 데이터 요구 | BAYES_PARAMETERS.md 참조 — 대부분 '공존 자료 없음/검증 필요' |
| MedMap 재사용 | 03A M4_BAYES_DESIGN(구조만), 01B noisy_or_demo(가정값 스윕). 독립 근거 묶음 → 소견 노드 1개 |
| 판정 | **현재 불가(매개변수)**. 03B 는 출처 매개변수 표가 생긴 뒤 |

## H. 그래프 탐색·증분 계산

| 항목 | 내용 |
|---|---|
| 입력 | 환자 KG + 지식 그래프, 변경분(새 관측·조건·시점) |
| 자료구조 | 개념별 관계 색인(역색인), 모듈별 버전 해시, 부분 그래프 |
| 계산 | 영향 범위 = 변경 개념에서 색인으로 도달하는 규칙(1-hop) + 그 규칙의 목표 질병의 논증 재계산. 일반화: semi-naive Datalog 평가, 증분 뷰 유지, differential dataflow(McSherry 등 CIDR 2013 [기억]) |
| 출력 | 갱신된 판단 그래프 + 영향 받은 규칙 목록(감사 로그) |
| 복잡도 | 변경당 O(영향 간선 + 목표 질병 논증 크기). 시연에서 관측 1건 추가 시 영향 간선 < 전체 56 간선(테스트) |
| 장점 | 성능(사양 §22 45 ms 문제와 연결), 영향 범위 자체가 '무엇이 바뀌었나' 설명이 됨 |
| 단점 | 색인 누락 시 조용한 오류 → 전체 재계산과의 동일성 테스트 필수 |
| MedMap 재사용 | 02B query 색인, 03A module_loader knowledge_hash(모듈별 해시). 시연 `IncrementalEngine` |
| 판정 | **적합(보조)** |

---

## I. 정리 — 무엇이 새롭지 않은가

- 지침 간 충돌 탐지(Galopin·Zamborlini·GoCom·Wilk·Bowles), 시간 계획 통합(Anselma·Piovesan·Terenziani, MitPlan), 논증 기반 결정(Fox·Hunter·CONSULT·ASPIC-G), 증분 믿음 유지(Doyle·de Kleer)는 **모두 기존 연구**다(GUIDELINE_CONFLICTS.md §1).
- MedMap 이 '새 알고리즘'을 주장할 근거는 없다. 남을 수 있는 것은 (a) 출처 있는 관계·적용 조건만으로 AF 를 생성하고 우선순위 출처가 없으면 보류로 끝내는 **운영 규칙**, (b) as-of 시간 관문과 결합한 증분 갱신의 **공학 구현**, (c) 실제 EHR 입력에서의 분포 보고 — 모두 실데이터 미검증.

## J. 확인 필요

- Dung 1995, Modgil & Prakken 2014, Nute 1994, Doyle 1979, de Kleer 1986, Forgy 1982, Kschischang 2001, Fox 2007, McSherry 2013, SSSOM, LogMap, AML: 이번에 원문·초록 미확인([기억]).
- Bowles 2019·MitPlan 2021·ASP 사례의 가중치·비용 값 출처(본문).
- Hunter & Williams 2012, CONSULT, ASPIC-G, Kovalov & Bowles 2016, Downing & Shrager 1988: 검색 요약만 — 초록 원문 대조 필요.

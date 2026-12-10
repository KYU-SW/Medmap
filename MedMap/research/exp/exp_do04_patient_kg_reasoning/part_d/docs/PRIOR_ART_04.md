# EXP-DO-04 PART D2 — 선행연구 비교(신규성 반론 검증용) (2026-11-25)

- 작성: 담당 D. 문헌 조사만(코드·데이터 없음). 01B `docs/PRIOR_ART.md`(P1–P17)와 03A-R1 `research_c/GUIDELINE_CONFLICTS.md`(G1–G12)·`ALGORITHMS.md`(A–F)의 확인 결과를 **재사용**하고, 이번에 서지·초록·원문을 보강했다.
- 확인 표기: **ORIGINAL**(본문 해당 절 직접 확인) / **ABSTRACT**(초록 확인) / **BIBLIO**(서지·DOI 만 Crossref 로 확인, 내용은 기존 지식 → 인용 전 원문 확인 필요) / **SECONDARY** / **미확인**.
- 서지 확인 경로: Crossref API(DOI·권·쪽), Europe PMC·Semantic Scholar(초록), Utrecht 대학 저장소(ASPIC+ 튜토리얼 PDF). 2026-11-25.

## 0. MedMap EXP-DO-04 구성요소(비교 기준)

| 코드 | 구성요소 | 한 줄 정의 |
|---|---|---|
| M1 | 활성 부분 그래프 추출 | 환자 사실·시점으로 조건을 만족하는 규칙만 골라 환자별 부분 그래프를 만든다 |
| M2 | 통합 | 여러 질병 모듈(INTERFACES §3)의 개념·행동을 하나의 규칙 그래프로 합친다 |
| M3 | 논증 재추론 | 활성 규칙에서 논증을 만들고 rebut/undercut/undermine 공격과 출처 있는 선호로 grounded 판정 |
| M4 | 제약 선택 | MUTEX/REQUIRES/FORBIDDEN_IF 로 행동 조합의 FEASIBLE/INFEASIBLE 판정 |
| M5 | 증분 갱신 | 새 검사 결과·철회 시 영향 받는 부분만 다시 계산 |

## 1. 선행연구 항목별 비교

| # | 선행연구 · 서지 | 확인 | 핵심 방법 | 같은 점(M#) | 다른 점 | 결론 |
|---|---|---|---|---|---|---|
| L1 | Wilk S, Michalowski W, Michalowski M, Farion K, Hing MM, Mohapatra S. Mitigation of adverse interactions in pairs of clinical practice guidelines using constraint logic programming. J Biomed Inform 2013;46:341–353. PMID 23376273 (DOI 미확인) | ABSTRACT(03A-R1 G4) | 두 지침 논리 모델 + 불완전 환자 자료, CLP 로 약물-약물·약물-질병 상호작용 탐지·완화 | M4(제약으로 불가 조합 제거), M2(두 지침 결합) | 논증·선호 없음, 증분 없음 | **M4 는 기존 방법과 동일**(CSP 로 금지 조합 거르기) |
| L2 | Wilk S 등. Comprehensive mitigation framework for concurrent application of multiple clinical practice guidelines. J Biomed Inform 2017;66:52–71. doi:10.1016/j.jbi.2016.12.002. PMID 27939413 | ABSTRACT | 1차 논리(FOL) 기반. 지침을 "actionable graphs", 2차 의학 지식을 "revision operators"로 표현, 불완전할 수 있는 환자 자료로 상호작용 식별·대응, 환자 선호 반영 | M2(다중 지침 결합), M4, M1(환자 자료로 적용 지침 경로 결정) | 충돌을 **수정 연산자로 고쳐서** 하나의 계획을 낸다. 우리는 출처 없는 해결을 금지하고 UNDECIDED 로 남김 | **다중 지침 통합 + 환자별 적용은 기존과 동일.** 차이는 '해결 연산자를 쓰지 않는 보류 정책'뿐 — 이것은 방법 신규성이라기보다 설계 정책 |
| L3 | Michalowski M, Wilk S, Michalowski W, Carrier M. MitPlan: A planning approach to mitigating concurrently applied clinical practice guidelines. Artif Intell Med 2021;112:102002. doi:10.1016/j.artmed.2020.102002 | ABSTRACT(03A-R1 G5) | PDDL 계획, 지속 행동, 환자 선호·행동 비용으로 최적화 | M2, M4(계획 제약) | 비용 값 사용(출처 초록에 없음). 우리는 비용·가중치 사용 안 함 | 통합·제약은 동일. 비용 최적화는 우리가 하지 않음 |
| L4 | Kogan A, Peleg M, Tu SW, Allon R, Khaitov N, Hochberg I. Towards a goal-oriented methodology for clinical-guideline-based management recommendations for patients with multimorbidity: GoCom and its preliminary evaluation. J Biomed Inform 2020;112:103587. doi:10.1016/j.jbi.2020.103587 | ABSTRACT(03A-R1 G3) | 질환별 CIG(PROforma) 실행, 목표 트리, Controller 가 목표 충돌 탐지 후 대안 | M1(환자 자료로 실행 경로), M2, 충돌 탐지 | 목표 기반. 탐지 범위 제한(같은 약물 계층 시작/중단, 상반 생리 효과) | 충돌 탐지·환자별 실행은 동일 |
| L5 | Galopin A, Bouaud J, Pereira S, Séroussi B. An ontology-based clinical decision support system for the management of patients with multiple chronic disorders. Stud Health Technol Inform 2015;216:275–279. doi:10.3233/978-1-61499-564-7-275 | ABSTRACT(03A-R1 G1, Crossref 재확인) | 지침 규칙을 온톨로지로, 환자 자료를 여러 추상 수준에서 맞춤, 충돌을 환자 프로파일 포섭 그래프로 해결 | M1(환자 프로파일 맞춤), M2(온톨로지 통합) | '구체 우선' 해결. 우리는 출처 없으면 금지 | 동일(해결 원칙만 다름) |
| L6 | Čyras K, Oliveira T, Karamlou A, Toni F. Assumption-based argumentation with preferences and goals for patient-centric reasoning with interacting clinical guidelines. Argument & Computation 12:149–189(Crossref 발행 연도 2020, 호수 미확인). doi:10.3233/AAC-200523 | ABSTRACT | **ABA+G**: 가정 기반 논증 + 선호 + 목표로 권고·상호작용·환자 상태·선호·우선 목표를 통합해 환자 맞춤 권고 | **M2+M3 의 가장 가까운 선행.** 다중질환 지침 상호작용을 논증으로 환자별 해결 | 형식이 ABA(우리는 ASPIC+ 형). 선호·목표 사용(우리는 출처 있는 선호만, 목표 없음). 증분·제약 분리 여부 미확인 | **'다중질환 지침 충돌을 환자별 논증으로 해결'은 기존과 동일.** 우리가 이 논문과 다르다고 주장하려면 본문 확인 + 실험 근거 필요 |
| L7 | Fox J, Glasspool D, Grecu D, Modgil S, South M, Patkar V. Argumentation-based inference and decision making — a medical perspective. IEEE Intell Syst 2007;22:34–41. doi:10.1109/MIS.2007.102 | BIBLIO | (기존 지식, 원문 미확인) PROforma 계열 의료 논증 기반 결정 | M3 | 확인 필요 | 의료 논증 추론 자체는 기존 |
| L8 | Hunter A, Williams M. Aggregating evidence about the positive and negative effects of treatments. Artif Intell Med 2012;56:173–190. doi:10.1016/j.artmed.2012.09.004 | BIBLIO(03A-R1 은 검색요약) | 임상시험 근거를 논증으로 집계 | M3 | 근거 집계(치료 비교) — 우리는 지침 규칙 논증 | 의료 논증 기존 |
| L9 | Kökciyan N 등. A collaborative decision support tool for managing chronic conditions. Stud Health Technol Inform 2019(권·쪽 미확인). doi:10.3233/SHTI190302 | ABSTRACT | CONSULT: 센서·EHR·지침 통합, "computational argumentation to track the source of data and to resolve conflicts" | M2, M3(출처 추적·충돌 해결) | 뇌졸중 자기관리, 대화형 | 의료 데이터·지침 충돌의 논증 해결은 기존 |
| L10 | Modgil S, Prakken H. The ASPIC+ framework for structured argumentation: a tutorial. Argument & Computation 2014;5:31–62. doi:10.1080/19462166.2013.869766 | **ORIGINAL**(저자 저장소 PDF) | Def 3.10: undercut = 하위 논증의 **defeasible top rule r 에 대해** Conc(A) = −n(r); rebut = 하위 논증 B′ 가 "B″1,…,B″n ⇒ ϕ" 꼴(**defeasible 규칙 결론에만**)일 때 Conc(A)=−ϕ; undermine = **ordinary premise** ϕ 에 대해 Conc(A)=−ϕ. Def 3.12: "A successfully rebuts B if A rebuts B on B′ and A ⊀ B′"; "A defeats B iff A undercuts or successfully rebuts or successfully undermines B" — **undercut 은 선호와 무관하게 defeat**, rebut·undermine 은 선호 비교 후. attack 은 conflict-free 정의, defeat 는 수용성 계산에 쓰임. 선호 순서는 last-link(Def 3.20–3.21)·weakest-link(Def 3.23) | M3 | — | **M3 의 공격 3종·defeat 구분은 ASPIC+ 정의와 동일.** strict 결론은 rebut 당하지 않음(우리 DKM-R06 같은 STRICT 금기 규칙이 이 성질에 기대고 있음) |
| L11 | Modgil S, Prakken H. A general account of argumentation with preferences. Artif Intell 2013;195:361–397. doi:10.1016/j.artint.2012.10.008. 정정 Artif Intell 2018;263:107–110. doi:10.1016/j.artint.2018.05.001 | ABSTRACT | 선호를 반영한 conflict-free 재정의, 합리성 공준 충족 조건 | M3 | — | 선호 처리 기존. **정정본 존재 — 인용 시 함께 표기** |
| L12 | Dung PM. On the acceptability of arguments and its fundamental role in nonmonotonic reasoning, logic programming and n-person games. Artif Intell 1995;77:321–357. doi:10.1016/0004-3702(94)00041-X | BIBLIO + SECONDARY(정의는 L10 Def 3.1 재인용: complete = 자기 수용 논증 포함, preferred = 포함 관계 최대 complete, grounded = 포함 관계 최소 complete) | 추상 논증 틀 AF=(Args, attack/defeat) 과 의미론 | M3(grounded) | — | 동일 |
| L13 | Bowles J, Caminati M, Cha S, Mendoza J. A framework for automated conflict detection and resolution in medical guidelines. Sci Comput Program 2019;182:42–63. doi:10.1016/j.scico.2019.07.002 | ABSTRACT(03A-R1 G8) | BPMN 지침 → 형식 모델, SMT(Z3) 로 불일치 탐지, 최적화로 해결 | M4(SAT/SMT 제약), M2 | 효능·중증도 가중치(출처 미확인) | **SAT/SMT 기반 의료 규칙 충돌 탐지는 기존** |
| L14 | Cuenca Grau B, Horrocks I, Kazakov Y, Sattler U. Modular reuse of ontologies: theory and practice. J Artif Intell Res 2008;31:273–318. doi:10.1613/jair.2375 | ABSTRACT | conservative extension·safety·module 정의, 일반 DL 에서 결정 불가 → 충분조건으로 **locality** 기반 모듈 | M1(지식 일부만 뽑아도 결론이 같아야 한다는 요구) | 대상은 **어휘(시그니처)에 대한 온톨로지 모듈**(환자 사실 기반 아님). 결론 보존 보장(conservative extension)이 있음 — 우리 M1 은 이 보장을 증명하지 않음 | M1 의 '필요 부분만 추출'은 개념상 기존. **보존 보장은 우리 쪽이 약함**(실험으로 전체 추론과 같은지 확인해야 함) |
| L15 | Weiser M. Program slicing. IEEE Trans Softw Eng 1984;SE-10:352–357. doi:10.1109/TSE.1984.5010248 | BIBLIO(내용은 기존 지식) | 관심 변수·지점(slicing criterion)에 영향 주는 문장만 의존 그래프 역추적으로 남김 | M1(결론 literal 에서 depends_on·premises 역추적) | 대상이 프로그램. 우리 '조건 충족 여부로 활성'은 동적 slicing(입력 의존)과 유사 | **결론 기준 역방향 추출은 slicing 과 동일 구조.** 활성 조건 필터는 동적 slicing 에 해당(Korel·Laski 류 — 미확인) |
| L16 | Doyle J. A truth maintenance system. Artif Intell 1979;12:231–272. doi:10.1016/0004-3702(79)90008-0 | BIBLIO(03A-R1 ALGORITHMS F) | 노드별 IN/OUT, 정당화(justification), 철회 시 재전파 | M5 | — | **M5 의 '철회 시 의존 결론만 재계산'은 JTMS 와 동일** |
| L17 | de Kleer J. An assumption-based TMS. Artif Intell 1986;28:127–162. doi:10.1016/0004-3702(86)90080-9 | BIBLIO | 결론별 최소 가정 집합(label), nogood | M5, M4(nogood ≈ 금지 조합) | 다중 문맥 동시 유지 — 우리는 한 시점 문맥 | 동일 계열 |
| L18 | Gupta A, Mumick IS, Subrahmanian VS. Maintaining views incrementally. Proc ACM SIGMOD 1993:157–166. doi:10.1145/170035.170066 (DRed) | BIBLIO | 삭제 시 과다 삭제 후 재유도(Delete/Rederive) | M5 | — | 증분 규칙 추론 기존 |
| L19 | Motik B, Nenov Y, Piro R, Horrocks I. Incremental update of datalog materialisation: the backward/forward algorithm. AAAI 2015;29. doi:10.1609/aaai.v29i1.9409 | ABSTRACT | DRed 가 대체 유도가 많은 사실에서 비효율 → 역·순방향 결합 B/F | M5 | — | 증분 갱신 효율 비교 기준 후보(B/F·DRed) |
| L20 | 환자별 임상 지식 그래프 | 미확인(이번 검색에서 서지 확정 못 함). 01B P12 Rotmensch M 등 Sci Rep 2017;7:5994. doi:10.1038/s41598-017-05778-z 는 **EHR 에서 학습한 질병-증상 그래프**(환자별 아님) [ABSTRACT, 01B] | — | M1 | — | '환자별 KG' 신규성 주장 금지(검색 부족 — 부재 증명 아님) |
| L21 | Zamborlini 2017 AIM 81:78–93; Anselma·Piovesan·Terenziani 2017 AIM 76:40–62; Riaño & Ortega 2017 JBI 75:1–13 | ABSTRACT·SECONDARY(03A-R1 G6·G7·G9) | 상호작용 탐지 규칙, 시간 제약 전파, 통합 기술 리뷰 | M2, 시간 | — | 기존 |
| L22 | PCT(Reggia 1983 Int J Man-Mach Stud 19:437–460. doi:10.1016/S0020-7373(83)80065-0), ABEL(Patil·Szolovits·Schwartz IJCAI 1981), Noisy-OR/QMR-DT(Shwe 1991) | ABSTRACT(01B P1·P5·P10) + Crossref | 공존 진단·잔여 소견 설명 | 잔여 근거 분석 | — | **잔여 근거 = ABEL 'unaccounted component'와 거의 같음**(01B 결론 유지) |

## 2. 구성요소별 판정

| 구성요소 | 판정 | 가장 가까운 선행 | 남는 차이(문헌 측면) |
|---|---|---|---|
| M1 활성 부분 그래프 추출 | **기존과 동일**(조건 검사 + slicing/모듈 추출) | L14, L15, L2·L4(환자 자료로 적용 경로 결정) | 전체 추론과 결론이 같다는 보장을 우리는 증명하지 않음 → 약점 |
| M2 통합 | **기존과 동일**(다중 지침 통합, 온톨로지 정렬) | L2, L5, L6, L13 | 없음(문헌 측면) |
| M3 논증 재추론 | **기존과 동일**(ASPIC+/ABA 의료 적용) | L6(가장 가까움), L9, L10 | '출처 없는 선호 금지 → UNDECIDED 보류'는 설계 정책. 방법 신규성 아님 |
| M4 제약 선택 | **기존과 동일**(CLP/SAT/SMT) | L1, L13 | 없음 |
| M5 증분 갱신 | **기존과 동일**(JTMS·DRed·B/F) | L16–L19 | 없음 |
| 조합(M1–M5 를 한 파이프라인에) | **확인 필요** | L2(통합+환자+FOL 수정), L6(논증+선호+목표) | 다섯 요소를 함께 쓴 선행을 이번 검색에서 확정하지 못함. 조합 자체의 신규성 주장은 **본문 대조 전 금지** |

## 3. 10개 반론 — 문헌 측면 답(실험 측면은 메인 담당이 채운다)

| # | 반론 | 문헌 측면 답 | 실험 측면(메인 담당) |
|---|---|---|---|
| O1 | 필요 규칙 선택은 그냥 조건 검사 아닌가 | **그렇다(문헌상).** 조건 충족 규칙만 실행하는 것은 생산 규칙 시스템·CIG 실행기(L4 PROforma, L2 actionable graph)의 기본 동작. 다른 점이 있으려면 '활성 + 의존 폐포 + 결론 보존'을 함께 보여야 함 | |
| O2 | 부분 그래프는 프로그램 슬라이싱 아닌가 | **구조는 같다.** 결론 literal 기준 역방향 의존 추출 = 정적 slicing(L15), 환자 사실로 거르기 = 동적 slicing(원문 미확인). 온톨로지 쪽은 locality 모듈(L14) | |
| O3 | 통합은 온톨로지 정렬 아닌가 | 개념 맞춤 부분은 **같다**(03A-R1 ALGORITHMS A: ID 정렬·LogMap 류 [기억]). 지침 행동 통합은 L2·L5·L6 가 이미 함 | |
| O4 | 논증은 규칙 기반과 같은가 | **다르다는 문헌 근거 있음.** ASPIC+ 는 공격 3종을 구분하고 undercut 은 선호 무관 defeat, rebut·undermine 은 선호 비교(L10 Def 3.12). 단순 규칙 엔진은 '충돌 시 어느 규칙을 쓸지'를 conflict resolution 전략으로 정하는데, 논증은 우선순위 없을 때 UNDECIDED 를 의미론으로 낸다(grounded, L12). 다만 **defeasible logic(Nute — 03A-R1 [기억])도 우선순위 없으면 둘 다 결론 못 냄** → '규칙 기반과 다름'은 '단순 전방 추론과 다름'으로 한정해야 함 | |
| O5 | 계산량만 늘리는 것 아닌가 | 문헌은 답하지 않음. ASPIC+ 확장 계산 복잡도는 의미론별로 다름(grounded 는 다항 — L12 성질 [기억]) | |
| O6 | 경고 감소는 표시 방식 변경 아닌가 | 문헌 측면에서 **경고 수 감소 = 임상 이득이라는 근거 없음.** 03A-R1 EXPERT_VALIDATION_PLAN §9 도 '불필요 경고 감소' 주장을 사전 등록 없이 금지 | |
| O7 | 독립 모듈이 모든 정보를 쓰면 재추론이 필요한가 | 모듈이 서로의 결론을 전제로 쓰지 않으면 결합해도 각 모듈 결론이 바뀌지 않는다는 것은 conservative extension 개념(L14)과 같다. **재추론이 필요한 것은 모듈 간 공격·제약이 있을 때뿐** — T2D+CKD 모듈의 DKM-R03 vs R04/R05 처럼 서로 다른 출처가 같은 행동에 반대 결론을 낼 때 | |
| O8 | 반박 근거 누락(없는 근거를 '반박 없음'으로) | ASPIC+ 는 지식에 없는 반대 논증을 만들지 않는다 — 닫힌 세계 가정은 지식 범위 문제. 01B·03A 원칙 '미확인 ≠ 음성'과 같은 쟁점. INSUFFICIENT_INFORMATION 상태를 따로 두는 것은 설계 선택(문헌 신규성 아님) | |
| O9 | 지식 추가 효과와 알고리즘 효과 혼동 | 문헌 측면 답 없음(실험 설계 문제). 같은 지식으로 기준선·제안 방법을 비교해야 함 | |
| O10 | 잔여 근거 분석은 PCT/ABEL/Noisy-OR 아닌가 | **같다.** ABEL 'unaccounted component'(01B P10), PCT 최소 덮개(P5), Noisy-OR explaining away(P1·P2). 01B 결론 유지 | |

## 4. 인용 규칙

- 본문(ORIGINAL)으로 확인한 것은 L10 하나뿐. 나머지는 ABSTRACT 또는 BIBLIO → 논문·보고서에 방법 세부를 인용하기 전 원문 확인.
- L6(Čyras 2021)은 EXP-DO-04 M2+M3 의 가장 가까운 선행이므로 **본문 대조가 최우선 미결 과제**.

## 5. 미확인 목록

- L6 Čyras 2020/2021 본문(IOS Press PDF 403 — 초록만).
- L7 Fox 2007, L8 Hunter 2012, L12 Dung 1995, L15 Weiser 1984, L16 Doyle 1979, L17 de Kleer 1986, L18 Gupta 1993: 초록·본문 미확인(서지·DOI 만).
- L1 Wilk 2013 DOI, L9 Kökciyan 2019 쪽 번호.
- 동적 slicing 원 문헌(Korel & Laski 1988 [기억]), defeasible logic(Nute 1994 [기억]), ASPIC+ 의료 적용 사례(ASPIC-G AAMAS 2018 — 03A-R1 검색요약).
- 환자별 임상 지식 그래프 대표 문헌.
- M1–M5 를 함께 쓴 선행 존재 여부.

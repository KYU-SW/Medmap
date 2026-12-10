# BASE-19 통합 엔진 알고리즘 구조 (80회차 조사, 2026-12-05, 코드 판독 기준)

판정: **규칙·지식 그래프·집계 통계 기반의 결정적 엔진. 학습된 모델(신경망·트리·LLM)은 핵심 경로에 없음.**
기준 코드: `base19_engine/engine_b19.py`(SHA-256 e381c143…, 12-05 18:46) · `extract/extractor_b19.py`(d08947ba…, 15:29, `EXTRACTOR_VERSION=b19-extract-0.1.0(02A-context-reuse)`) · `knowledge_b19.py` · 지식 DB `kb.sqlite`(7404aa98…) · 통계 DB `prior.sqlite`(048afa3a…).

## 0. 모델·라이브러리 사용 여부(실제 import 확인)
| 구분 | 결과 |
|---|---|
| torch·transformers·sklearn·xgboost·lightgbm·spacy | 엔진·추출기·BASE-09/10B/11 모듈 import 없음 |
| 외부 API(OpenAI·Anthropic·requests·http) | 없음 |
| pickle | 용어 사전 캐시(`lexicon_v6.pkl`)만 |
| 별도 프로세스 | 진단 기준 판정 `b09_worker.py`(BASE-09/10B/11 규칙) — stderr 를 버림(`criteria_b09_bridge.py:45`) |
| 과거 실험에만 있는 학습 모델 | BASD(DDXPlus, 외부 비교용) · DiagAgent-7B(외부 비교용) · BASE-14 자체 모델 — **통합 엔진에 연결 안 됨** |

## 1. 호출 경로(한 사례)
`MedMapEngine.run(inp)` = `prepare()`(1~4단계) → `finish()`(5~10단계)

| 단계 | 함수(파일:줄) | 하는 일 |
|---|---|---|
| 1 추출 | `X.extract`(extractor_b19.py:335) ← 02A 추출기 함수 재사용 + `labs_b19` | 문서마다 용어 사전(최장 8단어) 일치 → 개념(CUI/HP) · 종류(disease/finding/test/drug/lab) · 상태(PRESENT/ABSENT/UNCERTAIN/HISTORICAL) · 시간성 · 경험자 · 다의 표시 · 검사 값·상태 |
| 2 시간 | `_temporal_filter`(:807) | as_of 가 있으면 04B R2 규칙으로 미래·대체·철회 근거 제거. 없거나 잘못되면 그대로 통과 |
| 2 상태 | `evidence_view`(:68) | 다의(AMBIGUOUS)·환자 외 경험자 제외 → present/absent/uncertain(과거 제외) · 질환 언급(확정·의심·과거·배제) · 과거 질환(history) · 약물 · 검사 상태 |
| 2 통계 환자군 | `prepare`(:851-866) | setting INPT→검사 MIMIC4_INPT_T24 · 주호소 MIMIC4_ED, ED→MC-MED. DiagBench 는 INPT 고정 |
| 3 의사 판단 연결 | `prepare`(:902-944) | 의사 가설 문장 추출 → 질환 개념 1개(prefer_kb/prefer_kb2) |
| 3 후보 | `candidates`(:540-577) | §2 |
| 4 근거 비교 | `compare`(:579-664) | §3 |
| 6 진단 기준 | `finish`(:968-1001) | 의사 판단 + 지지 근거 많은 상위 40 → BASE-09/10B/11 규칙(충족·미충족·반대 수를 지지/반대 근거로 추가), BASE-11 복합·의심 후보 추가 |
| 5 정렬 대상 | `:1003` | 근거 비교 대상 중 지지 근거 ≥1 · 의사 판단 · 과거 질환 |
| 5 순위 | `rank`(:666-728) | §4 |
| 5 중복 정리 | `:1029-1047` | exact(공식 EXACT 관계) 또는 name(표시 이름) |
| 7 의사 판단 검토 | `:1055-1074` | §5 |
| 8 질문 | `questions`(:731) + `medmap_core`(:276) | §6 |
| 9·10 경고 | `:1093-1127` | §5 |
| 그래프 | `:1130-1146`(B19_GRAPH, 기본 꺼짐) · `kg_generic_b19`(표시만) | 순위 불변 |
| 출력 | `:1158` | 순위 60개(cand_limit) · 전체 후보 목록 · 검토 · 가설 · 질문 · 경고 · trace(단계·개수만) |

## 2. 후보 생성(`candidates`, :540-577) — 합집합
환자 소견 = present + 검사 이상값에서 만든 소견(`lab_findings`, :101 — 이상일 때만). 각 경로 결과를 **CUI 키 사전에 합집합**으로 넣음(교집합·점수 결합 없음, 개수 제한 없음).
| 경로 | 조건 | 탐색 |
|---|---|---|
| A_MENTIONED_DISEASE | 추출된 개념이 질환 | 그 질환 자체 |
| A_FINDING / C_LAB | 소견(문장/검사 유래) | `diseases_with_finding`(knowledge_b19.py:151): 소견의 동의 집합(EXACT) + **1단계 상위·하위 개념(HIER, 최대 400개, 하위는 LIMIT 300)** 에 대해 edge(PHENOTYPE·LIT_COOCCUR) + UMLS 소견 관계 전부. PHENO_NOT 만 제외 |
| K_LIT | 위 탐색 중 문헌 공출현(HSDN·MEDLINE) | 별도 경로 표시 |
| H_DATA_CC | 소견마다 | 주호소↔진단 통계 lift>1 상위 30(`CCLik.diseases_for`, min_n 10) |
| H_DATA_LAB | B19_QUAL=1 일 때 정성 검사 | 정성 결과 통계 상위 |
| D_HISTORY · D_DRUG_INDICATION | 과거 질환 · 약물 | 그 질환 · 약물 적응증 질환 전부 |
| E_DOCTOR · E_DIFFERENTIAL | 의사 판단 | 그 질환 + DisMech 감별 목록 |
- 다단계 간접 탐색(증상→검사→기전→질환)은 **없음**. 간접 = 소견 계층 1단계 + 의사 판단 감별 + 약물 적응증.
- 과거 질환으로 새 질환 확장: 없음(과거 질환 자체만 후보).
- 중복 제거: 후보 단계에선 CUI 단위(같은 CUI 여러 경로 = 1개, 경로 집합 보존). 동의 CUI 통합은 순위 뒤 dedup 에서만.

## 3. 근거 비교(`compare`, :579-664)
| 근거 | 계산 | 값 범위 |
|---|---|---|
| 서열 지지 | 질환 프로필(동의 CUI 전체의 edge + UMLS 관계)과 소견 일치. `_support_grade`: PHENO_FREQ 하한≥.8 → 4, 그 외 3, PHENO·UMLS_FINDING·MECH 2, LIT 0. 계층(HIER) 일치는 −1. **등급 ≥2 만 지지** | 2~6/근거 |
| 반대 | PHENO_NOT·UMLS_EXCLUDES(EXACT) · 빈도 ≥.8 인 소견이 명시적 부정 · 질환 언급 부정/배제 | 개수 |
| 수치 | 지식 빈도 평균(EXACT) · `NOT:` 1−빈도 · `CC:` 주호소 기록 확률 · `LAB:` 측정 검사 상태 확률 · `SC:`/`SCNOT:`(B19_SC) · `LABQ:`(B19_QUAL) | 0~1 |
| 직접 언급 | 환자 현재 질환 언급 6, 의심 5→3, 부정 = 반대 | |
| 주호소 통계 지지 | lift>1·n≥10 이면 PHENO_FREQ(3) 지지 추가 | |
- 미언급 소견은 음성 근거로 쓰지 않음(명시적 부정만). 측정 안 한 검사엔 통계 적용 안 함.

## 4. 순위(`rank`, :666-728, rank_mode=weighted)
쌍 (a,b) 마다:
- `ordinal(d) = Σ 지지 등급 − 3 × 반대 수` (상한 없음)
- `dnum = Σ_k max|·| log(p_a,k / p_b,k)`, k = **두 후보 모두 가진 수치 근거 키**(같은 관측은 `_dep_key` 로 1개)
- `dprior = log((n_a+.5)/N) − log((n_b+.5)/N)`(진료 기록 빈도, DiagBench = MIMIC-IV 입원)
- `tot = (ordinal(a) − ordinal(b)) + dnum + λ·dprior`, λ=0.25 → tot>0 이면 a 승, =0 이면 동률(비교 불가 범주 없음)
- 정렬: 승수 → ordinal → 지지 수 → CUI 문자열. 이후 중복 정리 → 상위 60 출력.
- 척도: 서열 차이는 수 단위~수십(근거 개수 비례), 로그 비는 대개 ±수 이내, λ·dprior 는 ±수 — **정규화·보정 없이 합산**. 정렬 대상 중앙 1,263(사례 기준)개 전체 쌍 비교.
- 점수에 안 들어가는 정보: 나이·성별(입력 계약에 없음) · 약물(후보만) · 시간(필터만) · 그래프 · 질환 중요도/위험도.

## 5. 검토·경고(:1055-1127)
- h = 의사 판단 질환. 설명 안 되는 소견 = 환자 소견 중 h 지지에 없는 것.
- 대안 = **전체 순위 상위(의사 판단 제외) 3개** 중 설명 안 되는 소견을 지지하는 것.
- 상태: 지식 관계 0 → INSUFFICIENT · 반대 근거 ≥1 → OPPOSE · 대안이 있고 순위가 h 보다 위(또는 h 가 목록에 없음) → NEEDS_CHECK · 그 외 SUPPORTED.
- 근거 재확인(9): NEEDS_CHECK/OPPOSE 이면 기여도 최대 근거 1개를 먼저 확인시키고 경고 보류.
- alert_new(10) = 표시 상태 ∧ 확인 대기 아님 ∧ 이전 경고 서명(상태+상위3)과 다름.
- 새 정보 갱신: `prev` 상태에 새 근거를 덮어쓰기 병합, `retract` 목록 제거, as_of 로 정정·철회. 질환 점수의 연속적 갱신(사후 확률 갱신)은 없음 — 매 호출 다시 계산.

## 6. 질문 선택(`questions`·`medmap_core`)
- 질문 후보 = h 와 대안 상위 3의 프로필 소견 중 아직 묻지 않은 것.
- 비교 대상 = h 가 설명 못 하는 소견(P(e|h)<.05)을 P(e|a)≥.3 으로 설명하는 대안(가중 상위 5).
- 점수 s(x) = Σ_i w_i·½[(p_h+p_a)|log(p_h/p_a)| + ((1−p_h)+(1−p_a))|log((1−p_h)/(1−p_a))|] — 대칭 KL(Jeffreys) 형태의 구별력. 빈도가 없으면 서열 모드.
- 대안 가중 w = 승수 비(확률 아님).

# EXP-DO-01B coexistence_audit(M3) 설계 — 구현 v0(합성 검증만, 실데이터 미실행)

- 원칙
  - 확률·점수·임의 임계값을 쓰지 않는다.
  - 정량 기준은 `knowledge/relations.yaml` 관계의 qualifier 에 있을 때만 쓴다.
  - 의학 지식의 유일한 출처는 `knowledge/relations.yaml`(지식 출처 감사 담당)이다.
  - 이 문서 작성 시점에 그 파일은 **없다**. 그래서 구현·테스트는 합성 픽스처(`tests/fixtures.py`, 의학 출처 아님)로만 했다.
- 선행기술 판단(`docs/PRIOR_ART.md`, 선행기술 조사 담당)을 먼저 반영했다.
  - 공존 비교(3)·잔여 근거(5)는 parsimonious covering·ABEL·Noisy-OR 의 **재구현**이다.
  - 그래서 M3 를 새 추론 이론으로 주장하지 않는다.
  - 비교에는 고전 방법 기준선 M4(PCT 최소 덮개)를 넣었다. Noisy-OR 은 출처 있는 확률 매개변수가 없어 NOT_APPLICABLE 이다.

## 0. 기존 방법과의 차이를 먼저 적는다
| 구성 요소 | `assess_working_dx`(M0/M1) | hybrid v5-2A 다질환 비교 | graph_engine union-find | PCT(M4) | M3 가 다르게 하는 것 | 단순 규칙 추가인가? |
|---|---|---|---|---|---|---|
| 1 보유 vs 악화 | 현재 진단 노드 1개(DX:COPD). 보유·악화 구분 불가 | 가설 출처(의사/AI/기록) 구분은 있으나 COPD 악화 개념 미지원 | — | 알려진 장애 1개 | `COPD_PRESENT`(이전 기록 근거)와 `COPD_EXACERBATION_HYPOTHESIS`(출처: 의사 기록 / 실험 부여)를 분리. 악화 설명 범위는 악화 가설이 있을 때만 활성 | 상태 표현 변경(규칙 아님). 단 Noisy-OR 에서 별도 노드로 두는 일반 기법과 같은 발상 |
| 2 설명 범위 | 그래프 간선 = 설명 | 관계별 판단 | — | 장애가 덮는 소견 | `EXPLAINED_BY_STATE` 관계를 상태별로 분리 | 지식 표현. 범위 지식 자체가 없으면 공허 |
| 3 공존 비교 | 지지 묶음 '개수' 비교로 다른 후보 제시(`n_clinical >`) | 가설 간 배타 없음, 개별 평가 | — | 덮이지 않은 소견이 있으면 {COPD, PE} | 개수 비교 없음. **현재 진단 범위 밖의 '구별 관계' 독립 근거 묶음 ≥ 1** 일 때만 PE 추가(추가 페널티) | PCT + '구별 관계 요구'. 요구 자체는 규칙이다. 판단: 재검토 대상 → §8 |
| 4 중복 계산 | 근거 노드 1회, source_id·DEPENDS_ON 묶음 | 근거 ID·중복 처리 | **재사용**(`eval_disease` → `support_groups`) | 집합 덮개라 중복 개념 약함 | 구별 근거끼리 같은 원천 기록·DEPENDS_ON 이면 묶음 1개 | 재사용(새 기여 아님) |
| 5 잔여 근거 | unexplained 4분류(그래프 경로 기준) | — | — | 미덮개 소견 | 6분류: EXPLAINED_BY_CHRONIC_STATE / EXPLAINED_BY_EXACERBATION_SCOPE / DISCRIMINATING_FOR_ALT / UNEXPLAINED_SUPPORTS_ALT / UNEXPLAINED_NO_KNOWLEDGE / MISSING_DISCRIMINATOR | ABEL 잔여 개념과 같은 발상, 정량 배분은 없음 |
| 6 구별 증거 | 구별 의미 표현 불가(지지 간선과 같음) | D-dimer·CTPA 등 PE 규칙 | — | 없음 | `DISCRIMINATES_FOR` 관계(출처 필수, 정량 qualifier 선택) | 지식 사용. 방법 기여 아님 |
| 7 판단 보류 | 그래프 안 양성 근거 0 일 때만 HOLD. 정보 부족과 근거 기반 무신호를 못 나눔 | 보류(INSUFFICIENT) 있음 | — | 없음 | **구별 근거가 미확인(미시행·대기·기록 없음·판단 불가)이면 HOLD_MISSING_INFORMATION**, 구별 관계 없는 잔여만 있으면 HOLD_INSUFFICIENT_EVIDENCE | 규칙이다. 선행기술(P6·P8·P15)과 겹친다. 남는 것은 사유 단위 분리를 실제 as-of 입력에서 보고하는 운영 기여뿐 |
| 8 추적성 | 경로·출처 | 관계 출처 | — | — | 모든 분류에 관계 id·출처·evidence_id·가설 출처 | 공학 |

**정직한 요약**
- M3 와 PCT(M4)의 차이는 둘이다.
  - (a) 구별 관계를 요구한다.
  - (b) 미확인 구별 근거가 있으면 보류한다.
- 둘 다 '규칙'이며 선행기술이 있다. 새 이론 기여는 없다.
- 남을 수 있는 기여는 다음뿐이다(`PRIOR_ART.md` §1-3, 모두 가설).
  - 실제 EHR as-of 입력에서 이 조합의 운영 효과(경고·보류 분포)
  - 지식 구축

## 1. 입력 계약
| 입력 | 형식 | 규칙 |
|---|---|---|
| `asof` | 01A `asof_adapter.AsOfInput`(6상태, 시점 T 정보만) | 재사용. 참조 기준(CTPA·라벨) 입력 금지, T 이후 결과 금지(01A 테스트로 보장) |
| `chronic` | `ChronicContext(present, present_evidence, exacerbation_origin, exacerbation_source_event)` | present 는 보유 근거 필수. 악화 가설 출처는 PHYSICIAN_RECORDED(근거 기록 필수) / EXPERIMENTAL_ASSIGNED. 보유 없이 악화 가설 불가 |
| `kb` | `KnowledgeBase`(USE 관계만) | 관계 필드: id·status·subject·predicate·object·source(비면 거부)·qualifier(선택). 스키마가 다르면 추측 매핑 없이 오류 |
| `alt` | "PE" | 이번 범위 |
- source_id 규약: 어댑터 lineage `<case>:<concept>:<row_id>` → `<case>:<row_id>`. 같은 원천 기록에서 나온 개념은 묶음 1개다.

## 2. 판정 순서(5범주, 사전 고정)
1. COPD 보유 근거 없음, 또는 alt 지식 없음 → `NOT_APPLICABLE`
2. 구별 근거 독립 묶음 ≥ 1 → `COEXISTENCE_REVIEW`
3. 미확인 구별 근거 ≥ 1 → `HOLD_MISSING_INFORMATION`
4. 구별 관계 없는 잔여(지지만 있음 / 지식 없음) ≥ 1 → `HOLD_INSUFFICIENT_EVIDENCE`
5. 그 외(모든 양성이 범위 안 + 구별 근거 전부 확인 음성) → `NO_ADDITIONAL_SIGNAL`
- 분류 우선순위: 구별 관계(정량 qualifier 충족) > 판정 불가 qualifier(→ MISSING) > 보유 범위 > 악화 범위 > alt 지지 > 지식 없음.
- 구별 관계가 설명 범위보다 우선한다. 지식이 '이 정도면 악화로 설명 안 됨'을 정량으로 줄 때만 범위를 넘을 수 있다.

## 3. 기준선
| ID | 내용 | 지식 |
|---|---|---|
| M0 | 01A A 그대로(`do01_baselines.baseline_a`) | DisMech PE·COPD |
| M1 | 같은 `assess_working_dx`(원본 무수정) + relations.yaml USE 관계를 MedGraph 간선으로 추가(어댑터, 원 그래프 deepcopy) | DisMech + relations.yaml |
| M4 | PCT 최소 덮개(선행기술 대표) | relations.yaml |
| M3 | coexistence_audit | relations.yaml |
| C1·C2 | 01A 원 규칙(원 적용 조건 유지, 비교 B) | 01A |
- M1 의 추가 간선 등급은 원 엔진 최고 등급(LITERATURE_QUOTE_IN_TEXT)으로 고정했다. M1 에 유리한 쪽이다.
- 합성에서 이 선택이 결과를 바꿨다: S03 이 등급 없음이면 SIGNAL, 최고 등급이면 NO_SIGNAL. M1 의 판정이 '지지 묶음 등급·개수 비교'에 의존한다는 구조적 취약점이다.

## 9. 공개·감사 규칙(01A 잔여 반영)
- 감사 키는 0 으로 미리 초기화한다.
- 실데이터 결과는 봉인만 만든다. 공개 요약은 일반 역산 점검(정수 계획 또는 원자 집합 rank 기반)을 거친 뒤에만 만든다. 01A 점검기는 합집합 쌍만 본다.
- 실행마다 `provenance.py` 증적을 남긴다.

## 10. 미해결
- `knowledge/relations.yaml` 미생성 → M1·M3·M4 의 실제 지식 적용, 정량 qualifier, Geneva·C2 원문 대조 모두 대기
- T1~T20 은 사용자 원 정의(2026-11-24 수령)로 교체했다(`tests/test_t01_t20.py`). 이전 초안은 구성요소 테스트 C1~C20(`tests/test_components_c01_c20.py`)으로 보존한다.
- 흉막성 흉통처럼 01A 어댑터에 없는 개념은 `audit(extra_items=...)` 확장 소견으로만 입력한다(T7). 01A 실데이터 로더는 이 개념을 추출하지 않으므로 PHASE 9 에서는 항상 미기록이다.
- 관계 적용 조건 `qualifier.requires`(T10): 조건 개념이 확인되지 않으면 그 관계를 어느 방향으로도 쓰지 않는다(MISSING_DISCRIMINATOR · APPLICABILITY_UNMET).
- 같은 원천 기록의 모순(어댑터가 둘째를 거부)이 있으면 NO_ADDITIONAL_SIGNAL 을 내지 않는다(T15).
- 확률적 고전 방법(Noisy-OR)은 출처 있는 매개변수가 없어 비교하지 못한다.

## 11. M3 와 선행기술(M4 PCT · M5 Noisy-OR · ABEL)의 계산상 차이 — 합성 사례로 확인
- 근거
  - `tests/test_prior_art_baselines.py`
  - `docs/SYNTHETIC_COMPARISON.md`
  - `docs/NOISY_OR_SWEEP_DEMO.md`(임의 확률 — 지식·성능 아님)

| 비교 | 같은 지식·입력에서 출력이 갈리는가 | 내용 |
|---|---|---|
| M3 vs **M4(PCT 최소 덮개)** | **두 경우에만 갈린다** | (a) 구별 근거 미확인: M4 NO_SIGNAL ↔ M3 HOLD_MISSING_INFORMATION (S01·S04·S10). (b) 구별 관계 없는 지지 소견: M4 SIGNAL ↔ M3 HOLD_INSUFFICIENT_EVIDENCE (S06). 구별 근거 양성·전부 음성 사례에서는 방향이 같다(S02·S03·S05·S08·S09) |
| 01A F1 의 성격 | — | PCT 에서 COPD 를 해에 고정하면 공유 소견만 있는 사례는 {COPD} 가 최소 덮개다 → NO_SIGNAL. **F1 은 최소성 원칙이 정의상 만드는 결과(알려진 성질의 재관측)다.** 새 실패 유형으로 주장하지 않는다 |
| M3 vs **M5(Noisy-OR)** | 계산 방식이 다르다(이진 vs 연속) | 임의 확률 16조합 전부에서, COPD=1 고정 시 호흡곤란의 PE 사후확률은 COPD 미관측 때보다 **낮지만 사전확률보다는 높다**(0 으로 흡수되지 않음). M3·M4 는 공유 소견을 이진으로 '설명됨' 처리한다. M5 는 출처 있는 확률이 없어 **실데이터에서는 NOT_EVALUABLE** 이다 |
| M3 vs **ABEL**(unaccounted component) | 구현으로 확인 불가 | ABEL 은 수치 소견의 '정도'를 원인별로 나누고 남은 양을 잔여로 둔다. M3 는 정도 배분이 없다. relations.yaml qualifier 의 임계값으로 '범위 안/밖'만 판정한다 = ABEL 의 거친 근사. 정량 범위 지식이 없으면 두 방법 모두 적용 불가 |
| M3 vs Richens 2020(반사실 sufficiency) | 구현하지 않음 | 확률 모델 필요(M5 와 같은 이유로 NOT_EVALUABLE). M3 의 '현재 진단 범위 밖 잔여'는 sufficiency 의 이진·규칙 판과 같은 목적이다 |

**결론(PRIOR_ART 판단을 따름)**
- M3 의 계산 구조는 PCT 최소 덮개에 두 가지 **보류 규칙**을 더한 것이다.
  - '구별 관계 요구'
  - '미확인 구별 근거 보류'
- 공존 비교·잔여 근거 자체는 PCT·ABEL·Noisy-OR 의 재구현이다. **방법 신규성은 주장하지 않는다.**
- 남는 질문은 운영 측면이다. 실제 as-of 입력에서 두 보류 규칙이 경고·신호 분포를 어떻게 바꾸는가(탐색적 기술).
- 이것도 M4 를 같은 지식·입력 기준선으로 함께 보고할 때만 서술할 수 있다.

## 12. 실제 지식(knowledge/relations.yaml v1, 46관계) 반영 (2026-11-24)
- 로더: `knowledge_loader.kb_from_relations_v1`. yaml 머리말의 relation_type 정의를 그대로 쓴다. 추측 매핑은 하지 않는다.

| relation_type | 판정 반영 | 비고 |
|---|---|---|
| CAN_EXPLAIN | EXPLAINED_BY_STATE(COPD_PRESENT / COPD_EXACERBATION) | **정성 관계만**. qualifier 0. Rome 수치는 쓰지 않는다(R062 DO_NOT_USE, meta.quantitative_discriminator_between_ECOPD_and_PE_exists=false) |
| SHARED_NONSPECIFIC | 구별 근거 아님(지지로만) | R021~R024 |
| DISCRIMINATING_FOR_REVIEW | DISCRIMINATES_FOR(PE) | USE: R033 흉막성 흉통(확장 개념 `EXT:HP:0033771`), R035 객혈, R036 일측 하지(확장 개념) |
| RISK_FACTOR | RISK_FACTOR_FOR(PE) — 구별 근거 아님 | R040~R042 |
| TEST_APPLICABILITY / NOT_INFORMATIVE / COEXISTENCE_PLAUSIBLE | 관계 id 단위 **구조화 변환표**(`V1_TABLE`)에 있는 것만 판정 반영, 나머지는 추적 전용 | 아래 |
| ONTOLOGY_CONSTRAINT | DO_NOT_USE(R060·R061) → 일반 흉통→흉막성, 하지 증상→DVT 매핑을 만들지 않는다 | 테스트로 확인 |

- algorithm_use_scope
  - USE 만 판정 근거로 쓴다.
  - USE_AS_CONTEXT_ONLY(18) 는 `kb.context`, DO_NOT_USE(5) 는 `kb.forbidden` 에 둔다.
  - 판정 근거(잔여 분류의 relation_ids)에 이 둘이 나타나면 `RuntimeError` 로 즉시 실패한다.
- 소견 개념 결정
  - finding.concept 가 어댑터 개념이고 finding.hpo 가 그 개념의 HPO 와 같을 때만 어댑터 개념을 쓴다.
  - 그 외에는 확장 개념 `EXT:<hpo>` 이다. 그래서 R033(concept=CC_CHEST_PAIN, hpo=흉막성)은 일반 흉통과 연결되지 않는다.
- 구조화 변환표(사람 검토 대상)

| 관계 | 반영 |
|---|---|
| R020 COEXISTENCE_PLAUSIBLE(USE) | 공존 가설 허용 전제. 없으면 NOT_APPLICABLE |
| R050 TEST_APPLICABILITY(USE) | `EXCLUSION_TEST(DDIMER, requires PRETEST_NON_HIGH_DOCUMENTED)` — D-dimer 음성은 비고확률 기록이 확인될 때만 배제 방향 |
| R051 NOT_INFORMATIVE(USE) | D-dimer 양성은 PE 근거 묶음에 넣지 않음 → 정보 부족(NOT_COUNTED_AS_PE_EVIDENCE)으로 표시. 인용 범위: limitations 원문 중 'PE 지지 근거 묶음에 넣지 말 것'만 판정에 쓰고, '영상 필요성' 서술은 출력·보고에서 검사 권고로 옮기지 않는다 |
| R070 NOT_INFORMATIVE(USE) | 저확률 평가만으로 배제 불가 → 배제 검사가 적용되지 않으면 NO_ADDITIONAL_SIGNAL 을 내지 않음 |

- 입력 계약에 없는 구별 소견(흉막성 흉통, 일측 하지, 검사 전 확률 기록)은 MISSING_DISCRIMINATOR(NO_RECORD|NOT_IN_INPUT_CONTRACT)로 남긴다.
- 결과(합성 입력, 실제 지식)
  - M3 는 객혈이 있을 때만 COEXISTENCE_REVIEW 를 내고, 나머지는 HOLD_MISSING_INFORMATION 이다.
  - NO_ADDITIONAL_SIGNAL 은 흉막성·일측 하지·검사 전 확률 기록이 모두 '확인 음성/확인'일 때만 가능하다. 01A 실데이터 로더로는 도달할 수 없다.
- M1·M4 의 relations 반영
  - USE 관계 중 MedGraph·덮개로 표현 가능한 것만 쓴다: CAN_EXPLAIN·SHARED·DISCRIMINATING·RISK_FACTOR, 단 어댑터 개념만.
  - EXCLUSION_TEST·플래그·확장 개념은 표현할 수 없다. 이것이 M1·M4 의 구조 한계다(GAP_SEPARATION §4).

## 13. 1차 gate(2026-11-24 05:17) 반영
- **실데이터 동치**(PROTOCOL §0): relations v1 + 01A 로더에서 M3 = COEXISTENCE_REVIEW ⇔ 객혈 확인 양성, 그 외는 HOLD_MISSING_INFORMATION 이다. 보류 사유는 `AuditResult.missing_levels()` 로 계약/사례 수준으로 나눈다.
- **R041**: V1_TABLE `RISK_REQUIRES` — 적용 조건 ACTIVE_MALIGNANCY_DOCUMENTED(입력 계약에 없음 → 항상 미충족). knowledge/ 파일은 수정하지 않았다.
- **R035**: V1_TABLE `DISC_SINGLE_ITEM` — 객혈만으로 낸 검토는 `review_basis = SINGLE_SCORE_ITEM_ONLY` 로 따로 표시한다.
- **분류 명칭의 강도**: DISCRIMINATING_FOR_ALT = 지식의 DISCRIMINATING_FOR_REVIEW(약한~중간 '추가 검토 단서', 확진·배제 기준 아님)에 해당하는 소견이라는 뜻이다. 'PE 를 구별한다'는 뜻이 아니다. 출력·문서에서 'PE 시사' 표현을 쓰지 않는다.
- **위험요인**: 과거력·나이 같은 위험요인은 '설명할 소견'이 아니다.
  - 잔여 분류에서 빼고 `risk_factors` 로 추적한다(관계 id, 적용 조건 충족 여부 포함).
  - 적용 조건이 있는 위험요인(R041)이 확인 양성이면 계약 수준 MISSING 으로 둔다.
- **M4**: PCT 기본형(PRIOR_ART P5)에서 장애는 '발현(manifestation)'을 덮는다.
  - 그래서 덮개 대상은 소견만이다. HX_*·AGE_* 와 위험요인 관계는 덮개에서 뺀다. 제외 목록은 사례별로 남긴다.
- **M1**
  - SHARED_NONSPECIFIC 주 매핑은 SUGGESTS → DX:PE 다. 같은 소견이 COPD 악화(CAN_EXPLAIN 간선)와 PE 양쪽에 연결되는 것이 '두 상태 모두에서 나타남'의 그래프 표현이다.
  - 민감도 1: SHARED 를 COPD 쪽만.
  - 민감도 2: 간선 등급 없음(UNGRADED).
  - 적용 조건이 있는 관계(R041·R050)는 간선으로 추가하지 않는다.
- **사유 문자열 중립화**: 검사 권고로 읽힐 수 있는 표현을 뺐다(`NOT_COUNTED_AS_PE_EVIDENCE:R051`). 금지 표현 목록은 `coexistence_audit.FORBIDDEN_REASON_WORDS`.
- **확장 소견**: 확인 상태(양성·음성)인데 이용 가능 시각이 없으면 거부한다.
- **R070 분기**: 지식에 R050(배제 검사)이 있으면 실행되지 않는 방어 분기다. v1 에서는 도달할 수 없다(코드 주석으로 문서화).
- **사전 고정**: `make_freeze.py` → `FREEZE.json`(판정 코드 16개·relations.yaml·V1_TABLE SHA). 실행기는 불일치하면 BLOCKED 로 멈춘다.

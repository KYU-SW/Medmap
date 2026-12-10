# EXP-DO-03A-R1 PART C — 모듈 선택·충돌 처리 8단계 계산 구조 (사양 §17) — 설계 + 작은 합성 시연

- 작성 2026-11-24. 상태: **설계 + 합성 시연(32 테스트 통과)**. 실제 권고 자동 선택 엔진 아님. 임상 성능·정확도 주장 없음.
- 코드: `demo/module_selection.py`, 테스트: `demo/test_module_selection.py`
  실행: `cd research_c/demo && python3 -B -m unittest -v test_module_selection` (CPU, 0.02 s, 파일 쓰기 없음)
- 지식 출처(모두 import·읽기 전용)
  - 의학 관계: 01B `knowledge/relations.yaml` — `algorithm_use_scope == USE` 만 실행(23개 관계). USE_AS_CONTEXT_ONLY·DO_NOT_USE 는 `INACTIVE_SCOPE` 로 원본 보존.
  - 관계 구조(술어·주어·목적어·구조화 적용 조건): 02B `ontology/migrate_relations.RESOLUTION`(01B 원문 사람 검토 변환표). 관계 id 집합이 relations.yaml 과 다르면 중단.
  - 용어 계층: 02B `modules/core_copd_pe.yaml` 의 `IS_A`(OFFICIAL_TERMINOLOGY_HIERARCHY) 단언만. 금지 매핑: RESOLUTION 의 `MUST_NOT_MAP_TO`(R060·R061).
  - 질병 모듈 경계·상태 활성 조건: 03A `md03a.module_loader.default_modules()`(copd·pe).
- 만들지 않은 것: 가중치·확률·점수·우선순위·치료 권고·배제 규칙. 우선순위 입력은 `source` 필드가 비면 `DemoError`.

## 0. 전체 흐름과 상태

```
PatientCase(as_of, 관측[], 상태 근거{}, 적용 조건{})
  └─1 후보 모듈 ──2 개념 정렬 ──3 규칙 적용 조건 평가 ──4 활성 경로 ──5 부분 그래프 통합
        └─6 충돌 검출 ──7 규칙 조합 선택(논증·하드 제약·출처 우선순위) ──8 통합 판단 그래프 갱신(증분)
```

| 객체 | 자료구조 | 비고 |
|---|---|---|
| `Edge` | (rid, 술어, 역할, 소견 개념, 질병/상태 개념, 구조화 조건, 01B 사용 범위, 출처 id) | 관계 × 주어 × 목적어 곱. 현재 56 간선 |
| `Knowledge` | 간선 목록, 모듈, 모듈별 목표 개념, IS_A 사전, 금지 쌍 집합, relations.yaml SHA | 불변(읽기 전용) |
| 규칙 기록 | 간선 key → {rule_state, triggered, reason, obs_ids, need_info, modules, sources} | 비활성도 삭제하지 않음 |
| 판단 그래프 | 개념 노드 → {obs_ids, edges[(rid, 역할, 질병, 모듈)], explains_multiple} | 공유 소견 1 노드 |
| 논증 틀 | 질병별 (논증 집합, 공격 집합, 표지, verdict) | 논증 = 역할:개념(같은 개념 다관측 = 1 논증) |

규칙 상태 전이(간선 1개, 입력이 바뀌면 처음부터 같은 순서로 다시 판정 — 이력 의존 없음)

```
사용 범위 ≠ USE ──────────────▶ INACTIVE_SCOPE (원본 보존)
메타 관계(조건·공존·금지) ─────▶ KNOWLEDGE_ONLY
질병 상태 비활성 ──────────────▶ UNMET
적용 조건 CONFLICT ────────────▶ CONFLICT
적용 조건 ABSENT ──────────────▶ UNMET (비활성, 원본 보존)
적용 조건 UNKNOWN ─────────────▶ UNCONFIRMED (보류 + need_info=조건)
시점 이후 근거만 ──────────────▶ TEMPORAL_NA
같은 개념 PRESENT·ABSENT ──────▶ CONFLICT
PRESENT ───────────────────────▶ MET, triggered
ABSENT ────────────────────────▶ MET, not triggered (배제 근거로 쓰지 않음)
기록 없음·UNKNOWN ─────────────▶ UNCONFIRMED (need_info=소견, 미확인 ≠ 음성)
```

## 1. 후보 모듈 검색

- 입력: 모든 모듈, 환자 관측 개념. 출력: 모듈별 `CANDIDATE` + 닿은 개념 + 기존 확진 목록 포함 여부(정보로만).
- 규칙: **기존 확진 목록에 없다고 제거하지 않는다**(테스트 `test_pe_kept_although_not_in_confirmed_list`). 근거가 하나도 닿지 않아도 후보 유지(`test_module_without_evidence_still_candidate`) — 표시 여부는 경고 정책(03A alert_management)의 일.
- 복잡도: O(모듈 × 간선). 실패 조건: 모듈 파일 형식 오류 → md03a ModuleError(조용한 대체 없음).

## 2. 개념 정렬

- EXACT(같은 02B 개념 id)만 판단에 통합. 상하위는 `NARROWER_NOT_MERGED`(환자 개념이 더 구체적) / `BROADER_NOT_MERGED`(더 일반적)로 **별도 관계로만 기록**. 금지 쌍(R060 일반 흉통→흉막성 흉통, R061 하지 증상→DVT)은 `BLOCKED_BY_HARD_CONSTRAINT`.
- 예: 일반 흉통 기록은 R033(흉막성 흉통 → PE 검토 단서)을 발동하지 않음(`test_general_chest_pain_not_mapped_to_pleuritic`). 흉막성 흉통은 R033 EXACT + 일반 흉통 관계에는 NARROWER 기록만.
- 설계 선택(가설, 미검증): 하위→상위 추론은 의미상 타당하지만 이 시연은 통합하지 않는다. 상위 개념 관계(R014 일반 통증)가 USE_AS_CONTEXT_ONLY 라 영향이 없고, 상위로 올릴 때 '같은 근거 두 번 세기' 위험이 있기 때문. EXP-DO-04 에서 '하위 관측이 상위 관계를 충족' 규칙을 넣으려면 같은 관측이 두 간선에 쓰이는 것을 독립 단위 1개로 묶어야 한다.
- 복잡도: O(관측 × 관계 개념 × 계층 깊이). 실패 조건: 계층 순환 → 조상 계산은 방문 집합으로 종료(순환 자체는 02B 검증기 담당).

## 3. 규칙 적용 조건 평가

- 5상태(사양): 충족 MET / 불충족 UNMET / 미확인 UNCONFIRMED / 충돌 CONFLICT / 시점 적용 불가 TEMPORAL_NA. 그 밖에 INACTIVE_SCOPE·KNOWLEDGE_ONLY(실행 제외, 원본 보존).
- 질병 상태 활성: 03A 모듈 `state_activation`(COPD_PRESENT ← 진단 기록, COPD_EXACERBATION ← 가설) 그대로.
- 예: R050(D-dimer 음성 → PE 약화)은 `PRETEST_NON_HIGH_DOCUMENTED` 가 UNKNOWN 이면 UNCONFIRMED + need_info, ABSENT 면 UNMET, PRESENT 면 MET(테스트 4건).
- 복잡도: 간선당 O(조건 + 관측) → 전체 O(E·(c+o)). 실패 조건: RESOLUTION 에 없는 술어 → DemoError.

## 4. 활성 경로 추출

- 발동 간선마다 (관측 id → 관계 → 질병, 역할, 출처) 1 경로. **깊이·길이·발동 수를 가능성으로 쓰지 않는다**(경로에 depth 필드 없음 — 테스트).
- 복잡도 O(E log E)(정렬).

## 5. 부분 그래프 통합

- 개념 노드 1개(공유 소견도 1개) + 모듈·관계별 간선 보존. 두 질병을 설명할 수 있으면 `explains_multiple=True` 로 **둘 다 유지**.
- 중복 계산 금지: 같은 개념의 여러 관측은 노드 1개·논증 1개(`test_duplicate_observations_one_argument`). 03A evidence_fusion(union-find: 같은 레코드 키·DEPENDS_ON) 수준의 묶음은 시연에 넣지 않았다(03A 에서 이미 검증) — EXP-DO-04 에서 연결.
- 복잡도 O(E).

## 6. 충돌 검출

| 종류 | 충돌인가 | 시연 처리 |
|---|---|---|
| OVERLAP_SHARED_EVIDENCE(공유 소견, 두 질병 설명 가능) | **아니오**(진단 근거 겹침) | 기록만, 두 설명 유지 |
| RECORD_CONFLICT(같은 개념 PRESENT·ABSENT) | 예 | PHYSICIAN_REVIEW, 자동 선택 없음 |
| SUPPORT_VS_WEAKEN(같은 질병에 검토 단서 + 적용 가능한 약화) | 예 | 7단계 논증으로 |
| TEST_CONDITION_UNCONFIRMED(검사 해석 조건 미확인) | 아니오(조건 불충족·미확인) | 규칙 보류 + 필요 정보 |
| RULE_CONDITION_CONFLICT(적용 조건 기록 충돌) | 예 | PHYSICIAN_REVIEW |
| TREATMENT_RECOMMENDATION(약물·치료 권고) | 판정 불가 | `NOT_EVALUABLE_NO_KNOWLEDGE` — relations.yaml 에 치료 권고 관계 없음(GUIDELINE_CONFLICTS.md 후보는 지식화 전) |
| 지침·개념 의미·출처·버전 충돌 | — | 03A KNOWLEDGE_CONFLICT(conflict_group) 재사용 대상. 현재 지식에 conflict_group 0 → 시연 미포함 |

복잡도 O(관측 + E).

## 7. 규칙 조합 선택 — 논증 + 하드 제약 + 출처 우선순위

- 하드 제약(검증된 안전 조건): DO_NOT_USE 관계는 논증을 만들지 못함, 금지 매핑은 2단계에서 차단, 적용 조건 미충족 규칙은 3단계에서 논증 생성 전 제외(= ASPIC+ undercut 을 생성 단계에서 적용).
- 논증 틀: 질병마다 `REVIEW_CUE:개념`(추가 검토 방향 — 확진 아님) vs `WEAKENS:개념`(약화 방향 — 배제 아님)이 서로 반박(대칭 공격).
- 우선순위: `{"winner": rid, "loser": rid, "source": 출처}` 만 받음. 열세 → 우세 공격만 제거. **현재 출처 있는 우선순위 0건** → 대칭 유지.
- 의미론: Dung grounded(반복 고정점). verdict = `UNRESOLVED_REVIEW`(UNDECIDED 존재) / `REVIEW_ARGUMENT_ACCEPTED`(검토 논증 IN, 공격 없음) / `WEAKENING_ONLY`(약화만 — 후보는 유지, 배제 아님).
- 예: 객혈(R035) + 비고확률 기록 하 D-dimer 음성(R050) → SUPPORT_VS_WEAKEN → 두 논증 UNDECIDED → UNRESOLVED_REVIEW(테스트). '최신 우선·구체 우선' 같은 임의 원칙 없음.
- 복잡도: 질병당 O(|A|²) 공격 생성 + grounded O(|A|·|R|) 반복 ≤ |A|.
- 실패 조건: 출처 없는 우선순위 → DemoError(조용히 무시하지 않음).

## 8. 통합 판단 그래프 갱신(증분)

- `IncrementalEngine`: 개념·조건·질병 상태 → 간선 key 역색인. 새 관측(및 그 조상 개념)·조건 변경·관측 철회 시 영향 간선만 3단계 재평가, 4~7단계는 간선 결과에서 재구성(저렴). 시점(as_of) 변경은 보수적으로 전체 재평가.
- 정확성 기준: 매 갱신 후 `run_full` 과 정규 요약(summary) 동일(5단계 갱신 시나리오 테스트), 영향 간선 수 < 전체 간선 수, 관측 철회 시 이전 상태 복귀(JTMS 성질).
- 보존: 비활성·보류 규칙과 이유, 충돌 이유, 출처가 모든 상태에 남음.
- 복잡도: 갱신당 O(영향 간선·(c+o)) + O(E)(4~7단계 재구성). 규모가 커지면 4~7단계도 목표 질병 단위로 증분화.
- 실패 조건: 색인 누락 → 전체 재계산과 불일치(테스트가 잡음). 시간 관문 변경 시 전체 재평가로 안전 쪽 처리.

## 9. 시연 결과 (2026-11-24)

- `python3 -B -m unittest test_module_selection` → **32 tests OK**(0.013 s).
- 돌연변이 확인(테스트가 핵심 성질을 실제로 잡는지, 스크래치 스크립트로 런타임 패치 — 파일 미수정):
  | 돌연변이 | 실패 테스트 수 |
  |---|---|
  | 약화 논증 무시(ARG_AGAINST 비움) | 2 |
  | 미확인 적용 조건을 충족으로 처리 | 2 |
  | 출처 없는 우선순위 허용 | 1 |
  | 금지 매핑 제약 제거 | 1 |
- 쓰기 범위: `research_c/` 밖 파일 변경 0(find -newer 확인), relations.yaml SHA 불변(테스트), 바이트코드 미생성(`-B`, `sys.dont_write_bytecode`).

## 10. 한계 (정직하게)

- 합성 입력·구조 성질만 시험. 실데이터·임상 판단 정확도와 무관.
- 03A evidence_fusion(DEPENDS_ON·같은 레코드 키 묶음), 02B 환자 KG·시간 관문, 03A 경고 묶음과는 아직 연결하지 않음 → EXP-DO-04 작업.
- 현재 지식에서는 논증이 거의 항상 '검토 단서만 → ACCEPTED' 또는 '충돌 → UNRESOLVED_REVIEW' 둘 중 하나다. 출처 있는 선호가 없으므로 논증 틀이 '해결'하는 사례는 0 — 이것이 실제 지식 상태다.
- 기록 없음(NOT_IN_RECORD)과 명시적 UNKNOWN 을 시연은 둘 다 UNCONFIRMED 로 둔다(03A 는 사유를 구분) — 연결 시 03A 사유 코드 사용.

## 11. EXP-DO-04 로 넘길 구현 단위(추천 순)

1. 03A 엔진 출력(DiseaseAssessment·RuleRecord) → 이 설계의 규칙 기록 어댑터(새 디렉터리, 03A 코드 수정 없음).
2. 7단계 논증을 ASPIC+ 형태로: undercut(적용 조건)·rebut(지지 vs 약화)·undermine(기록 충돌) 구분, grounded 만.
3. 8단계 증분을 02B 환자 KG 변경 이벤트에 연결 + 전체 재계산 동일성 회귀.
4. 우선순위 표(출처 필수 스키마)만 만들고 빈 채로 시작 — 지식 담당이 GUIDELINE_CONFLICTS.md 근거로 채울 때만 사용.

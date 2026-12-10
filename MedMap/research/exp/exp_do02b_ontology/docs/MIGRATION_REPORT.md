# 산출물 6·11 — 46개 관계 마이그레이션과 M3·M4 호환 (PHASE B5·B8)

판정: **통과(합성 입력 범위).** 원본 불변 · 의미 보존 · M3·M4 판정 동일. 실제 DEV 재실행 없음(필요 시 별도 승인).

## 변환
- 입력: 01B `knowledge/relations.yaml`(SHA-256 a1a45f01…, FREEZE.json 값과 일치 확인 후 진행, 변환 후 재확인) — 읽기만.
- 변환표 `ontology/migrate_relations.RESOLUTION`(46행, 사람이 검토 가능한 명시 표). 판단 의미 표지는 01B `V1_TABLE` 에서 그대로 가져옴.
- 결과: 관계 46개 → 단언 56개(한 관계가 여러 (주어, 목적어) 쌍이면 relation_id 공유: 예 R021 → COPD 악화·PE 2건, R062 → 활력 3×상태 2 = 6건).
- 사용 범위 대응: USE 23 → ACTIVE_FOR_REASONING, USE_AS_CONTEXT_ONLY 18 → REFERENCE_ONLY, DO_NOT_USE 5 → PROHIBITED_FOR_REASONING.
- 술어 대응: CAN_EXPLAIN(상태→소견) · SHARED_NONSPECIFIC(소견→각 상태) · DISCRIMINATING_FOR_REVIEW · HAS_RISK_FACTOR(PE→요인) · TEST_APPLICABILITY → HAS_APPLICABILITY_CONDITION(R052~R059) 또는 WEAKENS_HYPOTHESIS(R050, 음성 결과·비고확률 기록 조건) · NOT_INFORMATIVE → NOT_INFORMATIVE_FOR · COEXISTENCE_PLAUSIBLE · ONTOLOGY_CONSTRAINT → MUST_NOT_MAP_TO.

## 의미 동일성 검증(개수 아님) — tests/test_migration.py
- 원 필드 전부 보존: 적용 조건·근거 서술·출처 목록(인용·URL·위치·확인 수준 순서까지)·제한·확실성·근거 수준·사용 범위·finding 원문.
- 소견 개념의 01B 입력 이름이 01B `_v1_subject` 규칙과 일치(일반 흉통 CC_CHEST_PAIN vs 흉막성 EXT:HP:0033771, 일측 하지 후조합 등).
- COPD 보유(R001)와 악화(R010)가 서로 다른 상태 개념, 공유 소견 4개가 두 상태 모두에, R041 활성 악성 조건 구조화, R050 비고확률 조건·음성 극성, R051 양성 비정보, R060 일반→흉막성 매핑 금지, 금지 관계 5개 = {R057,R058,R060,R061,R062}.
- 실패 경로: 원본 SHA 불일치·RESOLUTION 누락 → MigrationError(테스트).

## M3·M4 호환 — tests/test_m3m4_compat.py
- 구조: 온톨로지 → 01B KnowledgeBase 어댑터 결과가 `knowledge_loader.load_relations()` 와 필드 전체 동일(relations 순서·출처 문자열·requires·flags·context·forbidden·trace_only·context_subjects). USE 23 = 판정 17 + 플래그 3 + 추적 3 동일. 폐암·CKD 등 모듈을 추가한 저장소에서도 동일.
- 행동: 무작위 합성 입력 1,500건(확장 소견·적용 조건 개념·만성 맥락 4종) — M3 AuditResult 전체(판정·사유·잔여 분류·독립 묶음·위험요인·검토 근거)와 M4 결과 전체(악화 가설 유/무) 동일. 판정 COEXISTENCE_REVIEW·HOLD_MISSING_INFORMATION·NOT_APPLICABLE 경로 포함, NO_ADDITIONAL_SIGNAL 경로 별도 확인.
- 01B `tests/test_relations_kb.py` 전체를 온톨로지 유래 지식으로 재실행(01B 테스트 코드 무수정, 모듈의 kb() 만 대체) → 통과.
- M1 그래프 추가 간선 목록·판정도 동일(참고).
- 변이 검증: R035 의 '단일 점수표 항목' 표지를 지우면 검증기 G 가 COPD_PE_SEMANTICS_CHANGED 로 잡음.
- 한계: 판정 동일성은 합성 입력 기준. 01B 는 M3≈M4·PE_POS 0/10 으로 실패한 실험이며, 이 호환은 '같은 지식·같은 판정'만 보장하고 성능을 바꾸지 않는다.

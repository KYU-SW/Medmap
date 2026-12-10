# 산출물 3·4·5 + 기술 비교 — 공통 스키마, 관계 정의·제약, 출처·버전·적용 조건 (PHASE B3·B4)

정본 코드: `ontology/schema.py`(개념 종류·관계 선언), `ontology/store.py`(저장·색인), `ontology/validators.py`(제약 검사).

## 1. 개념 종류(사양 A~G 55종 + 확장 2종)
A 질병 7 · B 소견 8 · C 검사 9(+확장 AssessmentInstrument) · D 치료 7 · E 환자 특성 7(+확장 Gene) · F 근거 7 · G 환자 진단 과정 8.
- G 는 환자층 전용: 일반 저장소(OntologyStore)가 거부(StoreError). 일반 개념 ↔ 환자 인스턴스는 INSTANCE_OF 로만 연결.
- 질병 상태 축(보유·악화 등)은 DiseaseState 개념 + HAS_STATE(배타 아님). COPD 전용 클래스 없음(MM:COPD + 상태 2개는 데이터).
- 검사 개념(LaboratoryTest 등) ≠ 결과 범주(TestResult) ≠ 환자 결과 인스턴스(환자층 ClinicalObservation/측정).
- 후조합: Concept.components(초점 + 좌우 수식어 등), attrs 의 postcoord 규칙(데이터).

## 2. 관계(사양 34종 + 확장 2종 + 환자층 5종)
각 관계에 선언: 의미 · 허용 시작/도착 유형 · 방향 · 역관계 · 전이성 · 적용 조건 필수 여부 · 출처 필수 여부 · 층(GENERAL/PATIENT/MAPPING) · 추론 사용 범위 · 금지 해석.
추론 사용 범위: HIERARCHY_ONLY / STRUCTURE / EXPLANATION_SCOPE / REVIEW_CUE / NOT_DISCRIMINATING / RISK_CONTEXT / TEST_INTERPRETATION / HYPOTHESIS_DIRECTION / REFERENCE / PROVENANCE / MAPPING / PROHIBITION / PATIENT_RECORD.
주요 금지 해석(코드 선언 + 검증기): ASSOCIATED_WITH≠CAUSES, HAS_RISK_FACTOR≠확진 근거(과거력≠활성), CAN_EXPLAIN≠유일 원인, BROAD→EXACT 승격 금지, IS_A 계층 추론≠임상 인과, 상위 표현→하위 개념 자동 유도 금지, 공유 소견≠구별 근거.
확장: NOT_INFORMATIVE_FOR(01B NOT_INFORMATIVE), MUST_NOT_MAP_TO(01B ONTOLOGY_CONSTRAINT). 환자층: HAS_ENCOUNTER·HAS_OBSERVATION·INSTANCE_OF·HAS_HYPOTHESIS·HAS_CONFIRMED_DIAGNOSIS.

## 3. 단언(KnowledgeAssertion) 필드 — 출처·적용 조건 구조
필수(검증기 A): relation_id, subject_id, predicate, object_id, source_id, source_version, source_location, evidence_type, applicability_conditions, population_scope, clinical_context, limitations, validation_status, permitted_use, created_at, updated_at.
추가: required_conditions(구조화 적용 조건 개념 — 모두 확인돼야 사용), result_polarity, qualifiers(출처 정량값만), source_refs(원 인용 전부·위치·확인 수준), certainty, semantic_tags(01B V1_TABLE 유래 판단 의미), legacy(01B 원본 보존), conflict_group(충돌 보존, 덮어쓰기 금지).
사용 상태: ACTIVE_FOR_REASONING / REFERENCE_ONLY / UNVALIDATED / PROHIBITED_FOR_REASONING / DEPRECATED. 판정 어댑터는 ACTIVE 만 사용.
근거 수준이 다른 출처는 합산하지 않음(점수·확률 필드 없음). 같은 삼중항 다른 근거(R020·R072)는 둘 다 보존 → Q11 이 중복으로 보고.

## 4. 기술 비교와 선택
| 기술 | 계층 | 형식 검증 | 출처·시간 | 환자 그래프 | Python 연결 | 서버 | 복잡도 | 판단 |
|---|---|---|---|---|---|---|---|---|
| YAML(데이터 모듈) | 표현만 | 없음 | 자유 | — | 쉬움 | 없음 | 낮음 | **채택**(모듈 저장 형식) |
| dataclass(frozen) | 코드 | 선언+검증기 | 필드 | 뷰 | 원생 | 없음 | 낮음 | **채택**(내부 스키마) |
| Pydantic 2.13(설치됨) | — | 타입 검사 | 필드 | — | 쉬움 | 없음 | 중 | 미채택(검증기 A 로 충분, 의존 추가 불필요) |
| SQLite | 색인 | 제약 일부 | 열 | 가능 | 표준 | 없음 | 중 | 보류(30만 개념까지 RAM 0.5GB — 필요성 낮음, 부분 로딩 필요 시 후보) |
| RDF/Turtle | 표현 | 없음 | 재현(reification) | 가능 | rdflib 미설치 | 없음 | 중 | **내보내기만**(`export_rdf.py`, 추론 없음) |
| OWL+추론기 | 공리 추론 | DL | 약함 | 부적합 | owlready2 등 필요 | 없음/JVM | 높음 | 미채택 — 필요한 추론이 IS_A 전이 폐포뿐 |
| SHACL | — | 형상 검증 | — | — | pyshacl 필요 | 없음 | 중 | 미채택(같은 제약을 검증기 A~G 로 구현) |
| Neo4j | 탐색 | 없음 | 속성 | 가능 | 드라이버 | **서버** | 높음 | 금지(지시) |

## 5. 알고리즘 요약(입력·자료구조·단계·복잡도·실패 조건)
- 저장소: dict 색인(by_subject/by_object/by_relation/code_str_index/parents/children), 삽입 O(1), 단언 m·개념 n 공간 O(n+m). 버전 = 정규화 JSON SHA-256(삽입 순서 무관), O(n+m).
- 계층 질의 Q1/Q2: BFS, 사용 상태·출처 필터, O(방문 부분그래프 V+E). 순환은 방문 집합으로 종료, 검증기 B 가 순환을 오류로 보고.
- 01B 어댑터: 단언 정렬 O(m log m) 후 술어별 규칙 변환(관계 id 하드코딩 없음). 실패: legacy id 없는 ACTIVE 01B 관계 → trace_only(조용한 판정 사용 없음).
- 환자 KG: 근거 n·계층 깊이 d → O(n log n + n·d) + 현재 구현은 version_hash O(n_store+m_store) 1회(병목, SCALABILITY.md).
- 검증기: A·D O(m), B 순환 DFS O(V+E), C O(m·k), E O(n), F O(측정 수).

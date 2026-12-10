# 산출물 1 — 기존 온톨로지·지식 구현 감사 (EXP-DO-02B PHASE B1)

판정: **기존 구현 수준 = '관계형 지식 목록(YAML) + 용어 사전/개념 계층 일부'. 범용 온톨로지·형식 온톨로지·환자별 임상 KG 는 없었음.**

## 수준 구분(사양: 용어 사전 → 분류 체계 → 개념 계층 → 관계형 KG → 형식 온톨로지 → 추론 가능 온톨로지 → 환자별 임상 KG)

| 기존 자산(읽기만) | 내용 | 도달 수준 | 없는 것 |
|---|---|---|---|
| 01B `knowledge/relations.yaml`(46관계, FREEZE) | COPD 보유/악화·PE 관계, 출처·확인 수준·적용 조건·사용 범위 | 관계형 지식 목록(질병 2개 전용) | 공통 개념 스키마, 관계 유형 제약(시작/도착 유형), 질병 계층, 표준 코드 연결(HPO 만 일부), 일반 vs 환자 분리 |
| 01B `knowledge_loader.py` | relations.yaml → 01B 내부 Relation, V1_TABLE(사람 검토 변환표 7행) | 변환기(01B 전용 술어 8종) | 새 질병 추가 시 코드 수정 필요(STATE_OBJECTS·DISEASE_OBJECTS 하드코딩) |
| 01A `asof_adapter.CONCEPTS` | 25개 입력 개념, 일부 HPO 코드 | 용어 사전 | 계층·관계 |
| `exp01b_graph_engine/graph_engine.py` MedGraph | 노드 7종·간선 10종, 유형 호환 검사, IS_A(하위⇒상위 유도), 출처 필수 | 관계형 KG(소형) + 유형 제약 | 출처·버전·적용 조건 구조, 질병 상태 축, 사용 허용 상태 |
| `knowledge_real_kg.py` | DisMech·HPO 로 실제 그래프 생성, 인용 검증 | 관계형 KG(DisMech 표현형) | 표준 코드 다체계, 출처 간 충돌 관리 |
| `main_ai/common/evidence_graph.py` | Status 5상태·PatientGraph(append-only, as_of view) | 환자 관측 저장 | 환자 KG ↔ 일반 개념 연결 구조 |
| `medmap_final_demo` events/replay | EventStore(추가 전용, 시각 3종) | 환자 이벤트 저장 | 개념 매핑 |
| 설계 문서 `disease-knowledge`(design/disease-knowledge-layer) | 49질환 fact 스키마(출처 인용+사람 검수), 구현 0, D1 보류 | 설계만 | 구현 |
| `symptom-ontology` step28 | HPO+SNOMED 색인(sqlite, LOCAL_ONLY), 한국어 증상 → 개념 검색 | 용어 사전 + 계층 검색 | 질병 지식·관계 |

결론: "YAML 관계 존재 ≠ 범용 온톨로지 완성"(사양) — 01B 의 46관계는 출처 감사가 된 **지식 내용**이고, 이를 담는 **범용 구조**는 이번 02B 에서 새로 구현했다(아래 IMPLEMENTATION_LEVEL.md).
재사용: EvidenceRecord·PatientRecord(graph_engine), AsOfInput/AsOfItem(01A), M3 coexistence_audit·M4 PCT(01B) — 모두 import 만, 수정 없음.

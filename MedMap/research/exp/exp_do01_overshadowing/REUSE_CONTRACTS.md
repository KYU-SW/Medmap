# EXP-DO-01A 재사용 대상 입출력 계약 (2026-11-23, 코드 직접 확인)

기존 파일은 모두 읽기 전용으로 import 했다. 수정한 기존 파일은 없다.

| 대상 | 위치 | 입력 | 출력 | 이번 사용 |
|---|---|---|---|---|
| `Status` 5상태 | `exp/main_ai/common/evidence_graph.py` | — | POSITIVE / NEGATIVE / UNCERTAIN / NOT_TESTED / NOT_RECORDED | 어댑터 6상태 → 5상태 변환 대상 |
| `PatientGraph.view(as_of)` | 같은 파일 | 관측 목록 | `recorded_at <= as_of` 최신 관측(노드별) | `PatientRecord` 경유 |
| `EvidenceRecord` | `exp01b_graph_engine/graph_engine.py:151` | node_id, status, source_id, observed_at, recorded_at, source_type, value, provenance, evidence_id, unit, supersedes | 불변 레코드 | 기준선 A 입력 |
| `PatientRecord` | 같은 파일:158 | EvidenceRecord(ID 고유·source_id 필수·정정은 같은 노드·이후 시각) | `view(as_of)` | 기준선 A 입력 |
| `infer(g, pr, as_of)` | 같은 파일:517 | MedGraph, PatientRecord, 시각(float) | `Inference`(모든 질환 `DiseaseEval`: 경로 상태 SUPPORTS/NEGATED/UNKNOWN/…, 지지 묶음, 그래프 밖 양성) | 기준선 A |
| `assess_working_dx(g, inf, pr, wd)` | 같은 파일:620 | 현재 진단 노드 ID | `WDAssessment`: supporting / unexplained(WD_PATH_NOT_SATISFIED·EXPLAINED_BY_OTHER·NARROWER_CONCEPT_LINKED·UNEXPLAINED_IN_GRAPH) / conflicting / undetermined / review_candidates / tests_available. 확률 없음, 근거 1회 계산 | 기준선 A 신호 = `DX:PE ∈ review_candidates` |
| `Event`·`EventStore`·`make_event` | `medmap_final_demo/medmap_demo/events.py` | patient_id, feed_id, event_id, lineage_id, kind(LAB/IMAGING/NOTE/VITAL/ECG), item, status(ORDERED/PENDING/AVAILABLE/CORRECTED/CANCELLED/INVALID), recorded_at(필수, 시간대 필수), observed_at, available_at, content(결과 상태 필수), source, prev_version_id, hypothesis_ids | 추가 전용 저장, 거부 사유 로그 | 어댑터 시간 계층 |
| `replay(store, case, as_of)` | `medmap_final_demo/medmap_demo/replay.py:204` | 저장소, `Case(patient_id, feed_ids, hypothesis_id, text)`, 시각 | 계보별 `Item`: USABLE / HELD(대기·미가용·시각 모름·출처 모름·충돌) / EXCLUDED(취소·무효·중복·다른 환자·가설 미연결) | 어댑터 6상태 판정의 기반. 가설 연결 필터는 중립 태그 `H_ASOF_ALL` 로 우회(진단 가설 아님) |
| EXP-03 시간 정책 P-AVAIL | `exp03_reassessment/PROTOCOL.md:22` | — | 시점 T 사용 = available_at 존재 + ≤ T. 판독 available = storetime | 어댑터·로더 규칙 |
| EXP-03 BASELINE-E 매핑 | 같은 파일:62 | — | observed = 검사 시각, recorded = 이용 가능 시각 | `to_patient_record` |
| `HypothesisSpec` | `hybrid_reassessment_v5_2a/hybrid52/hypotheses.py` | 개념 ID(지원 개념만: `DX:Pulmonary embolism`, `DX:Pericarditis` 등), 출처(PHYSICIAN_WORKING_DIAGNOSIS / PHYSICIAN_ADDITIONAL_HYPOTHESIS / AI_CANDIDATE_UNCONFIRMED / RECORD_HISTORY) | 미지원 개념은 `ValueError` | 기준선 B |
| `shadow_reasoner.evaluate(pg, as_of)` | `hybrid_reassessment_v5_2b_research/hybrid5b/shadow_reasoner.py:80` | `PatientGraph522`(에피소드·가설·문서 원문) | 관계별 판단(SUPPORT/WEAKEN/INSUFFICIENT_EVIDENCE/NO_DIRECTION/NOT_APPLICABLE …) | 기준선 B_PROBE |
| `legacy_adapter.evaluate(pg, as_of)` | 같은 폴더 `legacy_adapter.py` | 같음 | v4 판단·보류 | 기준선 B_PROBE |
| DisMech 간선화 | `exp01b_graph_engine/knowledge_real_kg.py` (`evidence_class`, `_ev_summary`, `load_hpo`, `DISMECH_DIR`) | DisMech YAML | 근거 등급 문자열 | `knowledge_pe_copd.py` |

## 코드로 확인된 구조적 사실 (합성 입력, 2026-11-23)

1. 하이브리드 B 는 `DX:COPD exacerbation` 을 가설로 등록하지 못한다(`ValueError: 지원하지 않는 개념`). 현재 진단이 COPD 악화뿐이면 PE 판단 경로가 없다.
2. PE 가설을 등록해도 시점 T 이전 정보로는 SUPPORT 가 나오지 않는다.
   - D-dimer 상승 문장 → Shadow `NO_DIRECTION:NOT_DIRECTIONAL`, Legacy `NO_CLEAR_EFFECT`
   - D-dimer 정상 문장 → 검사 전 확률이 없으면 `INSUFFICIENT_EVIDENCE`
   - 구조화 값 문자열(`DDIMER|value=…`)은 해석되지 않고 보류(abstained)된다
   - B 는 'PE 를 떠올리게 하는' 규칙이 아니라 '이미 세운 PE 가설을 평가하는' 규칙이다.
3. DisMech COPD 항목에는 급성 악화 하위 항목·검사·감별 목록이 없다. 그래프의 `DX:COPD` 는 보유와 악화를 구별하지 못한다.
4. DisMech 에서 호흡곤란(HP:0002094)·저산소(HP:0012418)는 PE 와 COPD 를 함께 SUGGESTS 한다. 빈맥·빈호흡·객혈·실신은 PE 만 SUGGESTS 한다. 일반 흉통(HP:0100749)은 두 질환 어디에도 간선이 없다(PE 쪽은 HP:0033771 흉막성 흉통). HPO IS_A 는 이 그래프에 넣지 않았다.
   - 따라서 A 는 '호흡곤란 + 저산소'만 있는 PE 사례에서 무신호다. 합성 테스트에서 F1 메커니즘이 확인됐다.
   - 빈맥·빈호흡이 있으면 COPD 악화 사례에도 신호가 난다. F5 위험은 가설이며, 실데이터에서 측정해야 한다.

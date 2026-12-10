# 사양 §7 환자 KG 관계 후보 ↔ 02B 41관계 대조표 (중복 생성·의미 변경 금지)

원칙: 02B 관계로 의미가 맞으면 재사용, 시각 리터럴로 계산 가능하면 저장하지 않음, 그래도 없으면 03A 환자 판단층 확장(02B schema.py 수정 없음,
`md03a/patient_graph.ASSESSMENT_PREDICATES`). 확장 관계 이름이 02B 관계와 겹치지 않음은 테스트로 확인.

| 사양 후보 | 처리 | 02B 대응·근거 |
|---|---|---|
| HAS_DIAGNOSIS | 재사용 | HAS_CONFIRMED_DIAGNOSIS(시점 이전 확진 기록) / HAS_HYPOTHESIS(잠정 가설) — 의미가 둘로 나뉘어 있어 하나로 합치지 않음 |
| HAS_FINDING / HAS_SYMPTOM / HAS_TEST_RESULT | 재사용 | HAS_OBSERVATION + INSTANCE_OF(개념 종류가 Symptom·Sign·TestResult 를 구분) — 종류별 관계를 새로 만들면 중복 |
| TAKES_MEDICATION | 재사용(한계) | HAS_OBSERVATION + INSTANCE_OF(Medication). 복용 기간·시작 시각 의미는 계약에 없음(CONTRACT_CHANGES 03A-3) |
| SUPPORTS / CONTRADICTS | 일반층 재사용 + 환자층 확장 | 일반 지식: SUPPORTS_HYPOTHESIS / WEAKENS_HYPOTHESIS / DISCRIMINATING_FOR_REVIEW(단언 그대로). 환자층: EvidenceAttribution 노드(역할 속성) + **HAS_ATTRIBUTION**, **USES_KNOWLEDGE**(확장) — 02B 의 SUPPORTS_HYPOTHESIS 는 정의역이 일반 개념이라 환자 관측에 쓰면 의미 변경 |
| RELATED_TO | 만들지 않음 | ASSOCIATED_WITH(일반층) 로 충분. 환자층에서 근거 없는 '관련' 간선은 만들지 않음 |
| DERIVED_FROM | 재사용 | 02B DERIVED_FROM(귀속 → 관측, 후조합·측정 파생) |
| TEMPORALLY_BEFORE | 저장하지 않음(계산) | 02B OBSERVED_AT·AVAILABLE_AT 리터럴로 시간순 재구성(IntegratedKG.timeline). 간선으로 저장하면 n² 중복 |
| APPLIES_TO / NOT_APPLICABLE_TO | 속성으로 표현 | EvidenceAttribution.patient_applicable(True/False) + 사유·미충족 조건, 일반층 HAS_APPLICABILITY_CONDITION·required_conditions 재사용 |
| COEXISTS_WITH | 확장(의미 다름) | **CO_RETAINED_WITH**: '두 판단이 동시에 유지됨'(환자 사실) — 02B COEXISTENCE_PLAUSIBLE(일반 지식: 공존 가능)과 혼동하지 않도록 이름을 다르게 함. 공존 확정 아님 |
| (판단 노드 연결) | 확장 | **HAS_ASSESSMENT**(방문 → DiagnosticAssessment), **ASSESSES**(판단 → 질병 개념). 02B HAS_HYPOTHESIS('잠정 가설')·INSTANCE_OF('그 질병의 사례')와 의미가 달라 재사용하면 의미 변경 |

확장 5개 모두 환자층 전용, 판단층 간선 목록(assessment_edges)에만 있고 02B PatientKG.edges·일반 저장소에는 들어가지 않는다.
각 간선 속성: meaning, source(환자 원천 + 지식 단언 출처), time, confidence(단언 certainty 원문, 없으면 None), patient_applicable, module_version.
노드 유형은 02B 기존 DiagnosticAssessment·EvidenceAttribution 만 사용(새 개념 종류 없음).

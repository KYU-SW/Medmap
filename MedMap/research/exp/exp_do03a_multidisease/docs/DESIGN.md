# EXP-DO-03A 설계 — 질병별 독립 CDSS 병렬 실행 + 환자별 시간 KG 통합 (연구용 구조, 임상 성능 주장 없음)

## 1. 흐름
```
ClinicalEvidence(계약) ─▶ 02B build_patient_kg(시점 T 고정 KG, 재사용)
        ─▶ 질병 모듈 k개 각각 engine.evaluate(같은 KG, 서로 결과를 보지 않음)  → DiseaseAssessment(§6) × k
        ─▶ M1 합집합 / M2 비배타 경로 처분 / M3 판단층 KG + 근거 분류 + 충돌 기록 + 경고 묶음
        ─▶ 의사용 출력: 질병별 처분·근거·출처·미확인 항목·경고(확률·점수 없음)
```
코드: `md03a/` (core·module_loader·engine·evidence_fusion·integration·patient_graph·conflict_resolution·alert_management·baselines_m0·guards).
사양 §15 의 ontology·patient_graph 는 02B 를 재사용하므로 별도 폴더를 만들지 않았다(중복 생성 금지).

## 2. 질병 모듈 = 데이터 파일 (엔진 공통)
`disease_modules/<id>.yaml`: module_id, disease_concept, version, relation_ids(01B 관계 id 참조), from_02b_modules(02B 모듈 단언 참조),
exclusion_rules(검증된 배제 규칙 — 현재 모두 빈 목록), state_activation(상태 활성 조건 + 근거 문장).
- COPD·PE 의 relation_ids 는 relations.yaml `disease` 필드의 **기계적 분할**(tools/split_modules.py, 테스트로 일치 확인). 공유 관계 8개(R020~R024·R062·R072·R073)는 두 모듈이 id 로 함께 참조(내용 복제 없음).
- COPD 상태 활성: COPD_PRESENT ← 진단 기록(R001 적용 조건·01B ChronicContext.present), COPD_EXACERBATION ← 가설(R010 적용 조건·ChronicContext.exacerbation_origin). 새 규칙 아님.
- 모듈 단위 버전: 파일 SHA + 선택 단언 정규 JSON 해시(knowledge_hash) — 다른 모듈·저장소 전체 변경과 무관.

## 3. 공통 엔진 (engine.evaluate)
- 규칙 역할은 02B 술어 선언(reasoning_use)과 '대상이 모듈 질병·상태인가'로만 결정(관계 id·질병 이름 하드코딩 없음 — 정적 테스트).
  | 술어(대상 = 모듈 질병/상태) | 역할 | 상태 판정 사용 |
  |---|---|---|
  | DISCRIMINATING_FOR_REVIEW | DISCRIMINATING_CUE | 예(지지 묶음) |
  | SUPPORTS_HYPOTHESIS | SUPPORTS_HYPOTHESIS | 예 |
  | WEAKENS_HYPOTHESIS(구조화 적용 조건 필수) | WEAKENS_HYPOTHESIS | 예(약화) |
  | SHARED_NONSPECIFIC | NONSPECIFIC_SHARED | 아니오(표시만) |
  | NOT_INFORMATIVE_FOR | NOT_INFORMATIVE | 아니오 |
  | HAS_RISK_FACTOR | RISK_CONTEXT | 아니오(맥락) |
  | CAN_EXPLAIN(활성 상태만) | EXPLAINED_BY_STATE | 아니오(설명 범위 — 판정 규칙 존재 여부에는 셈) |
  | 진단 기록(질병·하위·상태 개념) | DIAGNOSIS_RECORD | 예(추론 아님) |
- 사용 허용: ACTIVE_FOR_REASONING·비합성만. REFERENCE_ONLY·PROHIBITED·UNVALIDATED·합성은 inactive_rules 에 사유와 함께 기록.
- 적용 조건(required_conditions) 은 모두 PRESENT 일 때만 사용, 아니면 INACTIVE(APPLICABILITY_UNMET) + unknown_evidence.
- 환자 상태: PRESENT / ABSENT / CONFLICT / UNKNOWN(NOT_IN_RECORD·NOT_MENTIONED·UNCERTAIN·TEST_NOT_PERFORMED·TEST_RESULT_PENDING·HISTORICAL_NOT_CURRENT).
  확인 음성 단서는 decision_path 에 '배제 근거로 쓰지 않음'으로만 남는다.
- 상태 결정 순서: CONFLICT(기록 충돌 또는 지지+약화/배제) > SUPPORTED(독립 묶음 ≥1) > EXCLUDED(선언된 검증 배제 규칙 발동만) > WEAKENED >
  UNKNOWN·executable=False(판정 지식 없음) > NOT_APPLICABLE(판정 규칙 모두 전제 미충족) > UNKNOWN(미확인 근거 목록).
- 비배타적 결정 경로(알고리즘 B): decision_path 에 규칙마다 경로 1개 — active, satisfied(만족 조건), unconfirmed(미확인 조건),
  discriminating_power(02B 술어 의미 문장), evidence_quality(evidence_type·certainty). **깊이·점수 없음**, 한 경로가 다른 경로를 지우지 않음.
- 독립 근거 묶음: graph_engine.eval_disease union-find 재사용(같은 레코드 키·DEPENDS_ON·같은 개념 다문서 = 1 노드). 같은 문서의 다른 소견은 묶지 않음.

## 4. 통합 (M1·M2·M3) — 같은 모듈 결과, 통합 방식만 다름
- M1: 표시 = SUPPORTED·CONFLICT, 경고 = 규칙 발동 × 관측마다(RAW_PER_FIRING), 근거 합집합(공유 근거 반복).
- M2: 처분 RETAINED / HELD_UNKNOWN / HELD_WEAKENED / NOT_APPLICABLE / NO_KNOWLEDGE / EXCLUDED_VERIFIED. 삭제는 EXCLUDED_VERIFIED 뿐. 경고 정책은 M1 과 같게 고정(변수 분리).
- M3: M2 처분 그대로 + 판단층 KG(patient_graph) + 근거 분류(§8-4: DISCRIMINATING_NOT_EXPLAINED / DISCRIMINATING_ALSO_EXPLAINABLE / DISCRIMINATING_CONFLICT_RECORDED /
  NONSPECIFIC_EXPLAINED_BY_EXISTING / NONSPECIFIC_WITHIN_OWN_SCOPE / NONSPECIFIC_UNEXPLAINED / NOT_INFORMATIVE / RISK_CONTEXT / WEAKENING / DIAGNOSIS_RECORD /
  EXPLAINED_BY_EXISTING_ONLY) + 충돌 기록 + 경고 GROUPED + 01B 잔여 분류 교차 확인(COPD·PE 모듈이 있을 때).

## 5. 경고 (§8, alert_management.py) — 확률 없이 출처 관계 + 판단 상태로만
| 조건 | GROUPED 경고 |
|---|---|
| SUPPORTED + 검토 단서 묶음 | REVIEW_RECOMMENDED 1건/질병(묶음·관측·위험요인 맥락 포함) |
| CONFLICT | REVIEW_RECOMMENDED 1건/질병(PHYSICIAN_REVIEW, 자동 해결 없음) |
| SUPPORTED(진단 기록만) | INFORMATION 1건/질병(설명 범위 소견 포함 — 공유 소견은 여기 한 번만) |
| UNKNOWN(판정 지식 있음) | DEFERRED 1건/질병(미확인 근거·위험요인 — 후보 유지, 경고 보류) |
| WEAKENED | INFORMATION 1건/질병(배제 아님) |
| 판정 지식 없음 / NOT_APPLICABLE | 경고 없음(처분에만 표시) |
| URGENT_REVIEW | 부여 안 함 — 출처 있는 긴급도 기준 없음 |
경고 감소는 '질병 판단 단위 1건' 설계에서 오는 구조적 결과다(효과 주장 아님).

## 6. 환자 판단층 KG (patient_graph.py)
02B PatientKG 를 바꾸지 않고 DiagnosticAssessment·EvidenceAttribution 노드와 확장 관계 5개(RELATION_CROSSWALK.md)를 따로 둔다.
귀속마다 환자 원천(source_id·source_type)·지식 단언 출처·시각·certainty·적용 여부·모듈 버전. 비적용 규칙도 patient_applicable=False 귀속으로 남김.
timeline = (available_at, obs_id) 정렬, 시점 이후 근거는 excluded(02B 시간 관문 결과 그대로). validate_integrated 가 정의역·치역·속성·환자 혼입 검사.

## 7. 충돌 (conflict_resolution.py)
RECORD_CONFLICT(같은 개념 PRESENT·ABSENT) / SUPPORT_VS_WEAKEN / KNOWLEDGE_CONFLICT(단언 conflict_group) / RULE_APPLICABILITY(비적용 — 삭제 아님).
모두 auto_resolved=False. 지침 간 우선순위 비교(출처·범위·최신성·구체성)는 비교 기준 출처가 없어 구현하지 않음.

## 8. M4 베이지안 — docs/M4_BAYES_DESIGN.md (구조·필요 변수만, 구현 없음)

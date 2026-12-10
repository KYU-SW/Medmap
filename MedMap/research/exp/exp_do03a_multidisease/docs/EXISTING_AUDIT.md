# EXP-DO-03A 사전 조사 — 기존 구현 감사 (사양 §4·§13, 2026-11-24)

방법: 코드 직접 읽기(grep + 해당 함수 확인). 실데이터 열람 없음. 확인 수준: [코드] 직접 확인 / [문서] 기존 문서 / [확인 필요].

## 1. 질병별 독립 실행이 이미 구현돼 있는가 — **없음** [코드]
- `grep "질병별 독립|disease_module|DiseaseModule|per_disease|DiseaseCDSS"` (exp/ 전체, 03A 제외): 독립 질병 CDSS 실행기 없음. 걸린 파일은 step15 질병 프로필(다른 의미)·02B 모듈 테스트뿐.
- 01B `coexistence_audit.audit` 은 **COPD(만성) × alt(PE) 쌍 전용** 감사다: `ChronicContext.__post_init__` 이 `disease != "COPD"` 이면 ContractError, COPD 보유가 없으면 `NOT_APPLICABLE(NO_CHRONIC_DISEASE_PRESENT)` → PE 단독 환자는 평가하지 않는다.
- 01A `assess_working_dx` 는 '현재 진단 1개'를 기준으로 나머지를 검토 후보로 올리는 구조(질병별 독립 결과·근거 분리 출력 없음).
- 제품 `DiagnosisEngine` 은 DDXPlus 49 클래스 단일 분류기(상호배타 확률) — 질병별 독립 실행 아님.
- 02B 는 '질병 모듈'을 **지식 데이터(개념·단언)** 단위로만 가진다(modules/*.yaml). 질병별 판정 실행기는 없다.

## 2. 그대로 재사용한 기능 [코드]
| 기능 | 위치 | 03A 사용처 |
|---|---|---|
| 공통 계약 ClinicalEvidence | exp_do02_common/contract.py | 시나리오 입력 형식(수정 없음) |
| 스키마 57 개념 종류·41 관계 선언(reasoning_use) | 02B ontology/schema.py | 엔진 규칙 역할 결정(관계 id 하드코딩 대신) |
| 01B 46관계 → 단언 마이그레이션(FREEZE SHA 확인) | 02B migrate_relations.py | 질병 모듈의 지식 본문 |
| OntologyStore(by_relation·out·inc·copy·version_hash) | 02B store.py | 모듈 지식 선택 |
| 환자 KG 생성(시간 관문·매핑 결정·후조합·중복 묶음·모순·계층 유도·가설·확진·측정) | 02B patient_kg.build_patient_kg | 환자 KG(새로 만들지 않음) |
| 매핑 결정(EXACT 만 추론, MUST_NOT_MAP_TO) | 02B codes.evidence_mapping_decision | (build_patient_kg 경유) |
| 검증기 A~G | 02B validators.run_all | 지표 D2 |
| M3 입력 어댑터 to_m3_inputs, 지식 어댑터 | 02B patient_kg / m3m4_adapter.legacy_of | M0b·01B 교차 확인 |
| union-find 독립 근거 묶음 | graph_engine.eval_disease (01B independent_groups 방식) | evidence_fusion.group_items |
| 잔여 근거 6분류·보류 규칙 | 01B coexistence_audit.audit | M0b, M3 교차 확인(residual_01b) |
| 설명 부족 분석 | graph_engine.assess_working_dx (01A baseline_a) | M0a |
| PCT 최소 덮개 | 01B baseline_m1.baseline_m4_pct | M0c |
| as-of 입력·가설 출처 | 01A asof_adapter(AsOfInput·Hypothesis) | M0a 입력 |
| 실데이터 차단 가드 | 02A data_guard + 02B data_guard | md03a/guards.py(파일 경로 로드), 테스트·실행기 |

## 3. 온톨로지 기구현 [코드]
- 02B: 개념 종류 — **문서(SCHEMA.md §1)는 '55종 + 확장 2종 = 57'이지만 코드 `schema.ALL_TYPES` 는 55개(확장 2종 AssessmentInstrument·Gene 포함)**. 문서·코드 불일치(02B 담당 확인 필요, 03A 는 수정하지 않음). 관계 41(사양 34 + 확장 7: NOT_INFORMATIVE_FOR, MUST_NOT_MAP_TO, HAS_ENCOUNTER, HAS_OBSERVATION, INSTANCE_OF, HAS_HYPOTHESIS, HAS_CONFIRMED_DIAGNOSIS).
- 환자층 유형 DiagnosticAssessment·EvidenceAttribution 은 **선언만 있고 생성기는 없다** → 03A 가 이 기존 유형으로 판단층을 만든다(새 개념 종류 없음).
- 사양 §7 관계 후보 13개 대조: docs/RELATION_CROSSWALK.md (02B 재사용·속성 표현 8, 계산 대체 1(TEMPORALLY_BEFORE), 미생성 1(RELATED_TO), 03A 환자층 확장 5).

## 4. 새로 개발한 것 (03A)
- 질병 모듈 파일 형식(데이터) + 로더(module_loader), 공통 질병 CDSS 엔진(engine), §6 표준 출력(core),
  M1·M2·M3 통합기(integration), 환자 판단층 KG(patient_graph), 충돌 기록(conflict_resolution), 경고 관리(alert_management),
  근거 묶음 어댑터(evidence_fusion), M0 실행 어댑터(baselines_m0), 합성 시나리오·평가기·성능 측정, 실데이터 실행기 골격(BLOCKED).

## 5. 현재 입력·지식으로 실행 불가인 부분
| 부분 | 이유 | 처리 |
|---|---|---|
| COPD 신규 진단 판정 | 01B 지식에 COPD 를 '진단'하는 관계 없음(설명 범위 CAN_EXPLAIN 뿐) | COPD 는 진단 기록(DIAGNOSIS_RECORD) 있을 때만 SUPPORTED, 없으면 NOT_APPLICABLE |
| 폐암·CKD·철결핍 빈혈 판정 | 02B 모듈에 진단 방향 관계 없음(계층·합성 스키마만, 합성은 UNVALIDATED) | executable=False, NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE |
| EXCLUDED | 검증된 배제 규칙 0건(R050 은 WEAKENS — 약화 ≠ 배제) | 경로만 구현(픽스처로 시험), 실지식에서는 도달 불가 |
| URGENT_REVIEW | 출처 있는 긴급도 기준 없음 | 부여하지 않음(URGENT_CRITERIA_AVAILABLE=False) |
| 지침 간 충돌의 자동 해결(출처·범위·최신성·구체성 비교) | 비교 기준 출처 없음 | PHYSICIAN_REVIEW 로 기록만 |
| M4 베이지안 | 출처 있는 확률 매개변수 0건(01B NOISY_OR_SWEEP_DEMO: 확률 출처 없음) | docs/M4_BAYES_DESIGN.md 구조·필요 변수만 |
| 실데이터 실험 | 03A 실데이터 실행 승인 없음 | BLOCKED, 골격 governance/realdata_runner.py |
| 제품 DiagnosisEngine 을 M0 로 | 입력 공간(DDXPlus 문항)·출력(상호배타 확률) 불일치, 03A 개념→E_xx 매핑 없음 | docs/M0_DEFINITION.md |

## 6. 기존 알고리즘과 차이가 날 수 있는 부분(가설 → 결과는 RESULTS_SYNTHETIC.md)
1. COPD 기록 없는 PE 사례: 01B M3 는 NOT_APPLICABLE, 03A PE 모듈은 독립 평가.
2. 공유 소견만 있는 사례: 01A A 는 '지지 묶음 수 비교'로 PE 를 검토 후보로 올릴 수 있음(구별 정보 없음), 03A 는 PE 를 HELD_UNKNOWN(보류)로 유지하고 DEFERRED.
3. 충돌 기록: 01B 는 모순 → INDETERMINATE(정보 부족 HOLD), 03A 는 CONFLICT(의료진 검토, 유지).
4. 경고: 단순 합집합은 공유 근거가 모듈마다 경고로 반복됨.

## 7. 사양 §4 구분(COPD + PE)
| 구분 | 내용 |
|---|---|
| (1) 기존 질병별 지식·규칙 | 01B relations.yaml 46관계(COPD 19 참조, PE 35 참조, 공유 8) — 02B 단언으로 마이그레이션됨 |
| (2) 재사용 엔진 기능 | 위 §2 표 |
| (3) 이번에 새로 쓴 모듈 | disease_modules/copd.yaml·pe.yaml(관계 id 참조 + 상태 활성 조건), extra/*.yaml 3개 — 의학 내용 없음 |
| (4) 지식 없어 실행 불가 | 위 §5 표 |

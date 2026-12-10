# 질병 지식 모듈 형식 v2(BASE-03) — 모든 질환 공통

신장질환 전용이 아니다. 신기능 영역은 이 형식의 첫 적용이다. 새 온톨로지·새 추론 엔진 없음 — 기존 구성 요소를 그대로 쓰고, 없는 기능만 최소 확장했다.

## 1. 재사용한 기존 구조(조사 결과)
| 구성 | 기존 위치 | v2 에서 쓰는 방식 |
|---|---|---|
| 규칙 표현(STRICT·DEFEASIBLE·CONTEXT, premises·conditions·exceptions, 3값+충돌) | `exp_do04_patient_kg_reasoning/md04/model.py`·`activation.py` | 실행 규칙 그대로(`rules:`) |
| 지식 검증(출처 id·위치, review_status, relation_type) | `exp_do04a_knowledge_extension/md04a/loader.py` `_validate_rule`·`_to_rule`·`action_constraints` | 그대로 호출 + v2 검증 추가 |
| 기존 모듈 확장(원 규칙 유지, id 충돌 거부) | 04A `extend_03a` | 같은 방식(`extends:`)으로 ckd04a 확장 |
| 행동 온톨로지(INITIATE·CONTINUE·REVIEW·CONSIDER·ORDER_TEST·MONITOR …) | 04A `action_ontology.yaml` | 권고 결론 어휘 |
| 검사 해석 계층(THRESHOLD·LAB_REF·PERSISTENCE·K_OF_N) | 04A `md04a/labs.py`, 04B-FIX `labs_v3`, R2 `pipeline_r2` | eGFR 지속(K01)·임계(egfr_lt_30 등) 그대로 사용 |
| 시간 정책(가용·정정·철회, R2Record) | `exp_do04b_temporal_r2/mdr2/record_r2.py` | 판단 시점 유효 사건만 해석 |
| 개념 저장소 | 02B `ontology/store.load_module` | `renal_concepts_02b.yaml` 을 실행 시 추가(02B 파일 무수정) |
| 판단 엔진 | 04B-B0(`md04bfix.engine_fix.evaluate`) | 그대로(지식 묶음 K_B03) |
| 통합 계약·가설 객체 | BASE-02 R1EvidenceV2(ucontract)·WorkingDiagnosis | 그대로(결함 6건 수정) |

## 2. 기존 엔진이 지원하는 조건(확인)
| 조건 | 지원 | 근거 |
|---|---|---|
| 복합 조건(AND) | ○ | premises·conditions 결합(conj) |
| 선택 조건(OR) | ○(규칙 여러 개) | 같은 결론 규칙 A01·A02·A03 |
| 부정·적용 조건 | ○ | '-x' literal, conditions F → INACTIVE, U → PENDING |
| 예외(undercut) | ○ | exceptions T → 비적용(출처 필수) |
| 3값(미확인 ≠ 음성) | ○ | FactState UNKNOWN 사유 보존 |
| 충돌 | ○ | PRESENT·ABSENT 동시 → CONFLICT |
| 상호 배타 | 행동만(MUTEX) | 질병 간 배타 제약 없음 → AKI·CKD 공존 가능 |
| 수치 임계 | 해석 계층(THRESHOLD) | 04A labs |
| 지속 기간(≥3개월) | 해석 계층(PERSISTENCE) | 04A labs |
| **두 측정 사이 변화량·시간 창(48시간)** | **× → 최소 확장** | md04 규칙에 시간 연산 없음(mdtemp/timecond 머리말) |
| **기저치 대비 비율·7일 창** | **× → 최소 확장** | 같은 이유 |
| **체중당 시간당 소변량 지속** | **× → 최소 확장** | 같은 이유 |
→ 최소 확장 = `renal_interp.py`(04A labs 와 같은 자리·같은 출력 형식: 해석 literal 사건). 판단은 v2 규칙이 기존 엔진에서 한다.

## 3. v2 항목(필드)
모듈: `module_id`, `version`, `disease_concept`, `applicability`(적용 대상·예외), `status_axes`(존재·활동·중증도·확실성·원인 분리), `parameters`(해석 수치 — 값마다 출처, 연구자 선택은 B03-OPDEF 로 표시), `knowledge`, `rules`.
등록 지식 항목: `id`, `kind`, `relation`, `content`, `source{id, location, quote}`, `required_inputs`, `execution{status: EXECUTABLE|PARTIAL|REGISTERED_ONLY, rules, reason|note}`.
kind(요구 19종 대응): DEFINITION · CAUSE · RISK_FACTOR · SYMPTOM_SIGN · TEST_INTERPRETATION · DIAGNOSTIC_CRITERION · SUPPORTING_EVIDENCE · REFUTING_EVIDENCE · EXCLUSION_CONDITION · UNKNOWN_INFORMATION · DIFFERENTIAL · SUBTYPE · SEVERITY_STAGE · FOLLOWUP_QUESTION · FOLLOWUP_TEST · SAFETY · TEMPORAL_REASSESSMENT · APPLICABILITY(+ 출처는 모든 항목 필수).

## 4. 관계 구분(검증기가 강제)
| 구분 | 표현 | 강제 |
|---|---|---|
| 위험인자 ≠ 진단 근거 | RISK_FACTOR_NOT_DIAGNOSTIC → 결론 `risk:` 만 | 위험인자 규칙이 sup/cue/rec/state 결론이면 거부 |
| 질병 존재 ≠ 중증도 | STAGING_ONLY → 병기 규칙은 존재 상태(state:…_CRITERIA_MET·CKD_PRESENT)를 전제로 | 병기 규칙이 진단 지지 결론이면 거부 |
| 존재 ≠ 현재 활성 | status_axes, 보고 층 | AKI 는 '최근 7일 지표' 창 안에서만 평가 |
| 원인 ≠ 결과 | CAUSE_OF·CAUSE_EVALUATION → 평가 권고(do:CONSIDER)만 | 원인 확정 규칙 없음 |
| 검사 이상 ≠ 확진 | SINGLE_MEASUREMENT_NOT_CHRONIC, 해석 literal ≠ 질병 상태 | 단일 eGFR 저하 → 만성성 미입증 |
| 근거 부재 ≠ 반박 / 판단 불가 ≠ 배제 | ABSENCE_NOT_REFUTING; 해석 확장 UNCERTAIN; 보고 '배제 아님' | 미충족(ABSENT)은 관측 자료 기준일 뿐, weak:·EXCLUDED 결론 없음 |
| 의사 가설 ≠ 근거 | 전제에 hyp: 금지 | hyp 전제 + 진단 결론 규칙 거부 |
| 등록 ≠ 실행 | execution.status | 실행 아님은 사유 필수 |
| 정식 지침 ≠ 초안 | 출처 publication_status | 실행 규칙 출처가 초안·연구자 정의면 거부 |

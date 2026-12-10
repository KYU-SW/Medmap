# R1 계약 v2(do03a-r1-contract-2.0.0) vs 기존 공통 계약(do02-contract-0.1.0)

정본 코드: `r1/contract_r1.py`(R1 전용). 원본 `exp_do02_common/contract.py` 는 수정하지 않았다(SHA 는 FREEZE_R1.json 에 고정).

## 필드(사양 §5 22개 전부 지원)
| 필드 | 기존 계약 | R1 v2 | 필수 여부 |
|---|---|---|---|
| patient_key | 없음(02A provenance 우회) | 필드 | 공통 필수(로컬 전용, public_view 에서 제거) |
| encounter_key | 없음 | 필드 | 선택(없으면 None — 생성 금지) |
| evidence_id | 있음 | 그대로 | 공통 필수 |
| source_record_key | source_id(문서·행) | 필드(→ 기존 source_id) | 공통 필수 |
| clinical_event_key | 없음 | 필드(→ provenance.same_record_as, 03A 묶음 키) | 선택 |
| concept_id / concept_type / mapping_status / assertion_status | 있음 | 그대로(열거는 기존 것 재사용) | 공통 필수 |
| diagnosis_status | 없음(provenance 우회 제안 02B-3) | DiagnosisStatus 6값 | 질병 종류 필수 |
| disease_state | 없음 | DiseaseState 5값 | 질병 종류 필수 |
| observed_at / documented_at / available_at | 있음 | 그대로(None = 모름) | 선택(available_at 없으면 KG 시간 관문이 제외) |
| numeric_value / measurement_unit / measurement_method / reference_range | 없음 | 필드 | 선택 + 조건부(아래) |
| source_type | 있음 | 그대로 | 공통 필수 |
| source_version | 없음(ontology_version 만) | 필드 | 공통 필수 |
| provenance | 있음 | 그대로 + 어댑터가 'r1' 블록 추가 | 선택 |
| evidence_dependencies | 없음 | tuple(evidence_id) | 선택 |
| (추가) time_availability | 있음 | 그대로 | 공통 필수 |
| (추가) test_status | 없음 | TestStatus 8값 | 검사 절차 종류 필수, 결과·소견은 선택 |
| (추가) original_code / code_system | 없음 | 필드(함께 있어야 함) | 선택 |
| (추가) test_concept_id, result_interpretation, decision_time | 없음 | 필드 | 선택·조건부 |

## 조건부 규칙(validate) — 의미 보존
- 수치 → 단위 또는 UNIT_UNKNOWN(원천 범주 해석 'SOURCE_CATEGORY…' 만 예외). UNIT_UNKNOWN 인데 단위가 있으면 오류.
- NOT_PERFORMED / RESULT_PENDING / PERFORMED_NO_RESULT → 수치·해석 없음. INTERPRETED → 해석값 + (기준 범위 또는 방법 근거).
- DIAGNOSIS_RECORDED → mapping EXACT + PRESENT/HISTORICAL. EXACT_MAPPING_UNCONFIRMED → mapping ≠ EXACT. PHYSICIAN_SUSPECTED → UNCERTAIN.
  RULED_OUT_RECORDED → ABSENT. RELATED_SYMPTOM_ONLY 는 EXACT 질병 개념에 붙일 수 없음(표현형 ≠ 질병). 질병 상태·진단 상태를 비질병 개념에 붙이지 않음.
- 시간 필드는 tz-aware. 필수 누락 → ContractError(임의 채움 금지).

## 열거값
- DiagnosisStatus: DIAGNOSIS_RECORDED / PHYSICIAN_SUSPECTED / RESEARCH_HYPOTHESIS / RELATED_SYMPTOM_ONLY / EXACT_MAPPING_UNCONFIRMED / RULED_OUT_RECORDED(확장)
- DiseaseState: ACTIVE_DOCUMENTED / ACTIVITY_UNKNOWN / PAST_ONLY / RESOLVED_DOCUMENTED / NOT_STATED
- 사양 §5 질병 6구분 = `disease_category()`: DIAGNOSIS_RECORD / ACTIVITY_UNKNOWN / PHYSICIAN_SUSPECTED / RESEARCH_HYPOTHESIS / RELATED_SYMPTOM_ONLY / EXACT_MAPPING_UNCONFIRMED
- TestStatus(사양 §5 8구분): NOT_PERFORMED / PERFORMED_NO_RESULT / RESULT_PENDING / RESULT_AVAILABLE / INTERPRETATION_CONDITIONS_INSUFFICIENT / INTERPRETED / UNIT_UNKNOWN / REFERENCE_CRITERIA_UNKNOWN

## 양방향 어댑터
- `to_legacy(R1) → LegacyBundle(ClinicalEvidence, MeasurementInput|None, HypothesisInput|None)`
  - RESEARCH_HYPOTHESIS 는 환자 근거가 아니라 02B HypothesisInput(EXPERIMENTAL_ASSIGNED)로만.
  - R1 전용 필드 전부를 provenance['r1'] 에 보존. 02A 관례 키(patient_key, encounter_key), 03A 묶음 키(same_record_as = clinical_event_key) 도 채움.
  - diagnosis_status 기존 표기: DIAGNOSIS_RECORDED→'RECORDED'(청구 코드 기록을 'CONFIRMED' 로 확대하지 않음 → 02B ConfirmedDiagnosis 미생성),
    PHYSICIAN_SUSPECTED→'PROVISIONAL', RULED_OUT→'RULED_OUT', 관련 증상만·매핑 미확인→'MENTION'.
  - 검사 상태 → 02B 측정 상태: NOT_PERFORMED→NOT_PERFORMED, RESULT_PENDING·PERFORMED_NO_RESULT→PENDING, 나머지→RESULTED.
- `from_legacy(ClinicalEvidence, measurement, patient_key=…)`: 'r1' 블록이 있으면 그대로 복원(왕복 손실 0 — 테스트), 없으면 같은 의미 필드만 옮기고
  환자 키·진단 상태가 원천에 없으면 거부. 질병 근거의 매핑이 EXACT 가 아니면 EXACT_MAPPING_UNCONFIRMED 로만(결정론, 매핑 상태 그대로의 번역).

## 알려진 손실(Q9 지표로 실데이터에서 집계)
- 02B MeasurementInput.unit_concept_id 는 단위 개념 id → 원 단위 문자열은 02B 로 못 감(R1 provenance 에만).
- 02B 에 BNP 정상 범주 개념 없음 → '상승 ABSENT' → 02B to_m3_inputs 에서 INDETERMINATE(01A 직접 입력은 CONFIRMED_NEGATIVE).
- 01A 결과 대기(RESULT_PENDING) → 02B to_m3_inputs 에서 INDETERMINATE. 01A '기록 없음 = 미시행'(검사 부재 규칙)은 원천 행이 없어 근거를 만들지 않음(02B 사유 NOT_IN_RECORD).
- SBP·TEMP·TROPONIN·ECG_AF 는 02B 개념 없음 → UNMAPPED 로 보존(KG 밖).

# EXP-DO-03A-R1 PHASE 1 감사(사양 §4 7항) — 2026-11-24

근거 표기: [코드] 소스 판독, [테스트] R1 합성 테스트로 확인, [로컬 용어] knowledge/copd_terminology_ids.json(로컬 SNOMED·UMLS 에서 ID 로만 추출).
원본(02A·02B·03A·계약·01B)은 수정하지 않았다.

## (1) COPD 매핑 — 판정: 문제 확인(02A 표현형 ≠ 02B 질병, 전달 끊김) → R1 구조로 대체(02A 매핑은 그대로 둠)
- 02A `concepts.py`: COPD → `HP:0006510`(HPO 표현형 'Chronic pulmonary obstruction'), RELATED_MATCH, concept_type `Disease`. [코드]
- 02B `MM:COPD`: SNOMED 13645005 EXACT, NCIT C3199 EXACT, MONDO:0005002 EXACT(DisMech 인용, 원본 미보유 — 미검증), ICD10CM J44.9 RELATED. [코드]
- 02B `evidence_mapping_decision` 은 EXACT 만 추론 사용, `store.resolve` 는 EXACT 코드만 연결 → `HP:0006510` 근거는
  `CONCEPT_NOT_IN_ONTOLOGY:HP:0006510`, usable=False → 03A COPD 모듈에 진단 기록 없음, M0b `chronic.present=False`. [테스트 AuditCounts.test_02a_copd_phenotype_does_not_reach_02b_as_copd]
- 01A·01B 실데이터: COPD 는 코호트 자격(연구자 코드 목록 J44*·491.2x·496, 청구 코드)으로만 쓰였고 환자 진단 기록(원 코드·시점·출처)은 입력으로 전달되지 않았다
  (01B 는 `ChronicContext(present=True, present_evidence='cohort_eligibility…')` 로 고정). [코드]
- R1 조치: 일반 질병 개념(MM:COPD) / 환자 진단 기록(DiagnosisRecord) / 표준 매핑(로컬 표) / 진단 상태·시간을 분리(r1/copd_mapping.py). RELATED→EXACT 단순 변경 없음.
- 로컬 확인 결과(ID 만) [로컬 용어]:

| 원 코드 | 결과 | 근거(ID) |
|---|---|---|
| ICD-10-CM J44.9 | EXACT_SAME_CONCEPT | UMLS CUI CUI_REDACTED = SNOMED 13645005 의 CUI |
| ICD-10-CM J44.0 | SUBTYPE_LOCAL_ISA | CUI CUI_REDACTED → SNOMED 196001008 → IS_A 195951007 → IS_A 13645005 |
| ICD-10-CM J44.1 | SUBTYPE_LOCAL_ISA | CUI CUI_REDACTED → SNOMED 195951007 → IS_A 13645005 |
| ICD-10-CM J44.8 / J44.81 / J44.89 | UNVERIFIED | SNOMED 연결 없음 또는 13645005 로 가는 IS_A 경로 없음(40100001, 185086009) |
| ICD-9-CM 491.2 / 491.20 / 491.21 / 491.22 / 496 | UNVERIFIED | CUI 가 COPD CUI 와 다르고 SNOMED 연결 없음 또는 경로 없음(185086009, 293241000119100) |
| (보조) SNOMED INT ICD-10(WHO) 맵 447562003 | 13645005→J44.9, 195951007→J44.1, 196001008→J44.0(무조건 규칙) | 방향이 SNOMED→ICD 라 보조 근거로만 기록 |
| MONDO | 미검증 | 로컬 원본 없음, UMLS 2026AA 에 MONDO SAB 없음 |
| HPO HP:0006510 | UMLS 상 COPD 와 같은 CUI CUI_REDACTED | 그러나 HPO 는 표현형 체계 — 표현형만으로 COPD 확정 금지(사양 §6) → RELATED 유지 |

- 첫 추출에서 ICD-9 진단 코드와 시술 코드(49.12·49.6)가 점 제거 후 충돌한 버그를 발견·수정(원 출력 `logs/copd_terminology_ids_run1_procedure_code_collision.json` 보존).
- 의미: ICD-9 COPD 코드만 가진 환자는 '로컬 용어(UMLS CUI·SNOMED IS_A)로 확인된 COPD 진단 기록'이 없다(공식 ICD 맵 미사용 — 미전달 ≠ COPD 부재) → 사전 등록 판정 변형(LOCAL_TERM_CONFIRMED)에서는 COPD 기록 미전달로 집계되고,
  민감도 변형(COHORT_DEFINITION, 01A 연구자 정의 = 공식 매핑 아님 명시)에서만 투영된다. 실데이터 비율은 확인 필요(실행 전).

## (2) 환자·방문 키 — 판정: 부족(계약에 없음)
- 기존 계약에 patient_key·encounter_key 없음(02A 는 provenance 우회). 02B `build_patient_kg` 는 인자로 환자·방문 id 를 받을 뿐 근거별 환자 키를 대조하지 않음 → 혼입 검출은 03A `validate_integrated`(근거 id 집합 대조)뿐. [코드]
- 01A `real_cases` 사례는 순번 키만, 이전 진단 코드에는 방문 키가 없음(입원/ED 구분만). [코드]
- R1: patient_key 공통 필수, encounter_key 선택(없으면 None, 생성 금지), `link_guard` 가 다른 환자 근거(PatientMixError)·다른 방문의 현재형 소견·검사(OtherEncounterLink)를 차단. [테스트 T09·T10·test_patient_mixing_blocked]

## (3) 검사 수치·단위 — 판정: 부족
- 기존 계약에 값·단위·방법·기준 범위 없음. 02B `MeasurementInput`(합성 전용)은 단위를 '단위 개념 id' 로만 받음(UCUM 개념 미보유 → 원 단위 문자열 전달 불가). 03A 엔진은 결과 범주 개념만 사용. [코드]
- R1: numeric_value·measurement_unit·measurement_method·reference_range·test_status(8)·result_interpretation 분리. 단위 없는 수치는 UNIT_UNKNOWN(또는 원천 범주 해석)이어야 함.
  02B 로 못 가는 부분(원 단위 문자열)은 provenance['r1'] 에 보존. 02B 에 'BNP 정상' 범주 개념이 없어 '상승 ABSENT' 로 표기 → M0b 입력에서 INDETERMINATE 로 바뀌는 손실(Q9 지표로 집계).

## (4) 진단 상태 — 판정: 부족 + 03A 해석 공백 발견
- 기존 계약에 진단 상태 없음. 02B 는 provenance['diagnosis_status']=='CONFIRMED' 일 때만 ConfirmedDiagnosis 노드. 02A 는 진단 상태를 만들지 않음. [코드]
- **03A 엔진은 질병 유형 PRESENT/HISTORICAL 관측이면 진단 상태와 무관하게 DIAGNOSIS_RECORD 로 사용**(diagnosis_status=MENTION 도 기록으로 사용됨을 재현). [합성 확인 — 03A 코드 수정 안 함]
- R1: DiagnosisStatus(실제 기록·의사 의심·연구 가설·관련 증상만·정확 매핑 미확인·(확장)배제 기록) × DiseaseState(활성 확인·활성 불명·과거만·해소·미기재).
  계약 검증이 'EXACT 질병 + PRESENT/HISTORICAL 이면 DIAGNOSIS_RECORDED 만', 의심 = UNCERTAIN, 배제 = ABSENT 로 강제 → 03A 공백을 입력 단계에서 막음.

## (5) 동일 근거 사건 키 — 판정: 부족
- 기존 계약 없음. 03A 는 provenance same_record_as/derived_from_test → evidence_id 순으로 묶음 키, 02B 는 (개념·단언·좌우) 같은 다문서 기록을 POSSIBLE_DUPLICATE 로 표시만. 같은 기록의 반복 추출과 다른 실제 관측을 구분할 키가 없음. [코드]
- R1: source_record_key(원천 행) + clinical_event_key(실제 임상 사건 — 어댑터가 03A 의 same_record_as 로 전달) + evidence_dependencies.

## (6) 개념 종류 수 — 판정: 코드 = 55, 사양 목록 = 53, 문서 '57' 은 산술 오류
- 02B `ontology/schema.py` `CONCEPT_TYPES` 7범주 합 = 55(A7·B8·C10·D7·E8·F7·G8), `ALL_TYPES` 고유 55, `EXTENSION_TYPES` = (AssessmentInstrument, Gene) 2 — 둘 다 55 안에 포함. [테스트 AuditCounts.test_concept_type_count_from_code]
- 사용자 사양 A~G 목록(exp_do02_common/SPEC_USER_20261124.md) = 7+8+9+7+7+7+8 = **53**. 따라서 정확한 표현은 '사양 53 + 확장 2 = 55'.
- 02B `docs/SCHEMA.md` §1 제목 '55종 + 확장 2종' 은 확장을 두 번 센 표기 → 03A 문서의 '57 vs 55' 불일치는 이 표기에서 나온 것. 개념을 추가하지 않았다(원본 문서도 수정하지 않음 — 02B 담당 정정 대상).
- 관계: 41 = 사양 34 + 확장 2(NOT_INFORMATIVE_FOR, MUST_NOT_MAP_TO) + 환자층 5.

## (7) 02A → 02B → 03A 의미 전달 — 판정: 부분 전달
- COPD: 위 (1) — 02A 'COPD' 는 02B·03A 에서 COPD 보유로 전달되지 않음(보수적으로 미사용, 의미 손실).
- 진단 상태: 02A 미생성 → 02B·03A 에 '기록 vs 언급' 구분 정보 없음((4) 공백과 결합하면 EXACT 매핑 질병 언급이 기록으로 오인될 수 있음).
- 값: 02A documented_value 는 provenance 우회 — 02B·03A 미사용. 반복 묶음: 02A repeat_group 을 03A 는 읽지 않음(03A 는 same_record_as 사용, 02B 는 자체 dup_groups).
- 매핑 방향(02A-5)·concept_type 자유 문자열(02B-7)은 계약 미반영 그대로.
- R1 계약 v2 와 양방향 어댑터가 이 필드들을 명시 필드로 옮긴다(docs/CONTRACT_V2_DIFF.md). 02A 추출기 자체의 연결 시험은 R1 범위 밖(실데이터 노트 미사용).


## [02A 제안] 2026-11-24 — EXP-DO-02A 담당 (contract do02-contract-0.1.0 기준, 미반영 제안)
현재는 아래 정보를 `provenance` dict 에 넣어 우회 중(계약 파일 수정 없음). 코디네이터 판단 요청.

| # | 제안 | 이유 | 현재 우회 |
|---|---|---|---|
| 02A-1 | `patient_key: str`, `encounter_key: str | None` 필드 추가 | 환자별 KG(02B)·반복 묶음·다른 환자 혼입 검사에 필수. source_id 만으로는 환자 구분 불가 | provenance["patient_key"], ["encounter_key"] |
| 02A-2 | `value: str | None`, `unit: str | None` 필드 추가 | 기록된 Wells/Geneva 점수·범주(E 묶음)는 값이 핵심. 검사 결과 인스턴스(02B 사례5)에도 필요 | provenance["attributes"]["documented_value"] |
| 02A-3 | `modifiers: tuple[str, ...]`(표준 수식어 ID: HP:0012833 Unilateral, HP:0011009 Acute, HP:0003676 Progressive 등) | 좌우 외 발생 양상·진행을 표준 코드로 전달 | provenance["attributes"]["onset_pattern_code"] |
| 02A-4 | `candidate_concepts: tuple[(concept_id, mapping_status, requires_review)]` | '호흡 시 악화 흉통' → 흉막성 후보(RELATED)를 개념 승격 없이 전달 | provenance["attributes"]["candidate_*"] |
| 02A-5 | `mapping_status` 방향 정의를 docstring 에 명시: SKOS 기준 '원 표현 대비 온톨로지 개념'(BROAD = 온톨로지가 더 넓음) | 02A·02B 가 반대로 읽을 위험 | 02A CONCEPT_DICTIONARY.md 에 정의 |
| 02A-6 | `time_reasons: tuple[str, ...]`, `time_basis: str` | TIME_UNCERTAIN·NOT_AVAILABLE 사유(예: ASSUMED_AT_ARRIVAL, OBSERVED_BEFORE_T_STORED_AFTER_T)를 02B 의 시간 검증기(E)가 쓰려면 필요 | provenance["time_reasons"], ["time_basis"] |
| 02A-7 | `decision_time: datetime | None` | time_availability 는 특정 T 기준 판정인데 T 가 계약에 없음 → 다른 T 로 재사용 시 오용 위험 | provenance["decision_time"] |
| 02A-8 | `repeat_group: str | None` | 같은 소견 여러 문서(PART C 사례6) — 독립 근거 수 증가 방지 | provenance["repeat_group"] 등 |
| 02A-9 | (참고) 사람 검증 라벨의 TIME_UNCERTAIN 은 AssertionStatus 에 넣지 말고 시간 축으로 유지 권장 | 존재 판정과 시간 판정 분리 | 02A annotation 은 label/time_label 분리 |

## [02B 제안] 2026-11-24 — EXP-DO-02B 담당 (contract do02-contract-0.1.0 기준, 미반영 제안, 계약 파일 수정 없음)
02A 제안 중 02B 가 필요로 하는 것: **02A-1·02A-2·02A-3·02A-5·02A-7·02A-8 지지**(02B 환자 KG·검증기 E/F 가 직접 사용). 추가 제안:

| # | 제안 | 이유 | 02B 현재 우회 |
|---|---|---|---|
| 02B-1 | 02A-2 확장: `method: str | None`(예: LOINC 코드), `reference_range_id: str | None`, `result_interpretation: str | None`(원천 정의 NORMAL/LOW/HIGH/ABNORMAL), `measurement_status: str | None`(RESULTED/NOT_PERFORMED/PENDING) | 검증기 F(단위 혼용·방법 다른 결과 비교·기준 범위 인구·미시행=정상 금지)와 사례 5(미측정 vs 정상) | 02B 내부 `patient_kg.MeasurementInput`(합성 전용) |
| 02B-2 | `anatomical_site: str | None`(표준 부위 ID) | 계약에 부위 필드가 없어 'peripheral edema + LEFT' 가 하지인지 판단 불가 → 02B 는 일측 하지(01B R036) 후조합에서 말초 부종을 제외함 | 부위가 개념에 포함된 코드(HP:0010741 등)만 사용 |
| 02B-3 | `diagnosis_status: str | None`(CONFIRMED / PROVISIONAL / RULED_OUT / MENTION) | 확진 기록(ConfirmedDiagnosis) vs 잠정 가설 vs 단순 언급 구분 — 진단명 언급만으로 확진 노드 생성 금지 | provenance["diagnosis_status"] |
| 02B-4 | `mapped_from_concept: str | None` | 매핑 금지 제약(01B R060 일반→흉막성, R061 하지 증상→DVT) 검사와 상위→하위 승격 검출(검증기 C)에 원 개념이 필요 | provenance["mapped_from_concept"] |
| 02B-5 | 02A-5 방향 정의 확정 전까지 02B 는 EXACT_MATCH 만 추론 사용(BROAD/NARROW/RELATED 는 보존·참조만) | 방향 오독 위험 차단 | codes.REASONING_MATCHES = ("EXACT_MATCH",) |
| 02B-6 | 질병 과거력·보유 근거는 질병 개념 ID(SNOMED CT·MONDO 또는 온톨로지 ID, EXACT)로 전달 권장 | 02A 사전은 COPD → HP:0006510(표현형) RELATED 로 매핑 → 02B 는 COPD 보유(COPD_PRESENT)로 쓰지 않음(통합 테스트 Case2With02AStyleCodes 로 확인된 인터페이스 공백) | 없음(보수적으로 미사용) |
| 02B-7 | `concept_type` 허용값을 02B 스키마 개념 종류(ontology/schema.py CONCEPT_TYPES)로 고정하고 버전 명시 | 자유 문자열이면 TestResult vs LaboratoryTest(검사 개념 ≠ 결과) 구분이 깨짐 | 없음 |

## [03A 제안] 2026-11-24 — EXP-DO-03A 담당 (contract do02-contract-0.1.0 기준, 미반영 제안, 계약 파일 수정 없음)
03A 는 02A·02B 제안 중 **02A-1(patient_key)·02A-2(value/unit)·02A-8(repeat_group)·02B-1(measurement_status)·02B-3(diagnosis_status)** 를 지지한다(질병별 판단층·근거 묶음이 직접 사용). 추가:

| # | 제안 | 이유 | 03A 현재 우회 |
|---|---|---|---|
| 03A-1 | `same_record_id: str | None` (같은 원천 행·같은 검사에서 파생된 근거 묶음 키) | 근거 의존성(같은 검사 파생 수치 독립 근거 취급 금지, 사양 §8-2). source_id 는 문서 단위라 같은 문서의 독립 소견까지 묶어 버림 | provenance["same_record_as"] / ["derived_from_test"] |
| 03A-2 | `diagnosis_status` 를 02B-3 그대로 채택 + 질병 개념은 EXACT 질병 ID 로(02B-6) | 03A 는 현재 질병 유형 PRESENT/HISTORICAL 관측이면 진단 기록(DIAGNOSIS_RECORD)으로 보고 COPD_PRESENT 를 활성화한다(02B to_m3_inputs 와 같은 규칙). 진단명 단순 언급·잠정 진단과 구분하려면 이 값이 필요 | 값은 note 에 기록만(판정 미사용) |
| 03A-3 | 약물 근거의 `exposure_start` / `exposure_end`(tz-aware) | 사양 §7 TAKES_MEDICATION 의 시간 의미(복용 중 vs 과거) — 현재 observed_at 하나로는 구분 불가 | 미사용(약물 판정 지식도 없음) |
| 03A-4 | `encounter_key` 를 02A-1 과 함께 필수화 | 판단층 KG 의 HAS_ASSESSMENT(방문 → 판단) 기준 | 실행 인자(encounter_id)로 전달 |

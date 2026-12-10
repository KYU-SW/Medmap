"""BASE-02 통합 의료정보 계약 = 기존 R1EvidenceV2(exp_do03a_r1/r1/contract_r1.py, ClinicalEvidence 확장판) 재사용 + 최소 보강.

새 계약을 만들지 않는다. R1EvidenceV2 가 이미 가진 것: 환자·방문 키, 원천 행 키, 같은 임상 사건 키, 개념·매핑 상태, 단언 상태 8종, 진단 상태(기록·의사 의심·
연구 가설·배제…)·활성 축, 관측·기록·가용 시각, 수치·단위·방법·기준범위, 검사 상태 8종, 원 코드·체계, 시간성·경험자·좌우, 출처 버전, provenance.

보강(provenance 키로만 — R1 코드 수정 없음):
  info_state   원래 정보 상태 15종(아래 INFO_STATES). 단언 상태로 합쳐지는 상태(예: NOT_ASKED·NOT_RECORDED → NOT_MENTIONED)를 구분해 보존.
  source_raw   원천 항목 원형(문자열·값 목록). 매핑 실패해도 지우지 않는다.
  values       복수 선택·범주 값 원형(VALUE 답). 양성·음성으로 축소하지 않는다.
  usability    ENGINE_INPUT(엔진 개념 MM:* 에 EXACT) / ENGINE_LAB_EVENT(검사 수치 → RAW:<개념> 사건 — 04A lab_concepts 해석 계층) / STANDARD_ONLY(표준 코드에만 연결, 엔진 개념 없음) / PRESERVED_ONLY(미매핑 보존)
  mapping_basis 매핑 근거(표 이름·행). 엔진이 이해한다는 주장은 ENGINE_INPUT 일 때만.
"""
from __future__ import annotations

from datetime import datetime

import b02paths  # noqa: F401
from contract import AssertionStatus as AS, MappingStatus as MS, PermittedUse as PU, TimeAvailability as TA, ValidationStatus as VS  # noqa: E402
from r1.contract_r1 import ContractError, DiagnosisStatus, DiseaseState, R1EvidenceV2, TestStatus, from_legacy, kind_of, to_legacy  # noqa: E402,F401

UCONTRACT_VERSION = "base02-ucontract-1.0.0"
ONTOLOGY_VERSION = "BASE-02 crosswalk v1 (02B core_copd_pe + 04A lab_concepts)"

# 원래 정보 상태 → (단언 상태, 시간성, 경험자 기본값, 검사 상태 기본값)
INFO_STATES = {
    "PRESENT": (AS.PRESENT, "CURRENT", "PATIENT", None),
    "ABSENT": (AS.ABSENT, "CURRENT", "PATIENT", None),
    "NOT_ASKED": (AS.NOT_MENTIONED, None, "PATIENT", None),          # 질문하지 않음(제품 UNASKED) — 음성 아님
    "NOT_RECORDED": (AS.NOT_MENTIONED, None, "PATIENT", None),       # 원천에 기록 없음 — 음성 아님
    "UNCERTAIN": (AS.UNCERTAIN, "CURRENT", "PATIENT", None),
    "PATIENT_UNKNOWN": (AS.NOT_EVALUABLE, None, "PATIENT", None),    # 환자가 '모름'이라고 답함
    "PAST": (AS.HISTORICAL, "PAST", "PATIENT", None),
    "OTHER_PERSON": (AS.NOT_PATIENT, None, "OTHER", None),           # 가족·타인(경험자는 FAMILY/OTHER 로 세분)
    "CONDITIONAL": (AS.CONDITIONAL, None, "PATIENT", None),
    "NOT_APPLICABLE": (AS.NOT_EVALUABLE, None, "PATIENT", None),     # 부모 문항 음성으로 해당 없음
    "VALUE": (AS.PRESENT, "CURRENT", "PATIENT", None),               # 범주·복수 선택 값(값 원형 보존)
    "RESULTED": (AS.PRESENT, "CURRENT", "PATIENT", TestStatus.RESULT_AVAILABLE),
    "RESULT_PENDING": (AS.NOT_EVALUABLE, "CURRENT", "PATIENT", TestStatus.RESULT_PENDING),
    "NOT_PERFORMED": (AS.NOT_EVALUABLE, None, "PATIENT", TestStatus.NOT_PERFORMED),
    "INDETERMINATE": (AS.UNCERTAIN, "CURRENT", "PATIENT", TestStatus.INTERPRETATION_CONDITIONS_INSUFFICIENT),
}
USABILITY = ("ENGINE_INPUT", "ENGINE_LAB_EVENT", "STANDARD_ONLY", "PRESERVED_ONLY")   # ENGINE_LAB_EVENT: 검사 해석 계층이 읽는 RAW:<개념> 사건으로 엔진에 들어감
SOURCE_TYPES = ("TEAM_APP_INTAKE", "PRODUCT_SESSION", "LAB_RESULT_V0", "MIMIC_V3_EVENT", "PHYSICIAN_INPUT",
                "CLINICAL_CHART", "ORDER_RECORD")   # BASE-03 확장: 소변량·체중(간호 기록), 조영·신대체요법·투약(주문·시행 기록)


def unmapped_id(namespace: str, raw: str) -> str:
    norm = "_".join(str(raw).strip().split())
    return f"UNMAPPED:{namespace}:{norm}"


def make(*, patient_key: str, evidence_id: str, source_record_key: str, source_type: str, source_version: str, concept_id: str, concept_type: str,
         mapping: MS, info_state: str, source_raw, usability: str, mapping_basis: str, encounter_key: str | None = None,
         clinical_event_key: str | None = None, observed_at: datetime | None = None, documented_at: datetime | None = None,
         available_at: datetime | None = None, decision_time: datetime | None = None, experiencer: str | None = None, temporality: str | None = None,
         numeric_value: float | None = None, unit: str | None = None, method: str | None = None, reference_range: str | None = None,
         test_status: TestStatus | None = None, test_concept_id: str | None = None, result_interpretation: str | None = None,
         diagnosis_status: DiagnosisStatus | None = None, disease_state: DiseaseState | None = None, original_code: str | None = None,
         code_system: str | None = None, laterality: str | None = None, values: tuple = (), permitted_use: PU = PU.ACTIVE_FOR_REASONING,
         extra_provenance: dict | None = None, assertion_override: AS | None = None) -> R1EvidenceV2:
    """통합 근거 1건. 모든 어댑터가 이 함수만 쓴다(같은 규칙)."""
    if info_state not in INFO_STATES:
        raise ContractError(f"info_state {info_state}")
    if source_type not in SOURCE_TYPES:
        raise ContractError(f"source_type {source_type}")
    if usability not in USABILITY:
        raise ContractError(f"usability {usability}")
    if usability == "ENGINE_INPUT" and not (mapping is MS.EXACT_MATCH and concept_id.startswith("MM:")):
        raise ContractError("ENGINE_INPUT 는 엔진 개념(MM:*) EXACT 매핑일 때만")
    if usability == "ENGINE_LAB_EVENT" and not (mapping is MS.EXACT_MATCH and concept_id.startswith("LAB:")):
        raise ContractError("ENGINE_LAB_EVENT 는 04A 검사 개념(LAB:*) EXACT 매핑일 때만")
    if mapping is MS.UNMAPPED and usability != "PRESERVED_ONLY":
        raise ContractError("미매핑은 PRESERVED_ONLY")
    a, temp0, exp0, ts0 = INFO_STATES[info_state]
    a = assertion_override or a
    ta = TA.AVAILABLE_AS_OF if available_at is not None else TA.TIME_UNCERTAIN
    prov = {"info_state": info_state, "source_raw": source_raw, "usability": usability, "mapping_basis": mapping_basis,
            "ucontract_version": UCONTRACT_VERSION}
    if values:
        prov["values"] = list(values)
    if extra_provenance:
        prov.update(extra_provenance)
    return R1EvidenceV2(
        patient_key=patient_key, evidence_id=evidence_id, source_record_key=source_record_key, concept_id=concept_id, concept_type=concept_type,
        mapping_status=mapping, assertion_status=a, source_type=source_type, source_version=source_version, time_availability=ta,
        encounter_key=encounter_key, clinical_event_key=clinical_event_key, diagnosis_status=diagnosis_status, disease_state=disease_state,
        observed_at=observed_at, documented_at=documented_at, available_at=available_at, numeric_value=numeric_value, measurement_unit=unit,
        measurement_method=method, reference_range=reference_range, provenance=prov, concept_name=concept_id, original_concept=str(source_raw)[:200],
        original_code=original_code, code_system=code_system, test_status=test_status if test_status is not None else ts0,
        test_concept_id=test_concept_id, result_interpretation=result_interpretation, temporality=temporality or temp0,
        experiencer=experiencer or exp0, laterality=laterality, validation_status=VS.SYNTHETIC_TEST_ONLY, permitted_use=permitted_use,
        ontology_version=ONTOLOGY_VERSION, decision_time=decision_time)


def info_state_of(e: R1EvidenceV2) -> str:
    return e.provenance.get("info_state")


def usability_of(e: R1EvidenceV2) -> str:
    return e.provenance.get("usability")


def check_semantics(e: R1EvidenceV2) -> list[str]:
    """정보 상태와 단언·검사 상태의 일관성(변환 중 의미 혼동 감지)."""
    p = []
    st = info_state_of(e)
    if st not in INFO_STATES:
        return ["NO_INFO_STATE"]
    a, _t, _x, ts = INFO_STATES[st]
    if e.assertion_status is not a and st not in ("OTHER_PERSON",):
        p.append(f"ASSERTION_MISMATCH:{st}->{e.assertion_status.value}")
    if ts is not None and e.test_status is not ts and not (st == "RESULTED" and e.test_status in (TestStatus.INTERPRETED, TestStatus.UNIT_UNKNOWN)):
        p.append(f"TEST_STATUS_MISMATCH:{st}")
    if st in ("NOT_ASKED", "NOT_RECORDED", "PATIENT_UNKNOWN", "NOT_APPLICABLE", "RESULT_PENDING", "NOT_PERFORMED") and e.assertion_status is AS.ABSENT:
        p.append("MISSING_INFO_BECAME_NEGATIVE")
    if st == "OTHER_PERSON" and e.experiencer in (None, "PATIENT"):
        p.append("OTHER_PERSON_ATTRIBUTED_TO_PATIENT")
    if e.provenance.get("source_raw") in (None, ""):
        p.append("SOURCE_RAW_MISSING")
    return p

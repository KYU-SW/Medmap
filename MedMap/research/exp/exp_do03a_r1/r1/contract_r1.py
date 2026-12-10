"""EXP-DO-03A-R1 전용 임상 근거 계약 v2(R1EvidenceV2) + 기존 공통 계약(contract.ClinicalEvidence)과의 양방향 어댑터.

원본 계약(exp_do02_common/contract.py, do02-contract-0.1.0)은 수정하지 않는다. 이 파일은 R1 실험 전용 새 버전이며 차이는 docs/CONTRACT_V2_DIFF.md.
import 시 파일 I/O 없음.

설계 원칙(사양 §5)
  - 사양 §5 필드 22개를 모두 지원한다. 그러나 전부 필수가 아니다: '공통 필수' + '개념 종류(kind)별 필수' + '조건부 필수' + 선택.
  - 누락은 임의로 채우지 않는다: 필수 누락 → ContractError. 시각 None = '모름'(0·도착 시각 등으로 대체 금지).
  - 환자 키·방문 키·원천 행 키는 로컬 전용. public_view() 는 이 키들과 provenance 를 버린다(공개 출력에는 집계만 쓴다).
  - 의미가 바뀌는 자동 변환 금지: 어댑터는 같은 의미의 필드만 옮기고, 옮길 수 없는 R1 필드는 provenance['r1'] 에 그대로 보존한다.
질병 상태(사양 §5 6구분): DiagnosisStatus × DiseaseState 두 축으로 표현하고 disease_category() 가 6구분 이름을 돌려준다.
검사 상태(사양 §5 8구분): TestStatus.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import datetime
from enum import Enum
from typing import Any

from . import _paths  # noqa: F401
from contract import (CONTRACT_VERSION as LEGACY_CONTRACT_VERSION, AssertionStatus, ClinicalEvidence, MappingStatus,  # noqa: E402
                      PermittedUse, TimeAvailability, ValidationStatus)

CONTRACT_R1_VERSION = "do03a-r1-contract-2.0.0"
SPEC_FIELDS = ("patient_key", "encounter_key", "evidence_id", "source_record_key", "clinical_event_key", "concept_id", "concept_type",
               "mapping_status", "assertion_status", "diagnosis_status", "disease_state", "observed_at", "documented_at", "available_at",
               "numeric_value", "measurement_unit", "measurement_method", "reference_range", "source_type", "source_version", "provenance",
               "evidence_dependencies")
LOCAL_ONLY_FIELDS = ("patient_key", "encounter_key", "source_record_key", "clinical_event_key", "evidence_id", "provenance")


class ContractError(ValueError):
    pass


class DiagnosisStatus(str, Enum):
    """질병 근거의 기록 종류(진단 기록 ≠ 현재 악화 판단, 표현형 ≠ 질병)."""
    DIAGNOSIS_RECORDED = "DIAGNOSIS_RECORDED"                  # 실제 진단 기록(코드·문서). 임상 확진과 같다는 뜻은 아님(청구 코드 포함)
    PHYSICIAN_SUSPECTED = "PHYSICIAN_SUSPECTED"                # 의사 의심(잠정) — 근거 기록 필수
    RESEARCH_HYPOTHESIS = "RESEARCH_HYPOTHESIS"                # 연구자가 실험적으로 부여한 가설(환자 사실 아님)
    RELATED_SYMPTOM_ONLY = "RELATED_SYMPTOM_ONLY"              # 관련 증상·표현형만(예: HPO 표현형) — 질병 기록 아님
    EXACT_MAPPING_UNCONFIRMED = "EXACT_MAPPING_UNCONFIRMED"    # 원 코드는 있으나 질병 개념으로의 정확 매핑을 확인 못 함
    RULED_OUT_RECORDED = "RULED_OUT_RECORDED"                  # (확장, 사양 §4-4 '배제') 배제 기록 — 판정 사용은 별도 검증 필요


class DiseaseState(str, Enum):
    """질병 기록의 시간·활성 축(진단 상태와 독립)."""
    ACTIVE_DOCUMENTED = "ACTIVE_DOCUMENTED"        # 판단 시점 활성이 문서로 확인됨
    ACTIVITY_UNKNOWN = "ACTIVITY_UNKNOWN"          # 기록은 있으나 판단 시점 활성 여부 불명(예: 이전 방문 청구 코드)
    PAST_ONLY = "PAST_ONLY"                        # 과거력으로만 서술
    RESOLVED_DOCUMENTED = "RESOLVED_DOCUMENTED"    # 해소가 문서로 확인됨
    NOT_STATED = "NOT_STATED"                      # 원천이 활성 축을 말하지 않음(임의 추정 금지)


class TestStatus(str, Enum):
    NOT_PERFORMED = "NOT_PERFORMED"                                      # 미시행(판단 시점까지 시행 기록 없음 — 음성 아님)
    PERFORMED_NO_RESULT = "PERFORMED_NO_RESULT"                          # 시행(결과 기록 없음)
    RESULT_PENDING = "RESULT_PENDING"                                    # 결과 대기(시행됐고 결과 이용 가능 시각 전)
    RESULT_AVAILABLE = "RESULT_AVAILABLE"                                # 결과 확인(수치·범주 있음, 해석 전)
    INTERPRETATION_CONDITIONS_INSUFFICIENT = "INTERPRETATION_CONDITIONS_INSUFFICIENT"   # 해석 조건 부족(적용 조건 미확인 등)
    INTERPRETED = "INTERPRETED"                                          # 정상·이상 확인(원천 범주 또는 사전 등록 기준)
    UNIT_UNKNOWN = "UNIT_UNKNOWN"                                        # 단위 불명
    REFERENCE_CRITERIA_UNKNOWN = "REFERENCE_CRITERIA_UNKNOWN"            # 적용 기준(기준 범위·기준치) 불명


INTERPRETATIONS = ("NORMAL", "ABNORMAL", "POSITIVE", "NEGATIVE", "HIGH", "LOW")
DISEASE_TYPES = frozenset({"Disease", "DiseaseSubtype", "DiseaseState", "DiseaseStage", "DiseaseSeverity", "DiseaseComplication",
                           "ConfirmedDiagnosis"})
TEST_PROCEDURE_TYPES = frozenset({"LaboratoryTest", "ImagingProcedure", "PathologyProcedure", "GeneticTest", "AssessmentInstrument"})
TEST_RESULT_TYPES = frozenset({"TestResult"})
FINDING_TYPES = frozenset({"Symptom", "Sign", "Phenotype", "ClinicalFinding", "PhysiologicalMeasurement"})
HISTORY_TYPES = frozenset({"MedicalHistory", "RiskFactor", "FamilyHistory", "Exposure", "LifestyleFactor"})
DEMOGRAPHIC_TYPES = frozenset({"Demographic"})
CONDITION_TYPES = frozenset({"ApplicabilityCondition", "TestApplicabilityCondition"})
MEDICATION_TYPES = frozenset({"Medication", "DrugClass", "Treatment", "Procedure", "Intervention"})


def kind_of(concept_type: str) -> str:
    for k, ts in (("DIAGNOSIS", DISEASE_TYPES), ("TEST_PROCEDURE", TEST_PROCEDURE_TYPES), ("TEST_RESULT", TEST_RESULT_TYPES),
                  ("FINDING", FINDING_TYPES), ("HISTORY", HISTORY_TYPES), ("DEMOGRAPHIC", DEMOGRAPHIC_TYPES),
                  ("CONDITION", CONDITION_TYPES), ("MEDICATION", MEDICATION_TYPES)):
        if concept_type in ts:
            return k
    return "OTHER"


COMMON_REQUIRED = ("patient_key", "evidence_id", "source_record_key", "concept_id", "concept_type", "mapping_status", "assertion_status",
                   "source_type", "source_version", "time_availability")
KIND_REQUIRED = {"DIAGNOSIS": ("diagnosis_status", "disease_state"), "TEST_PROCEDURE": ("test_status",)}
# 선택(모든 종류): encounter_key, clinical_event_key, observed_at, documented_at, available_at, numeric_value, measurement_unit,
#   measurement_method, reference_range, provenance, evidence_dependencies, original_code, code_system, test_concept_id 등
# 조건부: numeric_value → measurement_unit 또는 test_status=UNIT_UNKNOWN / INTERPRETED → result_interpretation + (reference_range 또는
#   measurement_method) / NOT_PERFORMED·RESULT_PENDING·PERFORMED_NO_RESULT → 수치·해석 없음 / original_code ↔ code_system 함께 /
#   DIAGNOSIS_RECORDED → mapping EXACT_MATCH + PRESENT·HISTORICAL / EXACT_MAPPING_UNCONFIRMED → mapping ≠ EXACT_MATCH /
#   PHYSICIAN_SUSPECTED → UNCERTAIN / RULED_OUT_RECORDED → ABSENT / RESEARCH_HYPOTHESIS → validation 무관, 환자 근거로 변환하지 않음(가설로만)
REQUIREMENT_TABLE = {"COMMON_REQUIRED": COMMON_REQUIRED, "KIND_REQUIRED": KIND_REQUIRED}


@dataclass(frozen=True)
class R1EvidenceV2:
    # 사양 §5 필드
    patient_key: str
    evidence_id: str
    source_record_key: str
    concept_id: str
    concept_type: str
    mapping_status: MappingStatus
    assertion_status: AssertionStatus
    source_type: str
    source_version: str
    time_availability: TimeAvailability
    encounter_key: str | None = None
    clinical_event_key: str | None = None          # 같은 실제 임상 사건(같은 검사 1회·같은 관측 1회)을 가리키는 키 — 반복 추출 ≠ 다른 관측
    diagnosis_status: DiagnosisStatus | None = None
    disease_state: DiseaseState | None = None
    observed_at: datetime | None = None
    documented_at: datetime | None = None
    available_at: datetime | None = None
    numeric_value: float | None = None
    measurement_unit: str | None = None
    measurement_method: str | None = None
    reference_range: str | None = None
    provenance: dict = field(default_factory=dict)
    evidence_dependencies: tuple = ()               # 이 근거가 의존하는 evidence_id(같은 사건 파생 등)
    # R1 추가(사양 §4-3·§6)
    concept_name: str = ""
    original_concept: str = ""
    original_code: str | None = None                # 원 진단·검사 코드(점 제거 등 원천 표기 그대로)
    code_system: str | None = None                  # ICD9CM / ICD10CM / SNOMEDCT / LOINC ...
    test_status: TestStatus | None = None
    test_concept_id: str | None = None              # 결과 범주 근거가 가리키는 검사 개념(측정 인스턴스 연결용)
    result_interpretation: str | None = None
    temporality: str | None = None
    experiencer: str | None = None
    laterality: str | None = None
    validation_status: ValidationStatus = ValidationStatus.UNVALIDATED
    permitted_use: PermittedUse = PermittedUse.ACTIVE_FOR_REASONING
    ontology_version: str = ""
    decision_time: datetime | None = None           # time_availability 판정 기준 시점(02A-7)

    def __post_init__(self):
        probs = validate(self)
        if probs:
            raise ContractError("; ".join(probs))

    @property
    def kind(self) -> str:
        return kind_of(self.concept_type)

    def public_view(self) -> dict:
        """로컬 전용 키·provenance 제외. 공개 출력은 집계만 쓰므로 이것도 내부 점검용."""
        out = {}
        for f in fields(self):
            if f.name in LOCAL_ONLY_FIELDS:
                continue
            v = getattr(self, f.name)
            out[f.name] = v.value if isinstance(v, Enum) else (v.isoformat() if isinstance(v, datetime) else v)
        return out


def _missing(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def validate(e: R1EvidenceV2) -> list[str]:
    p = []
    for k in COMMON_REQUIRED:
        if _missing(getattr(e, k)):
            p.append(f"MISSING_REQUIRED:{k}")
    for k in KIND_REQUIRED.get(kind_of(e.concept_type or ""), ()):
        if _missing(getattr(e, k)):
            p.append(f"MISSING_REQUIRED_FOR_{kind_of(e.concept_type)}:{k}")
    for name in ("observed_at", "documented_at", "available_at", "decision_time"):
        v = getattr(e, name)
        if v is not None and (not isinstance(v, datetime) or v.tzinfo is None):
            p.append(f"TIME_NOT_TZ_AWARE:{name}")
    for name, enum in (("mapping_status", MappingStatus), ("assertion_status", AssertionStatus), ("time_availability", TimeAvailability)):
        if getattr(e, name) is not None and not isinstance(getattr(e, name), enum):
            p.append(f"BAD_ENUM:{name}")
    if e.diagnosis_status is not None and not isinstance(e.diagnosis_status, DiagnosisStatus):
        p.append("BAD_ENUM:diagnosis_status")
    if e.disease_state is not None and not isinstance(e.disease_state, DiseaseState):
        p.append("BAD_ENUM:disease_state")
    if e.test_status is not None and not isinstance(e.test_status, TestStatus):
        p.append("BAD_ENUM:test_status")
    if e.mapping_status is MappingStatus.UNMAPPED and not str(e.concept_id).startswith("UNMAPPED:"):
        p.append("UNMAPPED_NEEDS_UNMAPPED_PREFIX")
    if (e.original_code is None) != (e.code_system is None):
        p.append("ORIGINAL_CODE_AND_SYSTEM_TOGETHER")
    # 수치·단위·해석
    if e.numeric_value is not None and _missing(e.measurement_unit):
        src_cat = e.test_status is TestStatus.INTERPRETED and str(e.measurement_method or "").startswith("SOURCE_CATEGORY")
        if e.test_status is not TestStatus.UNIT_UNKNOWN and not src_cat:
            p.append("NUMERIC_VALUE_NEEDS_UNIT_OR_UNIT_UNKNOWN")   # 원천 범주 해석(단위 무관)만 예외
    if e.test_status is TestStatus.UNIT_UNKNOWN and not _missing(e.measurement_unit):
        p.append("UNIT_UNKNOWN_BUT_UNIT_GIVEN")
    if e.test_status in (TestStatus.NOT_PERFORMED, TestStatus.RESULT_PENDING, TestStatus.PERFORMED_NO_RESULT):
        if e.numeric_value is not None or e.result_interpretation is not None:
            p.append("NO_RESULT_STATUS_WITH_RESULT")
    if e.test_status is TestStatus.INTERPRETED:
        if e.result_interpretation not in INTERPRETATIONS:
            p.append("INTERPRETED_NEEDS_INTERPRETATION")
        if _missing(e.reference_range) and _missing(e.measurement_method):
            p.append("INTERPRETED_NEEDS_REFERENCE_OR_METHOD_BASIS")
    if e.result_interpretation is not None and e.result_interpretation not in INTERPRETATIONS:
        p.append("BAD_INTERPRETATION")
    if e.result_interpretation is not None and e.test_status is not TestStatus.INTERPRETED:
        p.append("INTERPRETATION_WITHOUT_INTERPRETED_STATUS")
    # 진단 상태 일관성(의미 보존)
    ds, st = e.diagnosis_status, e.assertion_status
    if ds is DiagnosisStatus.DIAGNOSIS_RECORDED:
        if e.mapping_status is not MappingStatus.EXACT_MATCH:
            p.append("DIAGNOSIS_RECORDED_NEEDS_EXACT_DISEASE_MAPPING")
        if st not in (AssertionStatus.PRESENT, AssertionStatus.HISTORICAL):
            p.append("DIAGNOSIS_RECORDED_NEEDS_PRESENT_OR_HISTORICAL")
    if ds is DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED and e.mapping_status is MappingStatus.EXACT_MATCH:
        p.append("UNCONFIRMED_MAPPING_CANNOT_BE_EXACT")
    if ds is DiagnosisStatus.PHYSICIAN_SUSPECTED and st is not AssertionStatus.UNCERTAIN:
        p.append("SUSPECTED_NEEDS_UNCERTAIN")
    if ds is DiagnosisStatus.RULED_OUT_RECORDED and st is not AssertionStatus.ABSENT:
        p.append("RULED_OUT_NEEDS_ABSENT")
    if ds is not None and kind_of(e.concept_type) not in ("DIAGNOSIS",) and ds is not DiagnosisStatus.RELATED_SYMPTOM_ONLY:
        p.append("DIAGNOSIS_STATUS_ON_NON_DISEASE_CONCEPT")
    if ds is DiagnosisStatus.RELATED_SYMPTOM_ONLY and e.mapping_status is MappingStatus.EXACT_MATCH and kind_of(e.concept_type) == "DIAGNOSIS":
        p.append("SYMPTOM_ONLY_CANNOT_BE_EXACT_DISEASE")
    if e.disease_state is not None and kind_of(e.concept_type) != "DIAGNOSIS":
        p.append("DISEASE_STATE_ON_NON_DISEASE_CONCEPT")
    if e.test_status is not None and kind_of(e.concept_type) not in ("TEST_PROCEDURE", "TEST_RESULT", "FINDING"):
        p.append("TEST_STATUS_ON_NON_TEST_CONCEPT")
    if not isinstance(e.evidence_dependencies, tuple):
        p.append("EVIDENCE_DEPENDENCIES_TUPLE")
    if not isinstance(e.provenance, dict):
        p.append("PROVENANCE_DICT")
    return p


def disease_category(e: R1EvidenceV2) -> str | None:
    """사양 §5 질병 상태 6구분 이름(질병 근거가 아니면 None)."""
    ds = e.diagnosis_status
    if ds is None:
        return None
    if ds is DiagnosisStatus.DIAGNOSIS_RECORDED:
        return "ACTIVITY_UNKNOWN" if e.disease_state in (DiseaseState.ACTIVITY_UNKNOWN, DiseaseState.NOT_STATED) else "DIAGNOSIS_RECORD"
    return {DiagnosisStatus.PHYSICIAN_SUSPECTED: "PHYSICIAN_SUSPECTED", DiagnosisStatus.RESEARCH_HYPOTHESIS: "RESEARCH_HYPOTHESIS",
            DiagnosisStatus.RELATED_SYMPTOM_ONLY: "RELATED_SYMPTOM_ONLY", DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED: "EXACT_MAPPING_UNCONFIRMED",
            DiagnosisStatus.RULED_OUT_RECORDED: "RULED_OUT_RECORDED"}[ds]


# ── 양방향 어댑터 ──────────────────────────────────────────────────────────────────────────
# 기존 계약 provenance['diagnosis_status'](02B-3 제안 값: CONFIRMED/PROVISIONAL/RULED_OUT/MENTION)와의 대응. 청구 코드 기록은 임상 확진이
# 아니므로 DIAGNOSIS_RECORDED → 'RECORDED'(02B 가 ConfirmedDiagnosis 노드를 만들지 않는 값)로 옮긴다 — 의미 확대 금지.
_DS_TO_LEGACY = {DiagnosisStatus.DIAGNOSIS_RECORDED: "RECORDED", DiagnosisStatus.PHYSICIAN_SUSPECTED: "PROVISIONAL",
                 DiagnosisStatus.RULED_OUT_RECORDED: "RULED_OUT", DiagnosisStatus.RELATED_SYMPTOM_ONLY: "MENTION",
                 DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED: "MENTION"}
_TS_TO_MEAS = {TestStatus.NOT_PERFORMED: "NOT_PERFORMED", TestStatus.RESULT_PENDING: "PENDING", TestStatus.PERFORMED_NO_RESULT: "PENDING",
               TestStatus.RESULT_AVAILABLE: "RESULTED", TestStatus.INTERPRETED: "RESULTED", TestStatus.UNIT_UNKNOWN: "RESULTED",
               TestStatus.REFERENCE_CRITERIA_UNKNOWN: "RESULTED", TestStatus.INTERPRETATION_CONDITIONS_INSUFFICIENT: "RESULTED"}
R1_ONLY = ("patient_key", "encounter_key", "source_record_key", "clinical_event_key", "diagnosis_status", "disease_state", "numeric_value",
           "measurement_unit", "measurement_method", "reference_range", "source_version", "evidence_dependencies", "original_code",
           "code_system", "test_status", "test_concept_id", "result_interpretation", "decision_time", "ontology_version",
           "concept_name", "original_concept")


def _ser(v):
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, tuple):
        return list(v)
    return v


@dataclass(frozen=True)
class LegacyBundle:
    evidence: Any            # contract.ClinicalEvidence | None
    measurement: Any         # 02B MeasurementInput | None
    hypothesis: Any          # 02B HypothesisInput | None


def to_legacy(e: R1EvidenceV2) -> LegacyBundle:
    """R1 → 기존 계약. RESEARCH_HYPOTHESIS 는 환자 근거가 아니라 가설(HypothesisInput, EXPERIMENTAL_ASSIGNED)로만 옮긴다."""
    from ontology.patient_kg import HypothesisInput, MeasurementInput
    if e.diagnosis_status is DiagnosisStatus.RESEARCH_HYPOTHESIS:
        return LegacyBundle(None, None, HypothesisInput(e.evidence_id, e.concept_id, "EXPERIMENTAL_ASSIGNED"))
    prov = dict(e.provenance)
    prov["r1"] = {k: _ser(getattr(e, k)) for k in R1_ONLY}
    prov["r1_contract_version"] = CONTRACT_R1_VERSION
    prov["patient_key"] = e.patient_key                       # 02A 우회 관례(02A-1)와 같은 키
    if e.encounter_key is not None:
        prov["encounter_key"] = e.encounter_key
    if e.diagnosis_status is not None and e.diagnosis_status in _DS_TO_LEGACY:
        prov["diagnosis_status"] = _DS_TO_LEGACY[e.diagnosis_status]
    if e.clinical_event_key:
        prov["same_record_as"] = e.clinical_event_key           # 03A 근거 묶음 키 규칙(same_record_as) — 같은 실제 사건만 묶음
    ce = ClinicalEvidence(
        evidence_id=e.evidence_id, concept_id=e.concept_id, concept_type=e.concept_type, concept_name=e.concept_name or e.concept_id,
        original_concept=e.original_concept or (f"{e.code_system}:{e.original_code}" if e.original_code else e.concept_id),
        assertion_status=e.assertion_status, time_availability=e.time_availability, observed_at=e.observed_at, documented_at=e.documented_at,
        available_at=e.available_at, source_id=e.source_record_key, source_type=e.source_type,
        ontology_version=e.ontology_version or "UNSPECIFIED", mapping_status=e.mapping_status, validation_status=e.validation_status,
        permitted_use=e.permitted_use, provenance=prov, temporality=e.temporality, experiencer=e.experiencer, laterality=e.laterality)
    meas = None
    if e.test_status is not None and (e.test_concept_id or e.kind == "TEST_PROCEDURE"):
        meas = MeasurementInput(measurement_id=f"{e.evidence_id}#m", evidence_id=e.evidence_id,
                                test_concept_id=e.test_concept_id or e.concept_id, status=_TS_TO_MEAS[e.test_status],
                                value=e.numeric_value, unit_concept_id=None, method=e.measurement_method, reference_range_id=None,
                                interpretation=e.result_interpretation)
    return LegacyBundle(ce, meas, None)


def from_legacy(ce: ClinicalEvidence, measurement=None, patient_key: str | None = None, encounter_key: str | None = None,
                source_version: str | None = None) -> R1EvidenceV2:
    """기존 계약 → R1. provenance['r1'] 이 있으면 그대로 복원(왕복 동일). 없으면 같은 의미 필드만 옮기고,
    필수 값이 원천에 없으면 ContractError(임의 채움 금지). 질병 근거의 진단 상태는 '매핑이 EXACT 가 아니면 EXACT_MAPPING_UNCONFIRMED'만
    결정론적으로 정하고, EXACT 인데 진단 상태 기록이 없으면 거부한다."""
    prov = dict(ce.provenance or {})
    r1 = prov.pop("r1", None)
    prov.pop("r1_contract_version", None)
    if r1 is not None:
        for k in ("patient_key", "encounter_key", "diagnosis_status", "same_record_as"):
            prov.pop(k, None)
        kw = dict(r1)
        kw["diagnosis_status"] = DiagnosisStatus(kw["diagnosis_status"]) if kw.get("diagnosis_status") else None
        kw["disease_state"] = DiseaseState(kw["disease_state"]) if kw.get("disease_state") else None
        kw["test_status"] = TestStatus(kw["test_status"]) if kw.get("test_status") else None
        kw["evidence_dependencies"] = tuple(kw.get("evidence_dependencies") or ())
        kw["decision_time"] = datetime.fromisoformat(kw["decision_time"]) if kw.get("decision_time") else None
        kw.setdefault("ontology_version", ce.ontology_version)
        kw.setdefault("concept_name", ce.concept_name)
        kw.setdefault("original_concept", ce.original_concept)
        return R1EvidenceV2(evidence_id=ce.evidence_id, concept_id=ce.concept_id, concept_type=ce.concept_type,
                            mapping_status=ce.mapping_status, assertion_status=ce.assertion_status, source_type=ce.source_type,
                            time_availability=ce.time_availability, observed_at=ce.observed_at, documented_at=ce.documented_at,
                            available_at=ce.available_at, provenance=prov, temporality=ce.temporality, experiencer=ce.experiencer, laterality=ce.laterality,
                            validation_status=ce.validation_status, permitted_use=ce.permitted_use, **kw)
    pk = patient_key or prov.get("patient_key")
    if not pk:
        raise ContractError("MISSING_REQUIRED:patient_key(기존 계약에 환자 키 없음 — 임의 채움 금지)")
    ek = encounter_key or prov.get("encounter_key")
    sv = source_version or prov.get("source_version") or ce.ontology_version
    kind = kind_of(ce.concept_type)
    ds = dstate = None
    if kind == "DIAGNOSIS":
        legacy = prov.get("diagnosis_status")
        if ce.mapping_status is not MappingStatus.EXACT_MATCH:
            ds = DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED
        elif legacy in ("CONFIRMED", "RECORDED"):
            ds = DiagnosisStatus.DIAGNOSIS_RECORDED
        elif legacy == "PROVISIONAL":
            ds = DiagnosisStatus.PHYSICIAN_SUSPECTED
        elif legacy == "RULED_OUT":
            ds = DiagnosisStatus.RULED_OUT_RECORDED
        else:
            raise ContractError("MISSING_REQUIRED_FOR_DIAGNOSIS:diagnosis_status(기존 근거에 진단 상태 기록 없음 — 임의 채움 금지)")
        dstate = DiseaseState.PAST_ONLY if (ce.assertion_status is AssertionStatus.HISTORICAL or ce.temporality == "PAST") else DiseaseState.NOT_STATED
    ts, val, unit, meth, interp = None, None, None, None, None
    if measurement is not None:
        inv = {"NOT_PERFORMED": TestStatus.NOT_PERFORMED, "PENDING": TestStatus.RESULT_PENDING}
        if measurement.status in inv:
            ts = inv[measurement.status]
        elif measurement.interpretation:
            ts, interp = TestStatus.INTERPRETED, measurement.interpretation
        else:
            ts = TestStatus.RESULT_AVAILABLE
        val, meth = measurement.value, measurement.method
        unit = measurement.unit_concept_id
        if val is not None and unit is None:
            ts = TestStatus.UNIT_UNKNOWN if ts is not TestStatus.INTERPRETED else ts
    return R1EvidenceV2(patient_key=pk, evidence_id=ce.evidence_id, source_record_key=ce.source_id, concept_id=ce.concept_id,
                        concept_type=ce.concept_type, mapping_status=ce.mapping_status, assertion_status=ce.assertion_status,
                        source_type=ce.source_type, source_version=sv, time_availability=ce.time_availability, encounter_key=ek,
                        clinical_event_key=prov.get("same_record_as"), diagnosis_status=ds, disease_state=dstate, observed_at=ce.observed_at,
                        documented_at=ce.documented_at, available_at=ce.available_at, numeric_value=val, measurement_unit=unit,
                        measurement_method=meth, reference_range=None, provenance=prov, concept_name=ce.concept_name,
                        original_concept=ce.original_concept, test_status=ts, result_interpretation=interp, temporality=ce.temporality,
                        experiencer=ce.experiencer, laterality=ce.laterality, validation_status=ce.validation_status,
                        permitted_use=ce.permitted_use, ontology_version=ce.ontology_version)


def roundtrip_equal(e: R1EvidenceV2) -> list[str]:
    """R1 → 기존 → R1 왕복 후 달라진 필드(빈 목록 = 보존)."""
    b = to_legacy(e)
    if b.evidence is None:
        return []
    back = from_legacy(b.evidence, b.measurement)
    return [f.name for f in fields(e) if getattr(e, f.name) != getattr(back, f.name)]


__all__ = ["CONTRACT_R1_VERSION", "LEGACY_CONTRACT_VERSION", "R1EvidenceV2", "DiagnosisStatus", "DiseaseState", "TestStatus", "ContractError",
           "validate", "kind_of", "disease_category", "to_legacy", "from_legacy", "roundtrip_equal", "SPEC_FIELDS", "LOCAL_ONLY_FIELDS",
           "AssertionStatus", "MappingStatus", "TimeAvailability", "ValidationStatus", "PermittedUse"]

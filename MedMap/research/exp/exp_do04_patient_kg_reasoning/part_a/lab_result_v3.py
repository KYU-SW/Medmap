"""EXP-DO-04 검사 결과 구조 LabResultV3(INTERFACES.md §1) + R1 계약 v2(R1EvidenceV2) 어댑터. md04 가 import 한다.

원칙
  - 결과 상태 6가지(FINAL·PENDING·NOT_PERFORMED·NOT_RECORDED·CANCELLED·UNINTERPRETABLE)를 서로 바꾸지 않는다(대기 ≠ 미시행 ≠ 미기록).
  - interpret(): 기준 범위(ref_low/ref_high, 출처 ref_source 필수)가 있을 때만 NORMAL/ABNORMAL_*. 없으면 NO_REFERENCE — 기준 범위를 만들지 않는다.
    연구자 기준치(01A CUTOFFS)는 기준 범위가 아니다 → ref_low/ref_high 에 넣지 않고 provenance 에 판정 결과만 보존.
  - comparable(): 검사 개념·LOINC·UCUM 단위·방법 중 하나라도 다르면(또는 단위를 확인할 수 없으면) False. 단위 환산은 하지 않는다.
  - from_r1_evidence(): R1EvidenceV2 의 모든 필드를 provenance['r1'] 에 그대로 직렬화(왕복 손실 0, to_r1_evidence 로 복원).
    R1 의 measurement_method 는 '해석 근거'(SOURCE_CATEGORY / RESEARCHER_CUTOFF)이지 검사 방법이 아니므로 method 에 넣지 않는다.
    R1 에는 LOINC·원 기준 범위 수치가 없으므로 loinc·ref_low·ref_high 는 None(추측 금지).
  - unit_ucum: 원 단위 문자열이 아래 UCUM_FROM_RAW 표와 정확히 같을 때만 채운다(UCUM 표기 규칙 — 단위 환산 아님). 그 밖은 None.
R1 코드(exp_do03a_r1/r1/contract_r1.py)는 import 만 하고 수정하지 않는다. import 시 파일 I/O 없음.
"""
from __future__ import annotations

import copy
import json
import sys
from dataclasses import dataclass, field, fields
from datetime import datetime
from enum import Enum
from pathlib import Path

HERE = Path(__file__).resolve().parent
R1_ROOT = HERE.parents[1] / "exp_do03a_r1"
ADAPTER_VERSION = "part_a.lab_result_v3/1.0"

RESULT_STATUS = ("FINAL", "PENDING", "NOT_PERFORMED", "NOT_RECORDED", "CANCELLED", "UNINTERPRETABLE")
INTERPRETATION = ("NORMAL", "ABNORMAL_HIGH", "ABNORMAL_LOW", "ABNORMAL", "NOT_INTERPRETED", "NO_REFERENCE")
NO_RESULT_STATUSES = ("PENDING", "NOT_PERFORMED", "NOT_RECORDED", "CANCELLED")
REFERENCE_INTERPRETATIONS = ("NORMAL", "ABNORMAL_HIGH", "ABNORMAL_LOW", "ABNORMAL")
# UCUM 표기(https://ucum.org/ucum — 사양 문서 기준 표기, 원본 표 미보유·미다운로드). 원 문자열과 '정확히 같을 때'만 사용.
#   01A run_dev_pilot 이 활력징후에 붙이는 고정 단위 문자열(bpm·insp/min·%·mmHg·degF)과 01A CUTOFFS 의 degC, 흔한 검사 단위 표기.
UCUM_FROM_RAW = {"%": "%", "mmHg": "mm[Hg]", "degF": "[degF]", "degC": "Cel", "bpm": "/min", "insp/min": "/min",
                 "pg/mL": "pg/mL", "ng/mL": "ng/mL", "ng/L": "ng/L", "mg/L": "mg/L", "ug/mL": "ug/mL"}


class LabResultError(ValueError):
    pass


@dataclass(frozen=True)
class LabResultV3:
    patient_id: str
    event_id: str                       # 원천 사건 식별자(같은 사건 중복 기록 판별용)
    test_concept: str                   # MM:* 또는 'LOINC:<code>' (R1 UNMAPPED:* 는 그대로 보존)
    loinc: str | None
    value: float | str | None
    unit_ucum: str | None
    unit_raw: str | None
    method: str | None
    ref_low: float | None
    ref_high: float | None
    ref_source: str | None
    result_status: str
    interpretation: str
    observed_at: datetime | None
    available_at: datetime | None
    source_doc: str | None
    provenance: dict = field(default_factory=dict)

    def __post_init__(self):
        p = validate(self)
        if p:
            raise LabResultError("; ".join(p))


def validate(r: LabResultV3) -> list[str]:
    p = []
    for k in ("patient_id", "event_id", "test_concept"):
        v = getattr(r, k)
        if v is None or not str(v).strip():
            p.append(f"MISSING_REQUIRED:{k}")
    if r.result_status not in RESULT_STATUS:
        p.append(f"BAD_RESULT_STATUS:{r.result_status}")
    if r.interpretation not in INTERPRETATION:
        p.append(f"BAD_INTERPRETATION:{r.interpretation}")
    if r.result_status in NO_RESULT_STATUSES:
        if r.value is not None:
            p.append("NO_RESULT_STATUS_WITH_VALUE")
        if r.interpretation != "NOT_INTERPRETED":
            p.append("NO_RESULT_STATUS_NEEDS_NOT_INTERPRETED")
    if r.result_status == "UNINTERPRETABLE" and r.interpretation != "NOT_INTERPRETED":
        p.append("UNINTERPRETABLE_NEEDS_NOT_INTERPRETED")
    has_ref = r.ref_low is not None or r.ref_high is not None
    if has_ref and not (r.ref_source and str(r.ref_source).strip()):
        p.append("REFERENCE_RANGE_NEEDS_SOURCE")
    if r.ref_low is not None and r.ref_high is not None and r.ref_low > r.ref_high:
        p.append("REFERENCE_RANGE_INVERTED")
    if r.interpretation in REFERENCE_INTERPRETATIONS:
        if r.result_status != "FINAL":
            p.append("INTERPRETATION_NEEDS_FINAL")
        if not has_ref and not (r.provenance or {}).get("interpretation_source"):
            p.append("INTERPRETATION_NEEDS_REFERENCE_OR_SOURCE_FLAG")
    if r.interpretation == "NO_REFERENCE" and has_ref:
        p.append("NO_REFERENCE_BUT_RANGE_GIVEN")
    if r.interpretation == "NO_REFERENCE" and r.result_status != "FINAL":
        p.append("NO_REFERENCE_NEEDS_FINAL")
    if r.loinc is not None and r.test_concept.startswith("LOINC:") and r.test_concept != f"LOINC:{r.loinc}":
        p.append("LOINC_CONCEPT_MISMATCH")
    for k in ("observed_at", "available_at"):
        v = getattr(r, k)
        if v is not None and (not isinstance(v, datetime) or v.tzinfo is None):
            p.append(f"TIME_NOT_TZ_AWARE:{k}")
    if not isinstance(r.provenance, dict):
        p.append("PROVENANCE_DICT")
    return p


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


def comparable(a: LabResultV3, b: LabResultV3) -> bool:
    """두 결과의 수치를 직접 비교해도 되는가. 검사 개념·LOINC·방법이 다르거나, UCUM 단위가 없거나 다르면 False(환산 안 함)."""
    if a.test_concept != b.test_concept or a.loinc != b.loinc or a.method != b.method:
        return False
    if a.unit_ucum is None or b.unit_ucum is None or a.unit_ucum != b.unit_ucum:
        return False
    if a.result_status != "FINAL" or b.result_status != "FINAL":
        return False
    return _num(a.value) is not None and _num(b.value) is not None


def interpret(r: LabResultV3) -> str:
    """기준 범위가 있을 때만 NORMAL/ABNORMAL_HIGH/ABNORMAL_LOW. 범위 없음 → NO_REFERENCE. 결과 없음·해석 불가·수치 아님 → NOT_INTERPRETED."""
    if r.result_status != "FINAL":
        return "NOT_INTERPRETED"
    v = _num(r.value)
    if r.ref_low is None and r.ref_high is None:
        return "NO_REFERENCE" if v is not None else "NOT_INTERPRETED"
    if v is None or not r.ref_source:
        return "NOT_INTERPRETED"
    if r.ref_low is not None and v < r.ref_low:
        return "ABNORMAL_LOW"
    if r.ref_high is not None and v > r.ref_high:
        return "ABNORMAL_HIGH"
    return "NORMAL"


# ── R1 계약 v2 어댑터 ───────────────────────────────────────────────────────────────────────
def _r1c():
    if str(R1_ROOT) not in sys.path:
        sys.path.insert(0, str(R1_ROOT))
    from r1 import contract_r1 as C      # 읽기 전용 import
    return C


_ENUM_FIELDS = {"mapping_status": "MappingStatus", "assertion_status": "AssertionStatus", "time_availability": "TimeAvailability",
                "diagnosis_status": "DiagnosisStatus", "disease_state": "DiseaseState", "test_status": "TestStatus",
                "validation_status": "ValidationStatus", "permitted_use": "PermittedUse"}
_TIME_FIELDS = ("observed_at", "documented_at", "available_at", "decision_time")


def _ser(v):
    if isinstance(v, Enum):
        return {"__enum__": type(v).__name__, "value": v.value}
    if isinstance(v, datetime):
        return {"__datetime__": v.isoformat()}
    if isinstance(v, tuple):
        return {"__tuple__": [_ser(x) for x in v]}
    if isinstance(v, dict):
        return {"__dict__": {k: _ser(x) for k, x in v.items()}}
    if isinstance(v, list):
        return [_ser(x) for x in v]
    return v


def _de(v):
    C = _r1c()
    if isinstance(v, dict):
        if "__enum__" in v:
            return getattr(C, v["__enum__"])(v["value"])
        if "__datetime__" in v:
            return datetime.fromisoformat(v["__datetime__"])
        if "__tuple__" in v:
            return tuple(_de(x) for x in v["__tuple__"])
        if "__dict__" in v:
            return {k: _de(x) for k, x in v["__dict__"].items()}
    if isinstance(v, list):
        return [_de(x) for x in v]
    return v


_TS_TO_STATUS = {"NOT_PERFORMED": "NOT_PERFORMED", "RESULT_PENDING": "PENDING", "PERFORMED_NO_RESULT": "NOT_RECORDED",
                 "RESULT_AVAILABLE": "FINAL", "INTERPRETED": "FINAL", "REFERENCE_CRITERIA_UNKNOWN": "FINAL",
                 "UNIT_UNKNOWN": "UNINTERPRETABLE", "INTERPRETATION_CONDITIONS_INSUFFICIENT": "UNINTERPRETABLE"}
_SRC_INTERP = {"ABNORMAL": "ABNORMAL", "NORMAL": "NORMAL", "HIGH": "ABNORMAL_HIGH", "LOW": "ABNORMAL_LOW", "POSITIVE": "ABNORMAL",
               "NEGATIVE": "NORMAL"}


def from_r1_evidence(ev) -> LabResultV3:
    """R1EvidenceV2 → LabResultV3. 정보 손실 없음: R1 전체 필드를 provenance['r1'] 에 직렬화한다."""
    C = _r1c()
    if not isinstance(ev, C.R1EvidenceV2):
        raise LabResultError("R1EvidenceV2 만 받는다")
    r1 = {f.name: _ser(getattr(ev, f.name)) for f in fields(ev)}
    prov = {"adapter": ADAPTER_VERSION, "r1_contract_version": C.CONTRACT_R1_VERSION, "r1": r1,
            "r1_reference_range_text": ev.reference_range, "r1_interpretation_basis": ev.measurement_method}
    ts = ev.test_status.value if ev.test_status is not None else None
    if ts is None:
        # 검사 상태가 없는 소견(예: ECG_AF 원천 범주 PRESENT): 명목 결과로만 옮긴다(수치·해석 없음)
        st = "FINAL" if ev.assertion_status.value in ("PRESENT", "ABSENT") else "UNINTERPRETABLE"
        value = ev.assertion_status.value if st == "FINAL" else None
        prov["value_kind"] = "NOMINAL_ASSERTION"
    else:
        st = _TS_TO_STATUS[ts]
        value = ev.numeric_value if st not in NO_RESULT_STATUSES else None
        prov["value_kind"] = "NUMERIC" if value is not None else "NONE"
    interp = "NOT_INTERPRETED"
    if st == "FINAL" and ts is not None:
        basis = ev.measurement_method or ""
        if ts == "INTERPRETED" and basis.startswith("SOURCE_CATEGORY") and ev.result_interpretation in _SRC_INTERP:
            interp = _SRC_INTERP[ev.result_interpretation]
            prov["interpretation_source"] = f"SOURCE_FLAG:{basis}:{ev.result_interpretation}"
        else:
            if ts == "INTERPRETED":
                prov["researcher_cutoff_judgment"] = {"result_interpretation": ev.result_interpretation, "basis": basis,
                                                      "cutoff_text": ev.reference_range,
                                                      "note": "연구자 기준치 판정 — 기준 범위 아님(LabResultV3 해석에 쓰지 않음)"}
            interp = "NO_REFERENCE" if _num(value) is not None else "NOT_INTERPRETED"
    unit_raw = ev.measurement_unit
    unit_ucum = UCUM_FROM_RAW.get(unit_raw) if unit_raw is not None else None
    if unit_ucum is not None:
        prov["unit_ucum_source"] = "UCUM_STRING_RULE(part_a UCUM_FROM_RAW — 정확 일치 표기만, 환산 없음)"
    return LabResultV3(patient_id=ev.patient_key, event_id=ev.clinical_event_key or ev.source_record_key,
                       test_concept=ev.test_concept_id or ev.concept_id, loinc=None, value=value, unit_ucum=unit_ucum, unit_raw=unit_raw,
                       method=None, ref_low=None, ref_high=None, ref_source=None, result_status=st, interpretation=interp,
                       observed_at=ev.observed_at, available_at=ev.available_at, source_doc=ev.source_record_key, provenance=prov)


def to_r1_evidence(r: LabResultV3):
    """from_r1_evidence 의 역(provenance['r1'] 에서 R1EvidenceV2 를 그대로 복원). 'r1' 블록이 없으면 거부(임의 채움 금지)."""
    C = _r1c()
    blk = (r.provenance or {}).get("r1")
    if blk is None:
        raise LabResultError("provenance['r1'] 없음 — R1 근거로 복원할 수 없음")
    kw = {k: _de(copy.deepcopy(v)) for k, v in blk.items()}
    return C.R1EvidenceV2(**kw)


def to_json(r: LabResultV3) -> str:
    d = {f.name: getattr(r, f.name) for f in fields(r)}
    for k in ("observed_at", "available_at"):
        d[k] = d[k].isoformat() if d[k] else None
    return json.dumps(d, ensure_ascii=False, sort_keys=True)


__all__ = ["LabResultV3", "LabResultError", "RESULT_STATUS", "INTERPRETATION", "UCUM_FROM_RAW", "validate", "comparable", "interpret",
           "from_r1_evidence", "to_r1_evidence", "to_json"]

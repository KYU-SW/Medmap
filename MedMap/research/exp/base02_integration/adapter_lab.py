"""어댑터 C: TRACK B 검사 결과(medmap-lab-observation-v0, lab_results.LabObservation) → 통합 근거(보존·대응) + 엔진 검사 사건(md04 Event RAW:<개념>).

TRACK B 코드는 import 만(검증 validate·시점 투영 as_of 그대로 사용). 상태 대응(의미 보존):
  INDETERMINATE + 수치 → RESULTED(값·단위 보존, 해석 전) → Event PRESENT(값) — 해석은 엔진 검사 해석 계층(lab_concepts)이 한다
  INDETERMINATE(수치 없음) → INDETERMINATE → Event UNINTERPRETABLE
  POSITIVE / NEGATIVE(정성) → R1 INTERPRETED(SOURCE_CATEGORY:LAB_V0_STATE) — 엔진 사건은 만들지 않음(정성 판정 개념 대응 없음: QUALITATIVE_NOT_ENGINE_MAPPED)
  PENDING → RESULT_PENDING → Event PENDING / NOT_PERFORMED → NOT_PERFORMED → Event NOT_PERFORMED / NOT_RECORDED → NOT_RECORDED → Event NOT_RECORDED
시각: collected_at = 관측, result_available_at = 가용, ordered_at = provenance. 검사 코드가 04A 검사 개념에 없으면 미매핑 보존(엔진 사건 없음).
"""
from __future__ import annotations

import sys
from datetime import timezone

import b02paths as _paths
import mapping_tables as M
import ucontract as U
from contract import MappingStatus as MS
from r1.contract_r1 import TestStatus

sys.path.insert(0, str(_paths.TRACK_B_MAPPINGS.parent))
import lab_results as LR  # noqa: E402  (TRACK B, 읽기 전용)

SOURCE_VERSION = f"TRACK B {LR.LAB_SCHEMA_VERSION}"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def specimen_event_key(patient_key: str, test_code: str, collected_at, specimen_key: str | None = None) -> str | None:
    """BASE-03 D4: 같은 실제 검사(같은 검체)를 가리키는 사건 키. 검체 번호가 있으면 그것, 없으면 (환자·검사 코드·채취 시각 UTC).
    채취 시각이 없으면 None(같은 검체 판정 불가 → 보고 id 로 남김, 합치지 않음). 같은 키 = 중복 보고, 다른 키 = 실제 반복 검사."""
    if specimen_key:
        return f"specimen:{patient_key}:{specimen_key}:{test_code}"
    if collected_at is None:
        return None
    return f"specimen:{patient_key}:{test_code}:{collected_at.astimezone(timezone.utc).isoformat()}"


def convert(obs_dict: dict, *, patient_key: str, encounter_key: str | None, record_id: str, as_of=None, specimen_key: str | None = None):
    """반환 (R1 근거 1건, 엔진 Event 또는 None). as_of 가 주어지면 TRACK B as_of 투영을 먼저 적용(미래 결과 제거, 음성으로 바꾸지 않음)."""
    from md04.patient import Event
    o = LR.LabObservation.from_dict({k: v for k, v in obs_dict.items() if k != "specimen_id"})   # specimen_id 는 BASE-03 확장 키(TRACK B 형식 밖)
    if as_of is not None:
        o = LR.as_of(o, as_of)
    concept, why = M.lab_concept_of(o.test_code)
    num = _num(o.value)
    st = {"PENDING": "RESULT_PENDING", "NOT_PERFORMED": "NOT_PERFORMED", "NOT_RECORDED": "NOT_RECORDED"}.get(o.state)
    interp = None
    if st is None:
        if o.state == "INDETERMINATE":
            st = "RESULTED" if num is not None else "INDETERMINATE"
        else:
            st, interp = "RESULTED", o.state                     # POSITIVE / NEGATIVE
    raw = {k: getattr(o, k) for k in ("test_code", "state", "value", "unit", "reference_range", "source")}
    raw = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in raw.items()}
    prov = {"ordered_at": o.ordered_at.isoformat() if o.ordered_at else None, "lab_concept_basis": why, "v0_state": o.state}
    cek = specimen_event_key(patient_key, concept or o.test_code, o.collected_at, specimen_key or obs_dict.get("specimen_id")) or record_id   # BASE-03 D4(이전: record_id)
    common = dict(patient_key=patient_key, encounter_key=encounter_key, evidence_id=record_id, source_record_key=record_id, clinical_event_key=cek,
                  source_type="LAB_RESULT_V0", source_version=SOURCE_VERSION, observed_at=o.collected_at, available_at=o.result_available_at,
                  source_raw=raw)
    ts = TestStatus.INTERPRETED if interp else None
    if st == "NOT_RECORDED":
        ts = TestStatus.NOT_PERFORMED          # R1 검사 상태에 '기록 없음'이 없음 → NOT_PERFORMED(정의: 시행 기록 없음, 음성 아님) + info_state NOT_RECORDED 로 구분 보존
    if concept is None:
        e = U.make(concept_id=U.unmapped_id("LAB_CODE", o.test_code), concept_type="LaboratoryTest", mapping=MS.UNMAPPED, info_state=st,
                   usability="PRESERVED_ONLY", mapping_basis=why, numeric_value=num if st == "RESULTED" else None, unit=o.unit if st == "RESULTED" else None,
                   reference_range=o.reference_range, test_status=ts if ts else (TestStatus.UNIT_UNKNOWN if st == "RESULTED" and num is not None and not o.unit else None),
                   result_interpretation=interp, method="SOURCE_CATEGORY:LAB_V0_STATE" if interp else None, extra_provenance=prov, **common)
        return e, None
    unit_unknown = st == "RESULTED" and num is not None and not o.unit
    e = U.make(concept_id=f"LAB:{concept}", concept_type="LaboratoryTest", mapping=MS.EXACT_MATCH, info_state=st,
               usability="ENGINE_LAB_EVENT" if (num is not None or st in ("RESULT_PENDING", "NOT_PERFORMED", "NOT_RECORDED", "INDETERMINATE")) and not interp
               else "STANDARD_ONLY", mapping_basis=f"04A lab_concepts {why}", numeric_value=num if st == "RESULTED" else None,
               unit=None if unit_unknown else (o.unit if st == "RESULTED" else None), reference_range=o.reference_range,
               test_status=TestStatus.UNIT_UNKNOWN if unit_unknown else ts, result_interpretation=interp,
               method="SOURCE_CATEGORY:LAB_V0_STATE" if interp else None,
               extra_provenance={**prov, **({"qualitative": "QUALITATIVE_NOT_ENGINE_MAPPED"} if interp else {})}, **common)
    if interp:
        return e, None
    est = {"RESULTED": "PRESENT", "INDETERMINATE": "UNINTERPRETABLE", "RESULT_PENDING": "PENDING", "NOT_PERFORMED": "NOT_PERFORMED",
           "NOT_RECORDED": "NOT_RECORDED"}[st]
    ev = Event(f"{record_id}:raw", patient_key, f"RAW:{concept}", est, kind="LAB", observed_at=o.collected_at, available_at=o.result_available_at,
               value=num if est == "PRESENT" else None, unit=o.unit if est == "PRESENT" else None, source_doc="LAB_RESULT_V0", source_event_key=record_id,
               provenance=(("lab_concept", concept), ("source_row_key", record_id), ("test_code", o.test_code), ("v0_state", o.state),
                           ("evidence_id", record_id)) + ((("ref_range_text", o.reference_range),) if o.reference_range else ()))
    return e, ev

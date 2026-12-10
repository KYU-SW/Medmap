"""BASE-03 어댑터: 소변량·체중(간호 기록)·신대체요법·조영 예정/시행·약물 노출 표지(주문·시행 기록) → 통합 근거(R1EvidenceV2) + 엔진 사건.
BASE-02 어댑터와 같은 공통 함수(ucontract.make)만 쓴다. 관측·기록·가용 시각 분리: observed_at(측정·시행 시각), documented_at(기록 시각, provenance), available_at(가용 시각).
소변량은 간격(시작·끝)과 부피(mL)를 보존한다 — 시간당 체중당 값은 해석 확장이 계산(원 값을 바꾸지 않음)."""
from __future__ import annotations

from datetime import datetime

import b03paths  # noqa: F401
import ucontract as U
from contract import MappingStatus as MS

SV = "base03 adapter_renal v1(합성 형식)"
FLAG_LITERALS = {"KRT_INITIATED": ("krt_initiated", "Procedure", "PROCEDURE"),
                 "IODINATED_CONTRAST_ADMINISTERED": ("iodinated_contrast_administered", "Procedure", "PROCEDURE"),
                 "IODINATED_CONTRAST_PLANNED": ("iodinated_contrast_planned", "Procedure", "PROCEDURE"),
                 "IODINATED_CONTRAST_PLANNED_IV": ("iodinated_contrast_planned_iv", "Procedure", "PROCEDURE"),
                 "GADOLINIUM_CONTRAST_PLANNED": ("gadolinium_contrast_planned", "Procedure", "PROCEDURE"),
                 "NEPHROTOXIC_DRUG_EXPOSURE": ("nephrotoxic_drug_exposure", "Medication", "MEDICATION"),
                 "ON_METFORMIN": ("on_metformin", "Medication", "MEDICATION"),
                 # BASE-04 G5: 원인 의심 표지(의사·차트가 기록한 '검토 중인 원인' — 원인 확정 아님)
                 "CAUSE_SUSPECTED_KIDNEY_HYPOPERFUSION": ("cause_suspected_kidney_hypoperfusion", "ClinicalFinding", "FINDING"),
                 "CAUSE_SUSPECTED_INTRINSIC_KIDNEY_DISEASE": ("cause_suspected_intrinsic_kidney_disease", "ClinicalFinding", "FINDING"),
                 "CAUSE_SUSPECTED_URINARY_OBSTRUCTION": ("cause_suspected_urinary_obstruction", "ClinicalFinding", "FINDING")}


def _dt(v):
    return datetime.fromisoformat(v) if isinstance(v, str) else v


def urine_output(d: dict, *, patient_key, encounter_key, record_id):
    from md04.patient import Event
    s, t, av = _dt(d["interval_start"]), _dt(d["interval_end"]), _dt(d.get("available_at") or d["interval_end"])
    e = U.make(patient_key=patient_key, encounter_key=encounter_key, evidence_id=record_id, source_record_key=record_id, clinical_event_key=f"uo:{patient_key}:{s.isoformat()}:{t.isoformat()}",
               source_type="CLINICAL_CHART", source_version=SV, concept_id="LAB:URINE_OUTPUT", concept_type="PhysiologicalMeasurement", mapping=MS.EXACT_MATCH,
               info_state="RESULTED", source_raw=dict(d), usability="ENGINE_LAB_EVENT", mapping_basis="BASE-03 신기능 개념", observed_at=t, available_at=av,
               numeric_value=float(d["volume_ml"]), unit="mL", extra_provenance={"interval_start": s.isoformat(), "interval_end": t.isoformat(),
                                                                                  "documented_at": d.get("documented_at")})
    ev = Event(f"{record_id}:raw", patient_key, "RAW:URINE_OUTPUT", "PRESENT", kind="VITAL", observed_at=t, available_at=av, value=float(d["volume_ml"]), unit="mL",
               source_doc="CLINICAL_CHART", source_event_key=record_id,
               provenance=(("evidence_id", record_id), ("interval_start", s.isoformat()), ("interval_end", t.isoformat())))
    return e, ev


def weight(d: dict, *, patient_key, encounter_key, record_id):
    from md04.patient import Event
    t, av = _dt(d["measured_at"]), _dt(d.get("available_at") or d["measured_at"])
    unit = d.get("unit")
    e = U.make(patient_key=patient_key, encounter_key=encounter_key, evidence_id=record_id, source_record_key=record_id, clinical_event_key=record_id,
               source_type="CLINICAL_CHART", source_version=SV, concept_id="LAB:BODY_WEIGHT", concept_type="PhysiologicalMeasurement", mapping=MS.EXACT_MATCH,
               info_state="RESULTED", source_raw=dict(d), usability="ENGINE_LAB_EVENT", mapping_basis="BASE-03 신기능 개념", observed_at=t, available_at=av,
               numeric_value=float(d["value"]), unit=unit)
    ev = Event(f"{record_id}:raw", patient_key, "RAW:BODY_WEIGHT", "PRESENT", kind="VITAL", observed_at=t, available_at=av, value=float(d["value"]), unit=unit,
               source_doc="CLINICAL_CHART", source_event_key=record_id, provenance=(("evidence_id", record_id),))
    return e, ev


def flag(kind: str, d: dict, *, patient_key, encounter_key, record_id):
    """시술·조영·약물 표지. status PRESENT/ABSENT(기록된 부재)만 — 미기록은 사건을 만들지 않는다(미확인)."""
    from md04.patient import Event
    lit, ctype, ekind = FLAG_LITERALS[kind]
    t, av = _dt(d["at"]), _dt(d.get("available_at") or d["at"])
    st = d.get("status", "PRESENT")
    e = U.make(patient_key=patient_key, encounter_key=encounter_key, evidence_id=record_id, source_record_key=record_id, clinical_event_key=record_id,
               source_type="ORDER_RECORD", source_version=SV, concept_id=U.unmapped_id("B03_FLAG", kind), concept_type=ctype, mapping=MS.UNMAPPED,
               info_state="PRESENT" if st == "PRESENT" else "ABSENT", source_raw=dict(d), usability="PRESERVED_ONLY", mapping_basis="엔진 literal 직접 사건(표준 코드 없음)",
               observed_at=t, available_at=av, extra_provenance={"engine_literal": lit})
    ev = Event(f"{record_id}:flag", patient_key, lit, st, kind=ekind, observed_at=t, available_at=av, source_doc="ORDER_RECORD", source_event_key=record_id,
               provenance=(("evidence_id", record_id), ("flag_kind", kind)) + ((("classification_basis", d["classification_basis"]),) if d.get("classification_basis") else ()))
    return e, ev

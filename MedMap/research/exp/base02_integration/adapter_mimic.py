"""어댑터 D: 기존 MIMIC 사건 → 통합 근거.

MIMIC 실데이터 경로에는 두 종류 입력이 있다(둘 다 기존 코드 재사용):
  (1) 01A 형식 행(StructCase.rows) → 기존 03A-R1 convert_case(asof_item_to_r1) 가 이미 R1EvidenceV2 를 만든다 — 이 모듈은 새로 만들지 않고 그 결과를 쓴다.
  (2) v3 추출기 추가 사건(md04 Event: RAW:<검사>, RAW:DBP, 주호소 문맥 부정 MM:CC_*) → event_to_r1(보존·대응) / r1_to_event(왕복 복원).
event_to_r1 은 원 Event 필드 전부를 provenance['md04_event'] 에 보존한다 → r1_to_event 로 무손실 복원(시험으로 확인).
"""
from __future__ import annotations

from datetime import datetime

import b02paths  # noqa: F401
import ucontract as U
from contract import MappingStatus as MS
from r1.contract_r1 import TestStatus

SOURCE_VERSION = "MIMIC-IV 3.1 hosp + ED 2.2 via EXP-DO-04-R1 v3 extractor (md04 Event)"
EV_FIELDS = ("event_id", "patient_id", "concept", "status", "kind", "temporality", "observed_at", "available_at", "source_doc", "source_event_key", "value",
             "unit", "method", "ref_low", "ref_high", "hyp_origin", "provenance")
LAB_STATE = {"PRESENT": "RESULTED", "PENDING": "RESULT_PENDING", "UNINTERPRETABLE": "INDETERMINATE", "NOT_PERFORMED": "NOT_PERFORMED",
             "NOT_RECORDED": "NOT_RECORDED", "ABSENT": "NOT_RECORDED", "UNCERTAIN": "INDETERMINATE"}
FINDING_STATE = {"PRESENT": "PRESENT", "ABSENT": "ABSENT", "UNCERTAIN": "UNCERTAIN", "NOT_RECORDED": "NOT_RECORDED", "PENDING": "UNCERTAIN",
                 "UNINTERPRETABLE": "UNCERTAIN", "NOT_PERFORMED": "NOT_RECORDED"}


def _ser(v):
    if isinstance(v, datetime):
        return {"__dt__": v.isoformat()}
    if isinstance(v, tuple):
        return {"__tuple__": [_ser(x) for x in v]}
    return v


def _de(v):
    if isinstance(v, dict) and "__dt__" in v:
        return datetime.fromisoformat(v["__dt__"])
    if isinstance(v, dict) and "__tuple__" in v:
        return tuple(_de(x) for x in v["__tuple__"])
    if isinstance(v, list):
        return tuple(_de(x) for x in v)
    return v


def event_to_r1(e, encounter_key: str | None = None):
    pv = dict(e.provenance or ())
    raw = {f: _ser(getattr(e, f)) for f in EV_FIELDS}
    common = dict(patient_key=e.patient_id, encounter_key=encounter_key, evidence_id=f"mimic:{e.event_id}", source_record_key=pv.get("source_row_key") or e.event_id,
                  clinical_event_key=e.source_event_key or pv.get("source_row_key") or e.event_id, source_type="MIMIC_V3_EVENT", source_version=SOURCE_VERSION,
                  observed_at=e.observed_at, available_at=e.available_at, source_raw=e.concept, extra_provenance={"md04_event": raw})
    c = e.concept
    if e.kind in ("LAB", "VITAL") and c.startswith("RAW:"):
        lc = pv.get("lab_concept") or c[4:]
        st = LAB_STATE.get(e.status, "INDETERMINATE")
        num = e.value if isinstance(e.value, (int, float)) else None
        unit_unknown = st == "RESULTED" and num is not None and not e.unit
        rr = f"{e.ref_low}-{e.ref_high}" if (e.ref_low is not None or e.ref_high is not None) else None
        return U.make(concept_id=f"LAB:{lc}", concept_type="LaboratoryTest" if e.kind == "LAB" else "PhysiologicalMeasurement", mapping=MS.EXACT_MATCH,
                      info_state=st, usability="ENGINE_LAB_EVENT", mapping_basis="v3 extractor lab_concept", numeric_value=num if st == "RESULTED" else None,
                      unit=None if unit_unknown else (e.unit if st == "RESULTED" else None), reference_range=rr, method=e.method,
                      test_status=TestStatus.UNIT_UNKNOWN if unit_unknown else (TestStatus.NOT_PERFORMED if st == "NOT_RECORDED" else None), **common)
    if c.startswith("MM:") or c.startswith("-MM:"):
        neg = c.startswith("-")
        st = "ABSENT" if neg and e.status == "PRESENT" else FINDING_STATE.get(e.status, "UNCERTAIN")
        if e.temporality == "HISTORICAL":
            st = "PAST"
        return U.make(concept_id=c.lstrip("-"), concept_type="Symptom", mapping=MS.EXACT_MATCH, info_state=st, usability="ENGINE_INPUT",
                      mapping_basis="v3 extractor engine concept", **common)
    return U.make(concept_id=U.unmapped_id("MIMIC_EVENT", c), concept_type="ClinicalFinding", mapping=MS.UNMAPPED,
                  info_state=FINDING_STATE.get(e.status, "UNCERTAIN"), usability="PRESERVED_ONLY", mapping_basis="엔진·표준 개념 대응 없음", **common)


def r1_to_event(r):
    """event_to_r1 로 만든 근거 → 원 md04 Event(무손실 복원). 다른 원천 근거는 None."""
    from md04.patient import Event
    raw = r.provenance.get("md04_event")
    if raw is None:
        return None
    kw = {f: _de(raw[f]) for f in EV_FIELDS}
    kw["provenance"] = tuple(tuple(x) if isinstance(x, (list, tuple)) else x for x in (kw["provenance"] or ()))
    return Event(**kw)

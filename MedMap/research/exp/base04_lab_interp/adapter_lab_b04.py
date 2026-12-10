"""어댑터 C 확장(BASE-04): BASE-02 adapter_lab.convert 를 먼저 그대로 호출하고, 04A 검사 개념표에 없어 엔진 사건이 만들어지지 않은 검사 중
BASE-04 카탈로그가 아는 검사(요 딥스틱·요 침사·전해질·혈액가스 등)만 통합 근거를 LAB:<개념> EXACT 로 다시 만들고 원값 사건(RAW:<개념>)을 만든다.
값 해석은 하지 않는다(검사 결과 계약 normalize 가 엔진 입력 전에 한다). 원본 dict·원 근거 형식은 그대로(새 계약 없음)."""
from __future__ import annotations

from dataclasses import replace

import b04paths  # noqa: F401
import adapter_lab as AL
import labresult_b04 as LR
from contract import MappingStatus as MS


def convert(obs_dict: dict, *, patient_key: str, encounter_key: str | None, record_id: str, as_of=None, specimen_key: str | None = None):
    EXT = ("test_name", "specimen", "method")                 # BASE-04 확장 키(TRACK B 형식 밖) — 원 어댑터에는 떼고 넘긴다
    base = {k: v for k, v in obs_dict.items() if k not in EXT}
    e, ev = AL.convert(base, patient_key=patient_key, encounter_key=encounter_key, record_id=record_id, as_of=as_of, specimen_key=specimen_key)
    if ev is not None:
        if obs_dict.get("method") or obs_dict.get("specimen"):
            ev = replace(ev, method=obs_dict.get("method") or ev.method,
                         provenance=tuple(ev.provenance or ()) + tuple((k, obs_dict[k]) for k in ("method", "specimen") if obs_dict.get(k)))
        return e, ev
    cid, basis, mismatch = LR.concept_of(code=obs_dict.get("test_code"), name=obs_dict.get("test_name"))
    if not cid or mismatch:
        return e, None
    from md04.patient import Event
    o = AL.LR.LabObservation.from_dict({k: v for k, v in obs_dict.items() if k not in ("specimen_id", "test_name", "specimen", "method")})
    state = {"PENDING": "PENDING", "NOT_PERFORMED": "NOT_PERFORMED", "NOT_RECORDED": "NOT_RECORDED"}.get(o.state)
    est = state or "PRESENT"
    e2 = replace(e, concept_id=f"LAB:{cid}", mapping_status=MS.EXACT_MATCH,
                 provenance={**e.provenance, "usability": "ENGINE_LAB_EVENT", "mapping_basis": f"BASE-04 lab catalog ({basis})", "b04_catalog_concept": cid})
    ev = Event(f"{record_id}:raw", patient_key, f"RAW:{cid}", est, kind="LAB", observed_at=o.collected_at, available_at=o.result_available_at,
               value=o.value if est == "PRESENT" else None, unit=o.unit if est == "PRESENT" else None, method=obs_dict.get("method"),
               source_doc="LAB_RESULT_V0", source_event_key=e.clinical_event_key or record_id,
               provenance=(("lab_concept", cid), ("source_row_key", record_id), ("test_code", o.test_code), ("v0_state", o.state), ("evidence_id", record_id),
                           ("specimen", obs_dict.get("specimen")), ("catalog_basis", basis)))
    return e2, ev

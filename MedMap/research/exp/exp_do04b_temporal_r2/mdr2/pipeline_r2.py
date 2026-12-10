"""[R2 = mdtemp.pipeline_t 본문, 기록 계층만 R2Record] 원 사건 → TemporalRecord(시점별 유효 사건) → labs_v3(유효 검사 사건만, 가용 시점은 시간 정책 값) → 시간 조건 파생 → 최종 TemporalRecord.
검사 해석에는 시간 정책상 유효한 LAB·VITAL 사건만 넘긴다(미확인 자리표시·미래·철회·정정 대상은 넘기지 않음). 원 사건은 최종 기록에 그대로 둔다."""
from __future__ import annotations

from dataclasses import replace

from md04.patient import PatientRecord
from md04bfix import labs_v3 as L3


from mdtemp.record_t import availability
from mdtemp import timecond as TC
from .record_r2 import R2Record as TemporalRecord


def interpret(raw, time_spec=None):
    tr = TemporalRecord(raw.patient_id, raw.as_of, tuple(raw.events))
    clean = []
    for e in tr.usable():
        if e.status == "UNCERTAIN" and e.event_id in tr.uncertain_reasons:
            continue
        o = tr._orig[e.event_id]
        if o.kind in ("LAB", "VITAL"):
            clean.append(replace(o, available_at=availability(o),
                                 provenance=tuple((k, v) for k, v in o.provenance
                                                  if k not in ("supersedes", "retracted", "retracted_at", "documented_at", "corrected_at"))))
    lab_rec, audit, reg, _excl, issues = L3.interpret(PatientRecord(raw.patient_id, raw.as_of, tuple(clean)))
    derived = [e for e in lab_rec.events if e.event_id in reg]
    mid = TemporalRecord(raw.patient_id, raw.as_of, tuple(raw.events) + tuple(derived))
    states = TC.evaluate(mid, time_spec or [])
    final = TemporalRecord(raw.patient_id, raw.as_of, tuple(raw.events) + tuple(derived) + tuple(TC.derived_events(mid, states)))
    final.lab_registry, final.time_states, final.lab_issues = reg, states, issues
    return final

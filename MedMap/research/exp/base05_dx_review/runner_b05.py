"""BASE-05 사례 실행기: 사례 → 엔진(K_B05 기본) → 진단 검토. 환자 혼입은 통합 계층(merge·bridge)이 중단 → BLOCKED_PATIENT_MIX 로 반환."""
from __future__ import annotations

from datetime import timedelta

import b05paths  # noqa: F401
import cases_b05 as C
import dx_review_b05 as DR
import engine_b05 as E5

_CX = {}


def cx_for(case=None, **kw):
    key = (case or {}).get("extra_module") or "DEFAULT"
    if key not in _CX:
        extra = [C.indirect_module()] if key == "INDIRECT_SELF_SUPPORT" else []
        _CX[key] = E5.context(extra_modules=extra, **kw)
    return _CX[key]


def run_case(case: dict, T, *, kb_key="K_B05", pk="P1", wds_override=None):
    import merge as MG
    cx = cx_for(case)
    evs, labs, ws = C.build(case, pk)
    if wds_override is not None:
        ws = wds_override
    try:
        r = E5.run(cx, patient_key=pk, T=T, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=case.get("demo", C.DEMO), encounter_key="E1", kb_key=kb_key)
    except MG.PatientMixError as ex:
        return {"status": "BLOCKED_PATIENT_MIX", "reason": str(ex)}, None
    v = DR.review(cx, r, ws, T)
    v["status"] = "OK"
    return v, r


def at_offsets(case):
    return [C.T0 - timedelta(hours=h) for h in case.get("T", [0])]

"""BASE-06 사례 실행기: 사례(cases_b05 형식) → 엔진(K_B06 기본) → 진단 검토(review_b06). extra_items = 가정 입력(조건부 판단 변화 평가 전용 — 실제 환자 정보 아님)."""
from __future__ import annotations

from datetime import timedelta

import b06paths  # noqa: F401
import cases_b05 as C
import cases_b06 as C6
import engine_b06 as E6
import review_b06 as RV
import test_modules_b06 as TM

_CX = {}


def cx_for(case=None, **kw):
    key = (case or {}).get("extra_module") or "DEFAULT"
    if key not in _CX:
        extra = {"INDIRECT_SELF_SUPPORT": [C.indirect_module()], "B06_PATHS": TM.modules()}.get(key, [])
        _CX[key] = E6.context(extra_modules=extra, **kw)
    return _CX[key]


def run_case(case: dict, T, *, kb_key="K_B06", pk="P1", extra_items=()):
    import merge as MG
    cx = cx_for(case)
    c = dict(case)
    c["items"] = list(case["items"]) + list(extra_items)
    evs, labs, ws = C6.build(c, pk)
    try:
        r = E6.run(cx, patient_key=pk, T=T, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=case.get("demo", C.DEMO), encounter_key="E1", kb_key=kb_key)
    except MG.PatientMixError as ex:
        return {"status": "BLOCKED_PATIENT_MIX", "reason": str(ex)}, None
    v = RV.review(cx, r, ws, T)
    v["status"] = "OK"
    return v, r


def at_offsets(case):
    return [C.T0 - timedelta(hours=h) for h in case.get("T", [0])]

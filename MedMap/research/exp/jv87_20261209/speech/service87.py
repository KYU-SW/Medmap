"""87회차: 의사 발화(음성 인식 결과 문자열) → 파싱 → (환자 기록 결합) → 판단 검증 엔진 → 결과."""
from __future__ import annotations

import time

from . import parse87 as P


def build_case(text, record_obs=None, at=None, case_id="U1"):
    c = P.parse(text, at=at)
    if record_obs:
        c = P.merge_record(c, record_obs)
    case = {"case_id": case_id, "judgment": c["judgment"], "observations": c["observations"], "source": "DOCTOR_UTTERANCE"}
    if case["judgment"] and case["judgment"].get("disease_code") and not case["judgment"].get("disease_cid"):
        case["judgment"]["disease_text"] = case["judgment"]["disease_text"]
    return case, c


def verify_utterance(text, record_obs=None, at=None, policy="T2", **kw):
    from jv import pipeline
    t0 = time.perf_counter()
    case, parsed = build_case(text, record_obs, at)
    t1 = time.perf_counter()
    if not case["judgment"]:
        return {"status": "NO_JUDGMENT_IN_UTTERANCE", "parsed": parsed, "timing_ms": {"parse": (t1 - t0) * 1000}}
    r = pipeline.verify_full(case, policy=policy, **kw)
    t2 = time.perf_counter()
    return {"status": "OK", "parsed": parsed, "case": case, "result": r, "timing_ms": {"parse": (t1 - t0) * 1000, "verify": (t2 - t1) * 1000}}

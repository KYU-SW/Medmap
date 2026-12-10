"""eGFR 계산(BASE-04 G6 수정): 기존 CKD-EPI 2021 계산기(exp_do07 lib_07.egfr_ckd_epi_2021 — NKF 계수, 수정 없음)를 그대로 쓰고,
앞단에서 크레아티닌을 검사 결과 계약(labresult_b04)으로 정규화(μmol/L → mg/dL, KDIGO 수치쌍 근거)한 값을 넣는다.
계산 불가(나이 없음·18세 미만·연령 비식별 ≥91·성별 없음·값 잘못됨·단위 불명)는 사유와 함께 계산하지 않는다. 계산값 = 파생 검사(원 크레아티닌 사건 id 보존).
선택(검사실 보고 대 계산)은 renal_interp.select_egfr(BASE-04 G1 수정)."""
from __future__ import annotations

from collections import Counter

import b04paths  # noqa: F401
import labresult_b04 as LR

CALC_METHOD = "CALC_CKD-EPI_2021(lib_07, NKF 2021 계수)"


def egfr_events(labs, age, capped, sex):
    """bridge.run_engine 의 egfr_fn 자리(R7.egfr_events 와 같은 서명). 반환 (사건 목록, 사유 Counter)."""
    from md04.patient import Event
    import lib_07 as L
    out, why = [], Counter()
    for e in labs:
        if e.concept != "RAW:CREATININE" or e.status != "PRESENT":
            continue
        p = dict(e.provenance or ())
        if p.get("b04_status") == "RESULTED":                 # 이미 정규화된 사건(표준 단위 mg/dL)
            v, unit = e.value, e.unit
        else:
            lr = LR.normalize(LR.from_event(e))
            if lr.status != "RESULTED":
                why[f"SCR_{lr.status}"] += 1
                continue
            v, unit = lr.value_std, lr.unit_std
        g, w = L.egfr_ckd_epi_2021(v, unit, age, sex, age_capped=capped)
        why[w.split(":")[0]] += 1
        if g is None:
            continue
        out.append(Event(f"{e.event_id}:egfr_ckdepi2021", e.patient_id, "RAW:EGFR", "PRESENT", kind="LAB", observed_at=e.observed_at, available_at=e.available_at,
                         value=round(g, 1), unit="mL/min/{1.73_m2}", method=CALC_METHOD,
                         provenance=(("lab_concept", "EGFR"), ("parents", e.event_id), ("derived", "CKD-EPI 2021 creatinine (Inker NEJM 2021)"),
                                     ("steady_state", "NOT_ASSESSED"), ("scr_mg_dl", v), ("b04_status", "RESULTED"), ("method", CALC_METHOD))))
    return out, why

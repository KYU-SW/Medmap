"""BASE-05 해석 후처리(renal_interp 결과 literal 만 조정 — 새 판단 없음).

egfr_lower_bound: 검사실 eGFR 이 '>60' 처럼 보고 상한 절단(ABOVE_DETECTION, 단위 확인됨)으로만 있고 그보다 새 수치 eGFR·크레아티닌이 없으면
  egfr_latest_lt_60 = ABSENT, G3a–G5 = ABSENT, G1·G2 = UNCERTAIN(구분 불가)로 바꾼다(카탈로그 b05_lower_bound).
  같은 시각 수치 eGFR 이 <60 이면 충돌 → 모두 UNCERTAIN. 단위 없는 '>60'(UNIT_UNKNOWN)은 쓰지 않는다(정책 꺼짐 기본).
"""
from __future__ import annotations

from datetime import datetime

import b05paths  # noqa: F401
import labresult_b04 as LR

G_ALL = ("G1", "G2", "G3a", "G3b", "G4", "G5")


def _p(e):
    return dict(e.provenance or ())


def egfr_lower_bound(rv, T, lit_events: list, au) -> list:
    from md04.patient import Event
    spec = LR.catalog()["concepts"]["EGFR"].get("b05_lower_bound") or {}
    bounds = [e for e in rv.usable() if e.concept == "RAW:EGFR" and _p(e).get("b04_status") == "ABOVE_DETECTION"
              and _p(e).get("detection_bound") in spec and _p(e).get("unit_std") not in (None, "None") and e.observed_at is not None
              and (e.available_at or e.observed_at) <= T]
    au.series["egfr_lower_bound"] = {"candidates": [e.event_id for e in bounds], "applied": None}
    if not bounds:
        return lit_events
    b = max(bounds, key=lambda e: (e.observed_at, e.event_id))
    sel = au.series.get("egfr_selection") or {}
    num_t = [datetime.fromisoformat(c[3]) for c in sel.get("candidates", [])]
    scr_t = [datetime.fromisoformat(x[0]) for x in au.series.get("scr_points", [])]
    newer_num = [t for t in num_t if t > b.observed_at]
    same_num = [c for c in sel.get("candidates", []) if datetime.fromisoformat(c[3]) == b.observed_at]
    if newer_num or any(t > b.observed_at for t in scr_t):
        au.series["egfr_lower_bound"]["applied"] = "NOT_APPLIED:NEWER_NUMERIC_EGFR_OR_SCR"
        return lit_events
    imp = spec[_p(b).get("detection_bound")]["implies"]
    conflict = any(isinstance(c[2], (int, float)) and c[2] < 60 for c in same_num)
    new = {}
    why = f"REPORTED_LOWER_BOUND:{_p(b).get('detection_bound')}:{b.event_id}"
    for g in G_ALL:
        new[f"egfr_cat_{g}"] = ("UNCERTAIN", why + ":SAME_TIME_NUMERIC_LT_60_CONFLICT") if conflict else (imp[g], why)
    new["egfr_latest_lt_60"] = ("UNCERTAIN", why + ":SAME_TIME_NUMERIC_LT_60_CONFLICT") if conflict else (imp["egfr_latest_lt_60"], why)
    out = []
    av = min(T, b.available_at or b.observed_at)
    done = set()
    for e in lit_events:
        if e.concept in new:
            st, w = new[e.concept]
            out.append(Event(e.event_id, e.patient_id, e.concept, st, kind=e.kind, observed_at=None, available_at=max(av, e.available_at or av),
                             provenance=(("b03_interp", "renal_interp_b03+b05_lower_bound"), ("parents", b.event_id), ("why", w))))
            au.literals[e.concept] = (st, w, [b.event_id])
            done.add(e.concept)
        else:
            out.append(e)
    for name, (st, w) in sorted(new.items()):
        if name not in done:
            out.append(Event(f"B03:{name}", rv.patient_id, name, st, kind="LAB", observed_at=None, available_at=av,
                             provenance=(("b03_interp", "renal_interp_b03+b05_lower_bound"), ("parents", b.event_id), ("why", w))))
            au.literals[name] = (st, w, [b.event_id])
    au.series["egfr_lower_bound"]["applied"] = "CONFLICT" if conflict else "APPLIED"
    return out

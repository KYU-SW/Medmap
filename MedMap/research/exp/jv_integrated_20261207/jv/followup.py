"""3-7 수정: 실제 후속 관측 연결(v0.3 tools/real/realcases.find_followup 의 수정판 — 원본 보존).
v0.3 결함: REPEAT(같은 검사 다른 시점) 후보에서 '채취 시각이 있음'만 확인 → 기존 측정과 같은 채취(같은 시각·같은 검체)의 정정·중복 기록,
           판단 시점 이전 측정의 늦은 결과도 '독립 재검사'로 인정할 수 있었음.
수정 규칙(모두 만족해야 독립 후속 결과):
  1) 같은 환자(사례 내 관측만 사용 — 호출 측 보장) · 같은 검사(b09_test 또는 b09_code)
  2) 결과 확인 가능 시각(available_at)이 있고 T_ref 초과 ~ T_ref+window 이내(채취 시각으로 대체하지 않음)
  3) REPEAT 이면: 채취 시각(observed_at)이 있고, 기존(T_ref 까지 확인된) 같은 검사의 어떤 채취 시각과도 다름 · 같은 검체 식별자(specimen_id)면 제외
  4) 정정 기록(is_correction/status CORRECTED) 은 독립 결과 아님 · 같은 채취 시각·같은 값의 중복 행은 1개로
  5) 결과 값 또는 범주가 있어야 함(대기·미시행 제외)
"""
from __future__ import annotations

from datetime import datetime, timedelta


def _t(x):
    return datetime.fromisoformat(x) if x else None


def find_followup_v2(shorts, codes, kind, prior, future, t_ref, window_h):
    lim = _t(t_ref) + timedelta(hours=window_h)
    tr = _t(t_ref)
    same = lambda o: (o.get("b09_test") in shorts) or (o.get("b09_code") in codes)
    prior_times = {o.get("observed_at") for o in prior if same(o) and o.get("observed_at")}
    prior_specs = {o.get("specimen_id") for o in prior if same(o) and o.get("specimen_id")}
    seen, hits = set(), []
    for o in future:
        if not same(o):
            continue
        av = _t(o.get("available_at"))
        if av is None or not (tr < av <= lim):
            continue
        if o.get("test_status") in ("PENDING", "NOT_DONE") or (o.get("value") is None and not o.get("b09_code")):
            continue
        if o.get("is_correction") or o.get("status") == "CORRECTED":
            continue
        if kind == "REPEAT":
            if not o.get("observed_at") or o["observed_at"] in prior_times:
                continue
            if o.get("specimen_id") and o["specimen_id"] in prior_specs:
                continue
        k = (o.get("b09_test") or o.get("b09_code"), o.get("observed_at"), o.get("value"))
        if k in seen:
            continue
        seen.add(k)
        hits.append(o)
    hits.sort(key=lambda o: o["available_at"])
    return hits[0] if hits else None


def find_followup_v03(shorts, codes, kind, prior, future, t_ref, window_h):
    """v0.3 원래 규칙(대조용 재현): 같은 검사 · available_at ≤ T_ref+window · REPEAT 는 observed_at 존재만."""
    lim = _t(t_ref) + timedelta(hours=window_h)
    hits = [o for o in future if (o.get("b09_test") in shorts or o.get("b09_code") in codes) and o.get("available_at")
            and _t(o["available_at"]) <= lim and (o.get("b09_code") or o.get("value") is not None)]
    if kind == "REPEAT":
        hits = [o for o in hits if o.get("observed_at")]
    hits.sort(key=lambda o: o["available_at"])
    return hits[0] if hits else None

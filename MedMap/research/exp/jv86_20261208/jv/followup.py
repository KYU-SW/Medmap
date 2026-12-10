"""실제 후속 관측 연결(JV v0.2) — 공통 시간 정책(vcore.timepolicy)·공통 독립 반복 검사 판정(vcore.instances.repeat_status) 사용.

JV v0.1 find_followup_v2 의 결함(독립 반례로 확인): 원 문자열로 시각 비교(같은 절대 시각의 다른 시간대 표현을 다른 채취로 인정) ·
결과 시각 < 채취 시각 기록 인정 · 이전 검사 없이도 '반복'으로 인정 · 시간대 있는/없는 시각 비교 시 TypeError.
→ 이 모듈은 시각 비교·순서·반복 판정을 직접 구현하지 않고 공통 함수만 호출한다.

연결 규칙(모두 만족):
  1) 같은 환자(호출 측 보장) · 같은 검사(b09_test ∈ shorts 또는 b09_code ∈ codes)
  2) 결과 확인 시각(available_at)이 기준 시점 T_ref 이후(공통 비교 cmp > 0) ~ T_ref+window 이내(비교 불가 → 연결하지 않음, 판정 기록)
  3) REPEAT: instances.repeat_status(후보, T_ref 까지 확인된 같은 검사 측정) == INDEPENDENT_REPEAT
     그 외(NEW 정보): 결과 있음·정정 아님·결과 시각 있음·시각 순서 정상(repeat_status 의 앞 단계와 같은 함수, 이전 검사 요구 없음)
  4) 같은 채취(검체 번호 또는 절대 채취 시각)의 중복 행은 1개로(공통 distinct_collections)
반환: (가장 먼저 확인된 연결 관측 또는 None, 후보별 판정 기록[{oid, status, why}]).
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

_H = Path(__file__).resolve().parents[1]
if str(_H) not in sys.path:
    sys.path.insert(0, str(_H))
from vcore import instances as INS  # noqa: E402
from vcore import timepolicy as TP  # noqa: E402


def _same_test(o, shorts, codes):
    return (o.get("b09_test") in shorts) or (o.get("b09_code") in codes)


def _plus_hours(t, h, tz):
    d = TP.parse(t, tz)
    return None if d is None else d + timedelta(hours=h)


def find_followup(shorts, codes, kind, prior, future, t_ref, window_h, tz=None):
    """공통 함수 기반 후속 결과 연결. kind = 'REPEAT'(같은 검사 다른 채취) 또는 그 외(새 정보)."""
    audit = []
    lim = _plus_hours(t_ref, window_h, tz)
    pri = [o for o in prior if _same_test(o, shorts, codes)]
    # 기준 시점까지 확인된 측정도 '기존 측정'에 포함(호출 측이 future 에 섞어 넣은 경우 방어)
    cands = []
    for i, o in enumerate(future):
        if not _same_test(o, shorts, codes):
            continue
        oid = o.get("oid") or f"F{i}"
        if not o.get("available_at"):
            audit.append({"oid": oid, "status": "RESULT_TIME_UNKNOWN", "why": "결과 확인 시각 없음(채취 시각으로 대체하지 않음)"})
            continue
        c_ref = TP.cmp(o["available_at"], t_ref, tz)
        if c_ref is None:
            audit.append({"oid": oid, "status": "TIME_INCOMPARABLE", "why": "결과 시각과 기준 시점의 시간대 표기가 달라 비교 불가"})
            continue
        if c_ref <= 0:
            audit.append({"oid": oid, "status": "NOT_AFTER_REFERENCE", "why": "기준 시점 이전에 확인된 결과 — 후속 결과 아님"})
            pri.append(o)
            continue
        c_lim = TP.cmp(o["available_at"], lim, tz) if lim is not None else None
        if c_lim is None or c_lim > 0:
            audit.append({"oid": oid, "status": "OUT_OF_WINDOW" if c_lim is not None else "TIME_INCOMPARABLE", "why": f"기간({window_h}h) 밖 또는 비교 불가"})
            continue
        cands.append(dict(o, oid=oid))
    hits = []
    for o in cands:
        if kind == "REPEAT":
            st, why = INS.repeat_status(o, pri, tz, require_prior=True, t_ref=t_ref)
        else:
            st, why = INS.repeat_status(o, [], tz, require_prior=False)
        audit.append({"oid": o["oid"], "status": st, "why": why})
        if st == INS.REPEAT_OK:
            hits.append(o)
    # 같은 채취의 중복 행 정리(공통 함수) — 결과 확인이 가장 이른 행을 대표로
    hits.sort(key=lambda o: TP.parse(o["available_at"], tz).isoformat())
    kept, dup_audit = INS.distinct_collections(hits, tz)
    for a in dup_audit:
        if a["status"] != INS.REPEAT_OK:
            audit.append({"oid": a["oid"], "status": "DUPLICATE_" + a["status"], "why": "같은 채취의 중복 행 — 1개만 사용"})
    if not kept:
        return None, audit
    kept.sort(key=lambda o: TP.parse(o["available_at"], tz).isoformat())
    return kept[0], audit


def find_followup_v2(shorts, codes, kind, prior, future, t_ref, window_h, tz=None):
    """JV v0.1 호출 이름 호환: 수정된 공통 구현으로 연결(관측만 반환)."""
    return find_followup(shorts, codes, kind, prior, future, t_ref, window_h, tz)[0]


# ---------------- 대조용 재현(수정 전 규칙 — 반례 결과 비교에만 사용) ----------------
def _t(x):
    return datetime.fromisoformat(x) if x else None


def find_followup_v01(shorts, codes, kind, prior, future, t_ref, window_h):
    """JV v0.1 find_followup_v2 원 규칙 재현(원 문자열 비교 · 결과<채취 미점검 · 이전 검사 미요구 · 시간대 혼합 시 TypeError)."""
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

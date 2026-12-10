"""반복 검사·시간 변화 공통 기능(검사 종류 무관). 입력 = 판단 시점 유효 사건(R2 가 미래·정정·철회를 이미 거름)의 같은 개념 계열.

공통 원칙
  - 같은 개념·같은 표준 단위·비교 가능한 방법끼리만 비교. 방법이 명시적으로 다르면 NOT_COMPARABLE(직접 비교 안 함)
  - 같은 원본 검사가 여러 경로로 들어와도(같은 source_event_key·같은 시각·같은 값) 한 번만 센다(중복 ≠ 반복)
  - 같은 시각 다른 값 = 충돌 구간 [최소, 최대] — 결론이 선택에 따라 달라지면 UNCERTAIN
  - 지속: 시작·끝 측정이 모두 이상이고 그 사이 측정도 모두 이상이며 간격 ≥ 기간일 때만. 사이 측정이 없으면 그 기간 상태를 가정하지 않고 '중간 측정 없음'을 표시
  - 서로 다른 개념(예: eGFR 저하와 ACR 증가)을 합쳐 '같은 이상의 지속'으로 보지 않는다
반환은 판정 문자열(PRESENT·ABSENT·UNCERTAIN·INSUFFICIENT·NOT_COMPARABLE) + 근거(사건 id·수치).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import timedelta

EPS = 1e-9


@dataclass(frozen=True)
class Point:
    t: object
    lo: float
    hi: float
    ids: tuple
    method: str | None


def _p(e) -> dict:
    return dict(e.provenance or ())


def series(evs, unit=None):
    """사건 → 시각별 Point(중복 병합·충돌 구간). 반환 (점 목록, 문제 목록). 수치·표준 단위·시각이 있는 PRESENT 사건만."""
    seen, by_t, probs = set(), {}, []
    for e in sorted(evs, key=lambda x: (x.observed_at or 0, x.event_id) if x.observed_at else (0, x.event_id)):
        if e.status != "PRESENT" or not isinstance(e.value, (int, float)) or isinstance(e.value, bool) or e.observed_at is None or not math.isfinite(e.value):
            continue
        if unit is not None and e.unit != unit:
            probs.append(("UNIT_DIFFERS", e.event_id, e.unit))
            continue
        k = (e.source_event_key or e.event_id, e.observed_at, e.value)
        if k in seen:
            probs.append(("DUPLICATE_SAME_SOURCE", e.event_id))
            continue
        seen.add(k)
        by_t.setdefault(e.observed_at, []).append(e)
    pts = []
    for t, xs in sorted(by_t.items()):
        vs = [float(x.value) for x in xs]
        ms = {x.method or _p(x).get("method") for x in xs} - {None}
        if max(vs) - min(vs) > EPS:
            probs.append(("SAME_TIME_CONFLICT", t.isoformat(), [x.event_id for x in xs]))
        pts.append(Point(t, min(vs), max(vs), tuple(x.event_id for x in xs), next(iter(ms)) if len(ms) == 1 else (None if not ms else "MIXED")))
    return pts, probs


def comparable(a: Point, b: Point) -> bool:
    return not (a.method and b.method and a.method != b.method) and "MIXED" not in (a.method, b.method)


def change(a: Point, b: Point) -> dict:
    """a(이전) → b(이후): 절대 변화(비관·낙관 구간), 상대 변화(분모 >0 일 때만), 간격, 방향."""
    if not comparable(a, b):
        return {"status": "NOT_COMPARABLE", "why": f"METHOD:{a.method}/{b.method}"}
    d_lo, d_hi = b.lo - a.hi, b.hi - a.lo
    r = None if a.lo <= 0 else (b.lo / a.hi, b.hi / a.lo)
    direction = "INCREASE" if d_lo > EPS else "DECREASE" if d_hi < -EPS else ("NO_CHANGE" if abs(d_lo) <= EPS and abs(d_hi) <= EPS else "UNCERTAIN")
    return {"status": "OK", "abs": (d_lo, d_hi), "ratio": r, "interval_h": (b.t - a.t).total_seconds() / 3600, "direction": direction, "ids": a.ids + b.ids}


def rise_within(pts, window: timedelta, min_abs: float, index_from=None):
    """창 안 이전 측정 대비 상승 ≥ min_abs 가 있는가. index_from: 지표(이후 측정)가 이 시각 이후인 것만."""
    pess = opt = any_pair = False
    ids = ()
    for b in pts:
        if index_from is not None and b.t < index_from:
            continue
        for a in pts:
            if timedelta(0) < b.t - a.t <= window:
                c = change(a, b)
                if c["status"] != "OK":
                    continue
                any_pair = True
                if c["abs"][0] >= min_abs - EPS:
                    pess, ids = True, c["ids"]
                if c["abs"][1] >= min_abs - EPS:
                    opt, ids = True, ids or c["ids"]
    if not any_pair:
        return "INSUFFICIENT", ids
    return ("PRESENT" if pess else "UNCERTAIN" if opt else "ABSENT"), ids


def ratio_to_reference(pts, window: timedelta, min_ratio: float, reference="PRIOR", available_by=None, index_from=None):
    """기저치 대비 비율. reference=PRIOR: 지표 이전 window 안 최저값. RETROSPECTIVE: 지표 이후 window 안 최저값(이후 회복값으로 이전 상승 추론 —
    KDIGO 2012 p.28 Case F). 소급 기준값은 판단 시점에 가용한 것만(available_by: 사건 id → 가용 시각, None 이면 R2 가 이미 거른 것으로 간주)."""
    best_p = best_o = 0.0
    ids, n_ref = (), 0
    for b in pts:
        if index_from is not None and b.t < index_from:
            continue
        if reference == "PRIOR":
            refs = [a for a in pts if timedelta(0) < b.t - a.t <= window and comparable(a, b)]
        else:
            refs = [a for a in pts if timedelta(0) < a.t - b.t <= window and comparable(a, b)]
        refs = [a for a in refs if a.lo > 0]
        if not refs:
            continue
        n_ref += 1
        rp, ro = b.lo / min(a.hi for a in refs), b.hi / min(a.lo for a in refs)
        if rp > best_p:
            best_p, ids = rp, b.ids + min(refs, key=lambda a: a.lo).ids
        best_o = max(best_o, ro)
    if not n_ref:
        return "INSUFFICIENT", 0.0, ids
    return ("PRESENT" if best_p >= min_ratio - EPS else "UNCERTAIN" if best_o >= min_ratio - EPS else "ABSENT"), best_p, ids


def persistence(pts, test, min_days: int, gap_note_days: int | None = None):
    """최신이 이상이고, 거꾸로 연속 이상 구간의 시작~끝이 min_days 이상이면 PRESENT. 최신이 정상 → ABSENT(지속 아님). 이상이지만 기간 부족 → UNCERTAIN.
    test(Point) → True/False/None(None = 판단 불가 → 연속 끊김). 사이 측정 간격이 gap_note_days 보다 길면 '중간 측정 없음' 표시(지속을 가정했다는 뜻 아님)."""
    if not pts:
        return "INSUFFICIENT", {"why": "NO_POINTS"}
    last = test(pts[-1])
    if last is None:
        return "UNCERTAIN", {"why": "LATEST_UNINTERPRETABLE"}
    if not last:
        return "ABSENT", {"why": "LATEST_NOT_ABNORMAL"}
    i = len(pts) - 1
    while i - 1 >= 0 and test(pts[i - 1]) is True and comparable(pts[i - 1], pts[i]):
        i -= 1
    span = (pts[-1].t - pts[i].t).days
    gaps = [(pts[j + 1].t - pts[j].t).days for j in range(i, len(pts) - 1)]
    info = {"span_days": span, "n_abnormal_in_run": len(pts) - i, "max_gap_days": max(gaps) if gaps else None,
            "gap_without_measurement": bool(gap_note_days and gaps and max(gaps) > gap_note_days)}
    return ("PRESENT" if span >= min_days else "UNCERTAIN"), info


def abnormal_pattern(pts, test):
    """일시적(이상 1회) / 반복(이상 2회 이상) / 없음 / 부족."""
    vals = [test(p) for p in pts]
    n = sum(v is True for v in vals)
    if not pts:
        return "INSUFFICIENT"
    if n == 0:
        return "NONE_OBSERVED" if all(v is False for v in vals) else "UNCERTAIN"
    return "REPEATED" if n >= 2 else "SINGLE_TRANSIENT_OR_UNCONFIRMED"

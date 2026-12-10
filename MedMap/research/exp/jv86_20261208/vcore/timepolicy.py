"""공통 시점 정책(v0.2) — 사실 검증·근거 검토·진단 기준 변환·가상 응답 재평가가 모두 이 함수만 쓴다.

정의
- observed_at: 관측·채취 시각 / available_at: 그 정보를 의료진이 볼 수 있게 된 시각(결과 확인 시각).
- 판단 시점에 쓸 수 있는 관측 = available_at ≤ judgment.at 이 '증명'된 것만. available_at 이 없으면 observed_at 으로 대신하지 않는다(AVAILABILITY_UNKNOWN).
  예외는 자료 계약이 명시한 경우만: 관측 dict 의 available_at_basis 에 근거를 적는다(예: 제품 Obs 계약 = 'at 이 곧 기록 시각').
- 시간대: 시간대가 명시된 값(aware)은 UTC 로 정규화. 시간대 없는 값(naive)은 case['timezone'] 이 주어질 때만 그 시간대로 해석,
  아니면 naive 끼리만 비교하고 aware 와는 비교하지 않는다(TZ_INCOMPARABLE — 임의 확정 금지).
- 판단 시점이 없으면(JUDGMENT_TIME_UNKNOWN) 시점 검증 불가 모드 — 관계 탐색은 하되 '판단 당시 확인' 이라고 쓰지 않는다.
- 가상 응답(origin=HYPOTHETICAL)은 '지금 확인했다고 가정'한 임시 정보 — 실제 관측과 별도 상태(HYPOTHETICAL)로 표시하고, 재평가에서만 판단 시점 정보처럼 쓴다.
"""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

AVAILABLE = "AVAILABLE_AT_JUDGMENT"
AFTER = "AFTER_JUDGMENT"
UNKNOWN = "AVAILABILITY_UNKNOWN"
TZ_INCOMPARABLE = "TZ_INCOMPARABLE"
ORDER_INVALID = "TIME_ORDER_INVALID"   # v0.2(JV): 결과 확인 시각이 채취·관측 시각보다 빠름 — 자료 정의상 비정상, 근거로 쓰지 않음
ORDER_UNVERIFIABLE = "TIME_ORDER_UNVERIFIABLE"   # 84회차: 채취 시각 없음·시간대 혼합으로 순서 확인 불가(잘못된 순서와 구분) — 확정된 당시 근거로 쓰지 않음
NO_JT = "JUDGMENT_TIME_UNKNOWN"
HYPO = "HYPOTHETICAL"


def parse(s, tz=None):
    """ISO 문자열 → datetime. aware → UTC. naive → tz 가 주어지면 그 시간대로 해석 후 UTC, 아니면 naive 그대로. 실패 → None."""
    if s is None or s == "":
        return None
    if isinstance(s, datetime):
        d = s
    else:
        try:
            d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is not None:
        return d.astimezone(timezone.utc)
    if tz:
        return d.replace(tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)
    return d


def comparable(a, b):
    return a is not None and b is not None and ((a.tzinfo is None) == (b.tzinfo is None))


def cmp(a, b, tz=None):
    """공통 시각 비교(JV v0.2): 문자열·datetime 을 공통 규칙(parse)으로 정규화한 뒤 -1/0/1. 비교 불가(없음·aware↔naive 혼합) → None.
    같은 절대 시각을 다른 시간대로 표현해도 0. 시간대 없는 값에 시간대를 임의로 넣지 않는다(case 시간대가 주어진 경우만 parse 가 해석)."""
    # 84회차 수정: datetime 객체도 문자열과 같은 규칙(parse)으로 — 수정 전에는 naive datetime 이 사례 시간대를 무시해 같은 시각의 문자열과 결과가 달랐음
    x, y = parse(a, tz), parse(b, tz)
    if not comparable(x, y):
        return None
    return (x > y) - (x < y)


def same_instant(a, b, tz=None):
    """같은 절대 시각인가: True/False, 비교 불가 → None."""
    c = cmp(a, b, tz)
    return None if c is None else c == 0


def time_order(o, tz=None):
    """관측 1개의 시각 순서 점검: 결과 확인 시각(available_at) < 관측·채취 시각(observed_at) 이면 ORDER_INVALID.
    둘 중 하나 없음 → 'UNKNOWN', 비교 불가(시간대 혼합) → TZ_INCOMPARABLE, 정상 → 'OK'."""
    if not o.get("observed_at") or not o.get("available_at"):
        return "UNKNOWN"
    c = cmp(o.get("available_at"), o.get("observed_at"), tz)
    if c is None:
        return TZ_INCOMPARABLE
    return ORDER_INVALID if c < 0 else "OK"


def status(o, j_at, tz=None):
    """관측 1개의 판단 시점 기준 이용 가능 상태. v0.2(JV): 시각 순서 비정상(결과 < 채취) 관측은 ORDER_INVALID(근거 사용 불가)."""
    if o.get("origin") == "HYPOTHETICAL":
        return HYPO
    to = time_order(o, tz)
    if to == ORDER_INVALID:
        return ORDER_INVALID
    if o.get("available_at") and to in (TZ_INCOMPARABLE, "UNKNOWN"):
        return ORDER_UNVERIFIABLE   # 84회차 수정: 결과 시각은 있으나 채취 시각 없음·시간대 혼합 → 순서 미확인(수정 전에는 당시 근거로 사용)
    jt = parse(j_at, tz)
    if jt is None:
        return NO_JT
    av = parse(o.get("available_at"), tz)
    if av is None:
        return UNKNOWN
    if not comparable(av, jt):
        return TZ_INCOMPARABLE
    return AVAILABLE if av <= jt else AFTER


def usable(st):
    """판단 시점 근거로 쓸 수 있는가(가상 응답 포함 여부는 호출자가 결정)."""
    return st in (AVAILABLE, HYPO)


def annotate(obs, j_at, tz=None):
    """관측 목록 사본에 time_status 를 붙여 돌려준다(원본 불변)."""
    out = []
    for o in obs:
        x = dict(o)
        x["time_status"] = status(o, j_at, tz)
        out.append(x)
    return out


def sort_key(o, tz=None):
    """관측 시각 정렬 키(비교 가능한 것끼리만 쓰도록 호출자가 보장). 시각 없음은 맨 앞."""
    d = parse(o.get("observed_at"), tz)
    if d is None:
        return (0, "", o.get("oid", ""))
    return (1, d.isoformat(), o.get("oid", ""))

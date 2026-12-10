"""의미 비교기 v2(04B-FIX, 평가 도구 전용). 04B compare(무수정)의 항목 + 아래 항목. 기준 = 같은 FIX 경로의 04B-B0.

04B compare 가 실제로 비교한 범위(코드 확인): 질병 상태·처분, 행동 범주(평가용 조합 보정), 조합 판정(상한 초과 시 빈 값), 보류(held, 예외 가상 규칙 제외),
  경고(규칙·결론·근거 사건 id·표시 상태), X 가 평가한 규칙의 성립, X 가 상태를 낸 결론의 논증 상태, X 미평가 결론의 건전성(B0 가 성립·보류·거부 아님).
  비교하지 않은 것: 근거 사건의 시점·출처(설명), 파생 근거 부모, 행동 안전 상태, 최종 출력 행동(엔진 경로), 미평가 결론의 상세 사유(지연 조회).
v2 추가: final_actions(엔진 최종 출력), action_safety(상태·사유), evidence(근거 사건별 관측·가용·작성 시점·문서·파생 부모),
  critical_alert_lost(B0 에서 SHOWN/HELD 인 경고가 X 에서 없거나 HELD→ABSENT·SHOWN→HELD 로 약해짐), computation_failed.
미평가(NOT_EVALUATED)·미확인(INSUFFICIENT_INFORMATION)·적용 불가(NOT_APPLICABLE)·사용 금지(PROHIBITED 규칙)는 서로 다른 값으로 유지 — 비교기는 미평가를 적용 불가로 바꾸지 않는다.
"""
from __future__ import annotations

from md04b import compare as CP

RANK = {"SHOWN": 2, "HELD": 1}


def critical_alerts_lost(b0, x) -> list:
    xb = {(a[0], a[1]): a[3] for a in x.alerts}
    out = []
    for a in b0.alerts:
        got = xb.get((a[0], a[1]))
        if got is None or RANK.get(got, 0) < RANK.get(a[3], 0):
            out.append([a[0], a[1], a[3], got])
    return out


def compare(b0, x) -> dict:
    d = CP.compare(b0, x)
    for k in ("final_actions", "action_safety", "evidence"):
        if getattr(b0, k, None) != getattr(x, k, None):
            d[k] = [getattr(b0, k, None), getattr(x, k, None)]
    lost = critical_alerts_lost(b0, x)
    if lost:
        d["critical_alert_lost"] = lost
    if getattr(x, "computation_failed", False) != getattr(b0, "computation_failed", False):
        d["computation_failed"] = [getattr(b0, "computation_failed", False), getattr(x, "computation_failed", False)]
    return d


SEVERE = {"status", "disposition", "actions", "final_actions", "action_safety", "combination", "held", "claims", "established",
          "unsound_not_evaluated", "critical_alert_lost", "computation_failed"}


def classify(d: dict) -> str:
    """차이 분류(사양 §24): A 표현만 / B 미평가·지연 정책 / C 의미 / D 중요 근거·경고 누락 / E 출처·시간 / F 계산 실패."""
    if not d:
        return "EQUAL"
    if "computation_failed" in d:
        return "F"
    if "critical_alert_lost" in d or "alerts" in d:
        return "D"
    if d.keys() & (SEVERE - {"critical_alert_lost", "computation_failed"}):
        return "C"
    if "evidence" in d:
        return "E"
    return "A"

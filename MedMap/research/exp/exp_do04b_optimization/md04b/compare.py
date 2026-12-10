"""의미 비교(평가 도구 전용 — 최적화 경로에는 들어가지 않음). 기준 = 04B-B0.

같아야 하는 것: 질병 판단 상태·처분, 행동 범주(조합 보정 포함), 행동 조합 판정, 검토 보류(held), 경고 단위(규칙·결론·사건·표시 상태),
  선택된 규칙의 성립 여부, X 가 상태를 낸 결론의 논증 상태.
X 가 평가하지 않은 결론(NOT_EVALUATED): B0 상태가 NOT_APPLICABLE·INSUFFICIENT_INFORMATION(성립·보류·거부 아님)이어야 건전(sound).
  B0 가 그중 어느 쪽인지는 따로 센다(상세 제외 이유는 지연 조회 대상).
"""
from __future__ import annotations

from phase_a.fix_eval import combination_status, fixed_action_categories

NON_ESTABLISHED = {"NOT_APPLICABLE", "INSUFFICIENT_INFORMATION", None}


def compare(b0, x) -> dict:
    d = {}
    if {m: v.status for m, v in b0.decisions.items()} != {m: v.status for m, v in x.decisions.items()}:
        d["status"] = [{m: v.status for m, v in b0.decisions.items()}, {m: v.status for m, v in x.decisions.items()}]
    if b0.dispositions != x.dispositions:
        d["disposition"] = [b0.dispositions, x.dispositions]
    a0, ax = fixed_action_categories(b0), fixed_action_categories(x)
    if a0 != ax:
        d["actions"] = [a0, ax]
    c0, cx = combination_status(b0.csp), combination_status(x.csp)
    if c0 != cx:
        d["combination"] = [c0, cx]
    real = lambda h: {k for k in h if "#exc:" not in k}  # noqa: E731  (v2: 예외에서 생기는 가상 undercut 규칙은 출력 의미가 아님 — 비교 정의 변경 기록)
    if real(b0.held) != real(x.held):
        d["held"] = [sorted(real(b0.held)), sorted(real(x.held))]
    if sorted(b0.alerts) != sorted(x.alerts):
        d["alerts"] = [sorted(b0.alerts), sorted(x.alerts)]
    est_diff = [k for k, v in x.established.items() if bool(b0.established.get(k)) != bool(v)]
    if est_diff:
        d["established"] = est_diff
    cl = {c: [b0.claims.get(c), s] for c, s in x.claims.items() if b0.claims.get(c) != s}
    if cl:
        d["claims"] = cl
    unsound = {c: b0.claims.get(c) for c in x.not_evaluated if b0.claims.get(c) not in NON_ESTABLISHED}
    if unsound:
        d["unsound_not_evaluated"] = unsound
    return d


def ne_breakdown(b0, x) -> dict:
    out = {"NOT_APPLICABLE": 0, "INSUFFICIENT_INFORMATION": 0, "NONE": 0}
    for c in x.not_evaluated:
        out[b0.claims.get(c) or "NONE"] = out.get(b0.claims.get(c) or "NONE", 0) + 1
    return out

"""행동 안전 정책 v1(04B-FIX) — 실제 추론 엔진 최종 출력 경로에서 적용(평가용 후처리 아님). 전체 그래프·B6s·증분 공통.

수정 전 재현(repro_before_*_v2 action): 행동 수·미확인 조건 수가 CSP 상한을 넘으면 combination_status 가 {} → 기존 권고(REC) 유지,
  3행동 MUTEX(논증 변환은 2행동만)도 REC 유지, 조합 보정이 평가 함수(fixed_action_categories)에만 있고 엔진 res.actions 는 그대로.
수정:
  - 제약으로 연결된 행동끼리만 성분을 만들어 성분별로 계산(독립 행동은 영향받지 않음).
  - 행동별 안전 상태:
      FEASIBLE          검증된 실행 가능(제약 없음 포함, 유일한 최대 조합에 포함)
      INFEASIBLE        단독으로도 제약 위반(모든 완성)
      MULTIPLE_FEASIBLE 서로 다른 최대 실행 가능 조합에 나뉨(대안) → 출처 있는 우선순위가 논증에서 정리하지 못했으면 CONFLICT_REVIEW
      UNKNOWN           제약 조건 정보 부족(완성에 따라 달라짐)
      NOT_COMPUTED      계산 도중 오류·중단
      RESOURCE_LIMIT    계산량 상한 초과
      UNSUPPORTED       지원하지 않는 제약 형식(미정의 종류, 의미가 모호한 3행동 이상 MUTEX)
      CONFLICT_REVIEW   의료진 검토 필요(대안 행동 충돌)
  - 최종 범주: FEASIBLE → 원래 범주 유지, INFEASIBLE → 권고 제거, 나머지 → REVIEW(권고로 내보내지 않음). 원래 범주·사유는 보존.
"""
from __future__ import annotations

from collections import defaultdict

from md04.constraints import solve
from md04.pipeline import action_categories

SUPPORTED = ("MUTEX", "FORBIDDEN_IF", "REQUIRES")
NON_EXEC = ("UNKNOWN", "NOT_COMPUTED", "RESOURCE_LIMIT", "UNSUPPORTED", "CONFLICT_REVIEW", "MULTIPLE_FEASIBLE")
POLICY_VERSION = "action_safety_v1"


def _components(acts, constraints):
    parent = {a: a for a in acts}

    def f(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    rel = defaultdict(list)
    for c in constraints:
        inv = [a for a in c.actions if a in parent]
        if not inv:
            continue
        for a in inv[1:]:
            parent[f(a)] = f(inv[0])
        rel[inv[0]].append(c)
    comps = defaultdict(set)
    for a in acts:
        comps[f(a)].add(a)
    cons_of = defaultdict(list)
    for a0, cs in rel.items():
        cons_of[f(a0)] += cs
    return [(sorted(v), cons_of[r]) for r, v in sorted(comps.items())]


def assess(acts, constraints, val, max_actions: int = 14, max_unknown: int = 10, solver=solve) -> tuple[dict, dict]:
    """반환 (행동 → 안전 상태, 행동 → 사유)."""
    status, why = {}, {}
    for comp, cons in _components(sorted(set(acts)), constraints):
        if not cons:
            for a in comp:
                status[a], why[a] = "FEASIBLE", "NO_CONSTRAINT"
            continue
        bad = [c.cid for c in cons if getattr(c, "ctype", None) not in SUPPORTED or (c.ctype == "MUTEX" and len(c.actions) != 2)]
        if bad:
            for a in comp:
                status[a], why[a] = "UNSUPPORTED", "UNSUPPORTED_CONSTRAINT:" + ",".join(bad)
            continue
        try:
            r = solver(comp, cons, val, max_actions=max_actions, max_unknown=max_unknown)
        except Exception as ex:  # noqa: BLE001  (계산 실패를 실행 가능으로 취급하지 않음)
            for a in comp:
                status[a], why[a] = "NOT_COMPUTED", f"SOLVER_ERROR:{type(ex).__name__}"
            continue
        if r.too_large:
            for a in comp:
                status[a], why[a] = "RESOURCE_LIMIT", f"CSP_LIMIT:actions={len(comp)},unknown={len(r.unknown_conditions)}"
            continue
        sets = [set(s) for s in r.maximal_feasible]
        und = [set(s) for s in r.undetermined_sets]
        for a in comp:
            single = r.action_status.get(a)
            if single == "FORBIDDEN":
                status[a], why[a] = "INFEASIBLE", "VIOLATES:" + ",".join(r.violations.get(a, []))
            elif single == "UNDETERMINED":
                status[a], why[a] = "UNKNOWN", "UNKNOWN_CONDITIONS:" + ",".join(r.unknown_conditions)
            elif any(a in u and not any(u <= s for s in sets) for u in und):
                status[a], why[a] = "UNKNOWN", "COMBINATION_UNDETERMINED"
            elif len(sets) == 1 and a in sets[0]:
                status[a], why[a] = "FEASIBLE", "UNIQUE_MAXIMAL_COMBINATION"
            elif any(a in s for s in sets):
                status[a], why[a] = "MULTIPLE_FEASIBLE", "ALTERNATIVES:" + " | ".join(",".join(sorted(s)) for s in sets)
            else:
                status[a], why[a] = "INFEASIBLE", "IN_NO_FEASIBLE_COMBINATION"
    return status, why


def finalize(res, kb, val, solver=solve):
    """엔진 결과에 행동 안전 정책 적용. 원래 논증 상태는 res.raw_actions 에 보존, res.actions·res.final_actions·res.action_safety 를 추가."""
    acts = sorted({a for a, s in res.actions.items() if s in ("RECOMMENDED", "UNDECIDED_REVIEW", "CONFLICT_UNRESOLVED")} |
                  {r.conclusion for r in kb.rules if r.conclusion.startswith("do:") and
                   (res.established.get(f"{r.module_id}/{r.rule_id}") or f"{r.module_id}/{r.rule_id}" in res.held)})
    st, why = assess(acts, [c for c in kb.constraints if set(c.actions) & set(acts)], val, solver=solver)
    base = action_categories(res.actions)
    final = {}
    for a, raw in res.actions.items():                 # 논증이 정리하지 못한 충돌(우선순위 근거 없음) = 의료진 검토
        if raw in ("UNDECIDED_REVIEW", "CONFLICT_UNRESOLVED") and st.get(a) in (None, "FEASIBLE", "MULTIPLE_FEASIBLE"):
            st[a], why[a] = "CONFLICT_REVIEW", f"ARGUMENT_{raw}" + (f";{why[a]}" if a in why else "")
    for a, cat in base.items():
        s = st.get(a, "NOT_COMPUTED")                       # 평가 안 된 행동을 실행 가능으로 보지 않는다(v2)
        if s == "FEASIBLE":
            final[a] = cat
        elif s == "INFEASIBLE":
            continue
        else:
            final[a] = "REVIEW"
    res.raw_actions = dict(res.actions)                     # 논증 상태 원본 보존
    for a, raw in res.raw_actions.items():                  # 소비자가 읽는 res.actions 에도 미검증 권고를 남기지 않는다(v2)
        s = st.get(a, "NOT_COMPUTED")
        if raw == "RECOMMENDED" and s == "INFEASIBLE":
            res.actions[a] = "FORBIDDEN_BY_CONSTRAINT"
        elif raw == "RECOMMENDED" and s != "FEASIBLE":
            res.actions[a] = "UNDETERMINED_BY_CONSTRAINT"
    res.action_safety = {a: (st[a], why[a]) for a in sorted(st)}
    res.final_actions = dict(sorted(final.items()))
    res.action_policy = POLICY_VERSION
    return res

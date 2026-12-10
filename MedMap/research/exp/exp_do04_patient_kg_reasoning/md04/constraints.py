"""제약조건 기반 규칙(행동 권고) 선택 — 3값 CSP. 질병 후보는 변수가 아니다(제약으로 질병을 지우지 않는다).

변수: 성립(또는 보류) 상태인 행동 권고 literal 'do:x' 각각의 선택 여부.
강제 제약(모듈 constraints — 출처 있는 안전 조건만):
  MUTEX(a, b)            a 와 b 동시 선택 불가
  FORBIDDEN_IF(a, cond)  cond 가 모두 참이면 a 선택 불가
  REQUIRES(a, cond)      cond 가 모두 참이어야 a 선택 가능(예: 필수 검사 결과 가용)
3값 평가: 조건 literal 이 미확인(U/C)이면 가능한 모든 완성(참/거짓 대입)을 본다.
  조합 S: 모든 완성에서 만족 → FEASIBLE, 모든 완성에서 위반 → INFEASIBLE, 그 밖 → UNDETERMINED(정보 부족).
결과: 행동별 상태(ALLOWED / FORBIDDEN / UNDETERMINED) + 포함 관계 최대 FEASIBLE 조합들(순위 없음 — 규칙 개수 최대화를 최적이라 하지 않음).
복잡도: 행동 k, 미확인 조건 u → O(2^k · 2^u · |제약|). k·u 상한(기본 14·10)을 넘으면 계산하지 않고 TOO_LARGE 표시.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product

from .model import atom, is_neg


@dataclass
class CSPResult:
    actions: tuple = ()
    action_status: dict = field(default_factory=dict)
    maximal_feasible: list = field(default_factory=list)
    undetermined_sets: list = field(default_factory=list)
    unknown_conditions: tuple = ()
    violations: dict = field(default_factory=dict)          # action → [constraint id] (FORBIDDEN 사유)
    too_large: bool = False
    n_constraints: int = 0


def _lit_val(lit, val):
    return val(lit)


def solve(actions: list, constraints: list, val, max_actions: int = 14, max_unknown: int = 10) -> CSPResult:
    acts = tuple(sorted(set(actions)))
    rel = [c for c in constraints if set(c.actions) & set(acts) or c.ctype in ("FORBIDDEN_IF", "REQUIRES") and set(c.actions) & set(acts)]
    conds = sorted({x for c in rel for x in c.condition})
    unk = tuple(x for x in conds if val(x) in ("U", "C"))
    res = CSPResult(actions=acts, unknown_conditions=unk, n_constraints=len(rel))
    if len(acts) > max_actions or len(unk) > max_unknown:
        res.too_large = True
        res.action_status = {a: "UNDETERMINED" for a in acts}
        return res

    def holds(lit, assign):
        if atom(lit) in assign or lit in assign:
            v = assign.get(atom(lit))
            return (not v) if is_neg(lit) else v
        return val(lit) == "T"

    completions = [dict(zip([atom(x) for x in unk], bits)) for bits in product([True, False], repeat=len(unk))] or [{}]

    def ok(S, assign):
        viol = []
        for c in rel:
            if c.ctype == "MUTEX" and set(c.actions) <= S:
                viol.append(c.cid)
            elif c.ctype == "FORBIDDEN_IF" and set(c.actions) & S and all(holds(x, assign) for x in c.condition):
                viol.append(c.cid)
            elif c.ctype == "REQUIRES" and set(c.actions) & S and not all(holds(x, assign) for x in c.condition):
                viol.append(c.cid)
        return viol

    verdict = {}
    for mask in range(1 << len(acts)):
        S = frozenset(acts[i] for i in range(len(acts)) if mask >> i & 1)
        outs = [not ok(S, a) for a in completions]
        verdict[S] = "FEASIBLE" if all(outs) else ("INFEASIBLE" if not any(outs) else "UNDETERMINED")
    feas = [S for S, v in verdict.items() if v == "FEASIBLE"]
    res.maximal_feasible = sorted((sorted(S) for S in feas if not any(S < T for T in feas)), key=lambda x: (-len(x), x))
    und = [S for S, v in verdict.items() if v == "UNDETERMINED"]
    res.undetermined_sets = sorted((sorted(S) for S in und if not any(S < T for T in und)), key=lambda x: (-len(x), x))
    for a in acts:
        single = verdict[frozenset([a])]
        res.action_status[a] = {"FEASIBLE": "ALLOWED", "INFEASIBLE": "FORBIDDEN", "UNDETERMINED": "UNDETERMINED"}[single]
        if single != "FEASIBLE":
            res.violations[a] = sorted({v for asg in completions for v in ok(frozenset([a]), asg)})
    return res


def constraint_rules(constraints: list):
    """B6 용: 강제 제약을 엄격 규칙으로 옮긴다(논증에서 철회 불가 결론 '-do:x').
    FORBIDDEN_IF(a, cond): cond → -a.  REQUIRES(a, cond): 조건 미충족은 '논증 없음'으로 처리(엄격 규칙 -cond_i → -a, 조건별).
    MUTEX(a, b): a → -b, b → -a (철회 가능 권고 결론에서 출발하므로 결과적으로 서로 rebut — 우선순위 근거 없으면 UNDECIDED)."""
    from .model import Rule, neg
    out = []
    for c in constraints:
        src = c.source
        if c.ctype == "FORBIDDEN_IF":
            for a in c.actions:
                out.append(Rule(f"{c.cid}=>{a}", c.module_id, "STRICT", premises=c.condition, conclusion=neg(a), source=src, origin=c.cid))
        elif c.ctype == "REQUIRES":
            for a in c.actions:
                for x in c.condition:
                    out.append(Rule(f"{c.cid}:{x}=>{a}", c.module_id, "STRICT", premises=(neg(x),), conclusion=neg(a), source=src, origin=c.cid))
        elif c.ctype == "MUTEX" and len(c.actions) == 2:
            a, b = c.actions
            out.append(Rule(f"{c.cid}:{a}", c.module_id, "STRICT", premises=(a,), conclusion=neg(b), source=src, origin=c.cid))
            out.append(Rule(f"{c.cid}:{b}", c.module_id, "STRICT", premises=(b,), conclusion=neg(a), source=src, origin=c.cid))
    return out

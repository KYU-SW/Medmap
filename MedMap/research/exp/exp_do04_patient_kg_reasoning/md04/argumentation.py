"""구조적 논증(ASPIC+ 에서 착안한 부분 구현) + Dung 추상 논증 의미론(grounded, preferred).

구현 수준(정확한 표시): ASPIC+ 완전 구현이 아니다.
  구현함 : 일반 전제(ordinary premise, 환자 기록 사실) · 엄격/철회 가능 규칙 · 하위 논증 트리 · rebutting(철회 가능 규칙 결론 공격) ·
           undermining(일반 전제 공격) · undercutting(규칙 적용 자체 공격: 결론 '-applicable:<rule>') · attack 과 defeat 구분 ·
           last-link + elitist 집합 비교 선호(출처 있는 priority_over 만) · grounded · preferred(작은 성분만 열거).
  구현 안 함: 공리(필수 전제 Kn)·가정 전제 · contrariness 의 비대칭 contrary(부정만 사용) · strict 규칙의 transposition/closure
           (따라서 ASPIC+ 합리성 공준(closure·consistency) 보장 없음) · weakest-link · democratic 비교 · 다른 의미론(stable·semi-stable).
적용 조건(conditions)은 규칙의 전제로 취급한다: 조건이 확인되지 않으면 논증 자체가 만들어지지 않는다(공격이 아니다).
  → 사양 예시의 '논증 B: 필수 조건 미확인' 은 이 구현에서 논증이 아니라 상태 INSUFFICIENT_INFORMATION 으로 나타난다(닫힌 세계 가정을 쓰지 않음).
지지 근거와 약화 근거(cue:D vs weak:D)는 서로 부정이 아니다 → 공격 관계 없음(진단 근거의 공존 ≠ 논리 모순).
우선순위 근거가 없으면 rebut·undermine 은 양방향 defeat → grounded 에서 UNDECIDED(임의 승자 없음).
관측 사실(일반 전제, 철회 가능 규칙 없음)은 elitist 비교에서 철회 가능 추론보다 앞선다 → 추론 결과가 관측을 뒤집지 못한다.

주장 상태: ACCEPTED(grounded IN 논증 존재) / REJECTED(논증 모두 OUT) / UNDECIDED / NOT_APPLICABLE(규칙은 있으나 조건·전제 거짓 또는 적용 불가) /
          INSUFFICIENT_INFORMATION(조건·전제 미확인으로 논증 미구성). 논증 체계 안의 상태 — 진단·배제 아님.
복잡도: 논증 수 n 에 대해 attack 계산 O(n²·h)(h = 하위 논증 수), grounded O(n²), preferred 는 성분 크기 c 에 대해 O(2^c)(c ≤ max_pref).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product

from .model import Rule, atom, neg

ARG_CAP_PER_LITERAL = 16


@dataclass(frozen=True)
class Argument:
    aid: str
    conclusion: str
    top_rule: object                  # Rule | None(전제 논증)
    subs: tuple = ()                  # 하위 논증 id
    premises: frozenset = frozenset()  # 사용한 일반 전제 literal
    def_rules: frozenset = frozenset()  # 사용한 철회 가능 규칙 key
    last_def: frozenset = frozenset()  # last-link: 최상위 철회 가능 규칙들
    concls: frozenset = frozenset()   # 트리 안 모든 결론(순환 방지)
    events: frozenset = frozenset()   # 근거 사건 id
    hyp_origins: frozenset = frozenset()


def rkey(r: Rule) -> str:
    return f"{r.module_id}/{r.rule_id}"


@dataclass
class AF:
    args: dict = field(default_factory=dict)
    subs_of: dict = field(default_factory=dict)            # aid → 모든 하위 논증 id(자기 포함)
    attacks: set = field(default_factory=set)              # (a, b, type, on_sub)
    defeats: set = field(default_factory=set)              # (a, b)
    grounded: dict = field(default_factory=dict)           # aid → IN/OUT/UNDEC
    preferred: list = field(default_factory=list)          # [set(aid)] (계산된 성분 결합)
    preferred_complete: bool = True
    claims: dict = field(default_factory=dict)             # literal → 상태
    claim_args: dict = field(default_factory=dict)
    claim_pref: dict = field(default_factory=dict)         # literal → (credulous, skeptical)
    undercut_rules: list = field(default_factory=list)
    truncated: bool = False


def _fact_premises(record, lits: set):
    """일반 전제: 기록에서 T 인 literal(부정 포함). 충돌(C)은 x 와 -x 둘 다 전제로(서로 undermine)."""
    out = {}
    for a in sorted({atom(x) for x in lits}):
        fs = record.fact(a)
        evs = frozenset(fs.events)
        if fs.value == "TRUE":
            out.setdefault(a, evs)
        elif fs.value == "FALSE":
            out.setdefault(neg(a), evs)
        elif fs.value == "CONFLICT":
            out.setdefault(a, evs)
            out.setdefault(neg(a), evs)
    return out


def build_af(rules: list, record, priority: dict | None = None, max_pref: int = 16) -> AF:
    usable = [r for r in rules if r.status == "ACTIVE" and r.kind != "CONTEXT"]
    ucut = []
    for r in usable:
        if r.kind == "DEFEASIBLE":
            for x in r.exceptions:
                ucut.append(Rule(f"{r.rule_id}#exc:{x}", r.module_id, "DEFEASIBLE", premises=(x,), conclusion=neg(f"applicable:{rkey(r)}"),
                                 source=r.source, origin="EXCEPTION_UNDERCUT"))
    allr = usable + ucut
    pr = priority or {}
    for r in allr:
        for o in r.priority_over:
            pr.setdefault(rkey(r), set()).add(f"{r.module_id}/{o}")
    hyp = record.hypotheses()
    lits = set()
    for r in allr:
        lits |= set(r.premises) | set(r.conditions) | {r.conclusion}     # 결론 literal 의 관측도 전제로(관측과 반대되는 추론을 공격)
    af = AF(undercut_rules=ucut)
    by_concl: dict = {}
    n = 0
    for lit, evs in sorted(_fact_premises(record, lits).items()):
        n += 1
        origins = frozenset(hyp.get(lit, ())) if lit.startswith("hyp:") else frozenset()
        a = Argument(f"P{n}", lit, None, (), frozenset([lit]), frozenset(), frozenset(), frozenset([lit]), evs, origins)
        af.args[a.aid] = a
        by_concl.setdefault(lit, []).append(a)
    changed, seen = True, set()
    while changed:
        changed = False
        for r in allr:
            ante = list(r.premises) + list(r.conditions)
            pools = [by_concl.get(x, []) for x in ante]
            if any(not p for p in pools):
                continue
            for combo in product(*pools):
                key = (rkey(r), tuple(sorted(c.aid for c in combo)))
                if key in seen:
                    continue
                concls = frozenset().union(*[c.concls for c in combo]) if combo else frozenset()
                if r.conclusion in concls:
                    seen.add(key)
                    continue                                     # 순환: 자기 결론을 하위 논증으로 쓰는 논증 금지
                if len(by_concl.get(r.conclusion, [])) >= ARG_CAP_PER_LITERAL:
                    af.truncated = True
                    seen.add(key)
                    continue
                seen.add(key)
                n += 1
                drs = frozenset().union(*[c.def_rules for c in combo]) if combo else frozenset()
                if r.kind == "DEFEASIBLE":
                    drs = drs | {rkey(r)}
                    last = frozenset([rkey(r)])
                else:
                    last = frozenset().union(*[c.last_def for c in combo]) if combo else frozenset()
                a = Argument(f"A{n}", r.conclusion, r, tuple(c.aid for c in combo),
                             frozenset().union(*[c.premises for c in combo]) if combo else frozenset(), drs, last,
                             concls | {r.conclusion}, frozenset().union(*[c.events for c in combo]) if combo else frozenset(),
                             frozenset().union(*[c.hyp_origins for c in combo]) if combo else frozenset())
                af.args[a.aid] = a
                by_concl.setdefault(r.conclusion, []).append(a)
                changed = True
    # 하위 논증 집합
    def subs(aid):
        if aid in af.subs_of:
            return af.subs_of[aid]
        s = {aid}
        for x in af.args[aid].subs:
            s |= subs(x)
        af.subs_of[aid] = frozenset(s)
        return af.subs_of[aid]
    for aid in af.args:
        subs(aid)
    # attack / defeat
    for A in af.args.values():
        for B in af.args.values():
            for sid in af.subs_of[B.aid]:
                S = af.args[sid]
                typ = None
                if S.top_rule is None and A.conclusion == neg(S.conclusion):
                    typ = "UNDERMINE"
                elif S.top_rule is not None and S.top_rule.kind == "DEFEASIBLE":
                    if A.conclusion == neg(S.conclusion):
                        typ = "REBUT"
                    elif A.conclusion == neg(f"applicable:{rkey(S.top_rule)}"):
                        typ = "UNDERCUT"
                if typ is None:
                    continue
                af.attacks.add((A.aid, B.aid, typ, sid))
                if typ == "UNDERCUT" or not _strictly_better(S, A, pr):
                    af.defeats.add((A.aid, B.aid))
    af.grounded = grounded(af)
    af.preferred, af.preferred_complete = preferred(af, max_pref)
    return af


def _firm_strict(a: Argument) -> bool:
    return not a.def_rules and not a.premises


def _strictly_better(S: Argument, A: Argument, pr: dict) -> bool:
    """S ≻ A ? (last-link, elitist). 출처 있는 우선순위(pr: 상위 규칙 → 하위 규칙 집합)만 사용."""
    if _firm_strict(A):
        return False
    if _firm_strict(S):
        return True
    LS, LA = S.last_def, A.last_def
    if not LS and not LA:
        return False                                   # 일반 전제끼리: 순서 없음
    if not LS and LA:
        return True                                    # 철회 가능 규칙 없는 논증(관측) ≻ 철회 가능 추론
    if LS and not LA:
        return False
    # LA ⊲ LS : ∃ a∈LA ∀ s∈LS : s > a
    return any(all(a in pr.get(s, set()) for s in LS) for a in LA)


def grounded(af: AF) -> dict:
    attackers = {a: set() for a in af.args}
    for x, y in af.defeats:
        attackers[y].add(x)
    lab = {a: None for a in af.args}
    changed = True
    while changed:
        changed = False
        for a in af.args:
            if lab[a] is not None:
                continue
            if all(lab[x] == "OUT" for x in attackers[a]):
                lab[a] = "IN"
                changed = True
            elif any(lab[x] == "IN" for x in attackers[a]):
                lab[a] = "OUT"
                changed = True
    return {a: (v or "UNDEC") for a, v in lab.items()}


def _components(af: AF):
    adj = {a: set() for a in af.args}
    for x, y in af.defeats:
        adj[x].add(y)
        adj[y].add(x)
    seen, comps = set(), []
    for a in sorted(af.args):
        if a in seen:
            continue
        st, comp = [a], set()
        while st:
            x = st.pop()
            if x in comp:
                continue
            comp.add(x)
            st.extend(adj[x] - comp)
        seen |= comp
        comps.append(comp)
    return comps


def preferred(af: AF, max_pref: int):
    """성분별 최대 admissible 집합 열거(작은 성분만). 성분 간 독립이므로 곱으로 결합(결합 수가 크면 성분별 결과만 유지)."""
    defeated_by = {a: set() for a in af.args}
    for x, y in af.defeats:
        defeated_by[y].add(x)
    per_comp, complete = [], True
    for comp in _components(af):
        if len(comp) > max_pref:
            complete = False
            per_comp.append(None)
            continue
        items = sorted(comp)
        adm = []
        for mask in range(1 << len(items)):
            S = {items[i] for i in range(len(items)) if mask >> i & 1}
            if any((x, y) in af.defeats for x in S for y in S):
                continue
            ok = all(any((z, b) in af.defeats for z in S) for a in S for b in defeated_by[a])
            if ok:
                adm.append(frozenset(S))
        maxi = [S for S in adm if not any(S < T for T in adm)]
        per_comp.append(maxi)
    if not complete:
        return [], False
    exts = [frozenset()]
    for maxi in per_comp:
        exts = [e | m for e in exts for m in maxi]
        if len(exts) > 4096:
            return [], False
    return [set(e) for e in exts], True


def claim_status(af: AF, rules: list, simple) -> dict:
    """결론 literal 별 상태. simple: 같은 규칙에 대한 activation.run_simple 결과(조건·전제 미확인 사유 구분용)."""
    out, cargs, cpref = {}, {}, {}
    by = {}
    for a in af.args.values():
        if a.top_rule is not None:
            by.setdefault(a.conclusion, []).append(a.aid)
    concl = sorted({r.conclusion for r in rules if r.kind != "CONTEXT" and r.conclusion})
    for c in concl:
        ids = by.get(c, [])
        cargs[c] = ids
        if ids:
            labs = {af.grounded[i] for i in ids}
            out[c] = "ACCEPTED" if "IN" in labs else ("REJECTED" if labs == {"OUT"} else "UNDECIDED")
            if af.preferred_complete and af.preferred:
                cred = any(i in e for e in af.preferred for i in ids)
                skep = all(any(i in e for i in ids) for e in af.preferred)
                cpref[c] = (cred, skep)
            continue
        evs = [simple.rules.get((r.module_id, r.rule_id)) for r in rules if r.conclusion == c and r.status == "ACTIVE" and r.kind != "CONTEXT"]
        evs = [e for e in evs if e is not None]
        if any(e.activation in ("PENDING", "CONFLICT") or e.firing in ("NOT_FIRED_UNKNOWN", "NOT_FIRED_PENDING") for e in evs):
            out[c] = "INSUFFICIENT_INFORMATION"
        else:
            out[c] = "NOT_APPLICABLE"
    af.claims, af.claim_args, af.claim_pref = out, cargs, cpref
    return out


def rule_outcomes(af: AF) -> tuple[dict, set, set]:
    """규칙 key → 성립 여부(ACCEPTED 논증의 최상위 규칙), UNDECIDED 로 보류된 규칙 key, 기록 충돌 전제에 기대어 보류된 규칙 key."""
    est, held, conflict_held = {}, set(), set()
    neg_prem = {a.conclusion for a in af.args.values() if a.top_rule is None}
    for a in af.args.values():
        if a.top_rule is None:
            continue
        k = rkey(a.top_rule)
        lab = af.grounded[a.aid]
        if lab == "IN":
            est[k] = True
        elif lab == "UNDEC":
            held.add(k)
            if any(neg(p) in neg_prem for p in a.premises):
                conflict_held.add(k)
    held -= {k for k, v in est.items() if v}
    return est, held, conflict_held

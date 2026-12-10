"""비교군 04-B1~B6 실행기(04-B0 = 03A-R1 처리는 evaluation/b0_adapter 에서 03A 코드를 그대로 호출). 모두 같은 환자 기록·시점·지식 버전.

04-B1 질병별 전체 지식 그래프 합집합: 모듈마다 전체 규칙으로 독립 단순 추론 → 판단 합집합(기존 방식 '판단 → 결과 합집합').
04-B2 활성 부분 그래프(전략 E) 추출 + 통합 그래프 구성, 판단은 모듈별 독립 단순 추론(통합이 판단을 바꾸지 않는지 = 의미 보존 확인).
04-B3 B2 + 통합 그래프 위 단순 규칙 적용 조건 재평가(모든 모듈 규칙을 한 추론 공간에서 — 다른 모듈 결론이 조건을 해소할 수 있음).
04-B4 B2 + 제약조건 기반 행동 선택(모듈별 단순 추론 결과의 행동 권고에 CSP).
04-B5 B2 + 논증 기반 재추론(통합 그래프 규칙 전체로 논증 구성, grounded).
04-B6 B4 + B5: 강제 제약을 엄격 규칙으로 논증에 넣고 CSP 결과도 함께 보고.
04-B7 B6 + 증분 갱신(md04/tms.py) — 결과는 B6 과 같아야 한다(동일성 검증), 계산량만 다르다.
변화 원인 태그: KNOWLEDGE_ADDED(지식 버전 차이 — 이 실행기 안에서는 모든 방법이 같은 지식이라 발생하지 않음) / ACCESS_SCOPE(모듈 간 정보 접근 범위) /
  INTEGRATION(추출·통합 자체) / REASONING(논증·제약 알고리즘) / DISPLAY(경고 표시 정책)
"""
from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass, field

from .activation import run_per_module, run_simple
from .argumentation import build_af, claim_status, rkey, rule_outcomes
from .constraints import constraint_rules, solve
from .decide import decide, disposition
from .merge import classify_conflicts, evidence_dependencies, integrate
from .rulegraph import build_graph, extract

METHODS = ("B1", "B2", "B3", "B4", "B5", "B6")
EXCLUSION_LOG_CLAIMS = True     # v1(run_20261125_1049) 은 이 기능 없음 — 결과 보고서에 두 판 모두 보고


@dataclass
class MethodResult:
    method: str
    decisions: dict = field(default_factory=dict)       # module → DiseaseDecision
    dispositions: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)         # 'do:x' → 상태(RECOMMENDED / FORBIDDEN / UNDETERMINED / UNDECIDED / REJECTED / …)
    claims: dict = field(default_factory=dict)          # literal → 상태(논증 방법만)
    rule_evals: dict = field(default_factory=dict)
    established: dict = field(default_factory=dict)     # rule key → bool
    held: set = field(default_factory=set)
    alerts: list = field(default_factory=list)          # (rule key, conclusion, events, state)
    conflicts: list = field(default_factory=list)
    graph_stats: dict = field(default_factory=dict)
    csp: object = None
    af_stats: dict = field(default_factory=dict)
    seconds: float = 0.0
    peak_kib: float = 0.0
    evidence_deps: dict = field(default_factory=dict)
    preferred: dict = field(default_factory=dict)
    excluded: dict = field(default_factory=dict)        # 실행 그래프에서 제외된 규칙 → 초기 판단 사유(v2)
    claim_source: dict = field(default_factory=dict)


def _ev_key(e):
    return (e.module_id, e.rule_id)


def _est_from_simple(res) -> tuple[dict, set]:
    est = {f"{m}/{r}": e.firing.startswith("FIRED") for (m, r), e in res.rules.items()}
    conf = {f"{m}/{r}" for (m, r), e in res.rules.items() if e.firing == "FIRED_CONFLICT"}
    return est, conf


def _decisions(modules, evals, est: dict, conf: set, held: set = frozenset(), origins: dict | None = None) -> dict:
    out = {}
    for m in modules:
        e_local = {k: v for k, v in evals.items() if k[0] == m.module_id}
        est_l = {k.split("/", 1)[1]: v for k, v in est.items() if k.split("/", 1)[0] == m.module_id}
        conf_l = {k.split("/", 1)[1] for k in conf if k.split("/", 1)[0] == m.module_id}
        held_l = {k.split("/", 1)[1] for k in held if k.split("/", 1)[0] == m.module_id}
        dec_rules = {r.rule_id for r in m.rules if r.conclusion.startswith(("cue:", "sup:", "weak:", "rec:"))}
        held_dec = held_l & dec_rules
        d = decide(m, e_local, {**est_l, **{h: True for h in held_dec}}, conf_l | held_dec, held_dec,
                   (origins or {}).get(m.module_id, ()))
        out[m.module_id] = d
    return out


def _alerts(modules, est: dict, held: set, record, used_events: dict) -> list:
    out = []
    for m in modules:
        for r in m.rules:
            if not r.alert:
                continue
            k = f"{m.module_id}/{r.rule_id}"
            if est.get(k) or k in held:
                out.append((k, r.conclusion, tuple(sorted(used_events.get(k, ()))), "HELD" if k in held and not est.get(k) else "SHOWN"))
    return out


def _used_events_simple(modules, record) -> dict:
    out = {}
    for m in modules:
        for r in m.rules:
            evs = set()
            for x in r.premises:
                evs |= set(record.fact(x.lstrip("-")).events)
            out[f"{m.module_id}/{r.rule_id}"] = evs
    return out


def _hyp_origins_simple(modules, record, est) -> dict:
    hyp = record.hypotheses()
    out = {}
    for m in modules:
        org = set()
        for r in m.rules:
            if est.get(f"{m.module_id}/{r.rule_id}"):
                for x in r.premises:
                    if x.startswith("hyp:"):
                        org |= hyp.get(x, set())
        # 가설이 상태를 거쳐 조건으로 들어간 경우
        for r in m.rules:
            if est.get(f"{m.module_id}/{r.rule_id}") and any(c.startswith("state:") for c in r.conditions):
                for c in r.conditions:
                    if c.startswith("state:"):
                        org |= hyp.get("hyp:" + c[6:], set())
        out[m.module_id] = tuple(sorted(org))
    return out


def run_method(method: str, modules: list, record, extraction: str = "E", depth: int = 2, measure_memory: bool = False,
               priority: dict | None = None) -> MethodResult:
    if measure_memory:
        tracemalloc.start()
    t0 = time.perf_counter()
    res = MethodResult(method)
    integ = integrate(modules)
    mods = integ.modules
    full_g = build_graph(mods)
    if method == "B1":
        per = run_per_module(mods, record)
        evals = {k: v for r in per.values() for k, v in r.rules.items()}
        est, conf = {}, set()
        for r in per.values():
            e, c = _est_from_simple(r)
            est.update(e)
            conf |= c
        res.graph_stats = full_g.stats()
        res.rule_evals, res.established = evals, est
        ue = _used_events_simple(mods, record)
        res.decisions = _decisions(mods, evals, est, conf, origins=_hyp_origins_simple(mods, record, est))
        res.actions = _per_module_actions(integ.rules, est, per)
    else:
        per0 = run_per_module(mods, record)                      # 질병별 초기 판단
        merged0 = type(next(iter(per0.values())))() if per0 else None
        if merged0 is not None:
            for r in per0.values():
                merged0.rules.update(r.rules)
        sub = extract(full_g, extraction, record=record, simple=merged0, depth=depth)
        # 다른 모듈 결론에 의존하는 규칙(STEP 9)은 E 에서 반드시 포함
        if extraction == "E":
            from .rulegraph import _materialize, _rule_closure, rid
            dep_rules = {rid(r) for r in integ.rules if any(f"{r.module_id}/{r.rule_id}" == d[0] for d in integ.cross_module_deps)}
            if dep_rules - set(sub.rules):
                keep = set(sub.nodes) | _materialize(full_g, _rule_closure(full_g, dep_rules, include_attackers=True))
                sub = full_g.subgraph(keep)
        res.graph_stats = sub.stats()
        sub_rules = sub.rule_list()
        # 제외 기록(v2, 2026-11-25 결과 확인 후 추가 — 사양 '제외 이유를 반드시 기록'): 실행 그래프에서 빠진 규칙과 초기 판단 사유
        in_sub = {(r.module_id, r.rule_id) for r in sub_rules}
        res.excluded = {f"{r.module_id}/{r.rule_id}": {"activation": merged0.rules[(r.module_id, r.rule_id)].activation,
                                                        "firing": merged0.rules[(r.module_id, r.rule_id)].firing,
                                                        "reason": merged0.rules[(r.module_id, r.rule_id)].reason, "conclusion": r.conclusion}
                        for r in integ.rules if (r.module_id, r.rule_id) not in in_sub and (r.module_id, r.rule_id) in merged0.rules}
        sub_mods = []
        for m in mods:
            from .model import Module
            rs = [r for r in sub_rules if r.module_id == m.module_id]
            sub_mods.append(Module(m.module_id, m.version, m.disease_concept, rs,
                                   [c for c in m.constraints if any(f"cons:{m.module_id}/{c.cid}" == n for n in sub.constraints)],
                                   m.sources, m.scope, m.concept_map, m.concept_relations, m.meta, m.synthetic))
        ue = _used_events_simple(sub_mods, record)
        if method in ("B2", "B4"):
            per = run_per_module(sub_mods, record)
            evals = {k: v for r in per.values() for k, v in r.rules.items()}
            est, conf = {}, set()
            for r in per.values():
                e, c = _est_from_simple(r)
                est.update(e)
                conf |= c
            res.rule_evals, res.established = evals, est
            res.decisions = _decisions(sub_mods, evals, est, conf, origins=_hyp_origins_simple(sub_mods, record, est))
            acts = {r.conclusion for r in sub_rules if est.get(f"{r.module_id}/{r.rule_id}") and r.conclusion.startswith("do:")}
            res.actions = _per_module_actions(sub_rules, est, per)
            if method == "B4":
                comb = run_simple(sub_rules, record)
                res.csp = solve(sorted(acts), [c for m in sub_mods for c in m.constraints], comb._val)
                base = dict(res.actions)
                res.actions = {a: (base.get(a) if base.get(a) == "CONFLICT_UNRESOLVED" else
                                   {"ALLOWED": "RECOMMENDED", "FORBIDDEN": "FORBIDDEN_BY_CONSTRAINT", "UNDETERMINED": "UNDETERMINED_BY_CONSTRAINT"}[s])
                               for a, s in res.csp.action_status.items()}
        elif method == "B3":
            comb = run_simple(sub_rules, record)
            evals = comb.rules
            est, conf = _est_from_simple(comb)
            res.rule_evals, res.established = evals, est
            res.decisions = _decisions(sub_mods, evals, est, conf, origins=_hyp_origins_simple(sub_mods, record, est))
            vals = comb.values
            res.actions = {}
            for r in sub_rules:
                if r.conclusion.startswith("do:") and est.get(f"{r.module_id}/{r.rule_id}"):
                    res.actions[r.conclusion] = "CONFLICT_UNRESOLVED" if vals.get(r.conclusion) == "C" else "RECOMMENDED"
        elif method in ("B5", "B6"):
            rules = list(sub_rules)
            cons = [c for m in sub_mods for c in m.constraints]
            if method == "B6":
                rules += constraint_rules(cons)
            comb = run_simple(rules, record)
            af = build_af(rules, record, priority=dict(priority or {}))
            claims = claim_status(af, rules, comb)
            est, held, conflict_held = rule_outcomes(af)
            res.claims, res.held = claims, held
            res.rule_evals = comb.rules
            res.established = est
            origins = {}
            for m in sub_mods:
                o = set()
                for a in af.args.values():
                    if a.top_rule is not None and a.top_rule.module_id == m.module_id and af.grounded[a.aid] in ("IN", "UNDEC"):
                        o |= set(a.hyp_origins)
                origins[m.module_id] = tuple(sorted(o))
            res.decisions = _decisions(sub_mods, comb.rules, est, set(), held, origins)
            for a in af.args.values():
                if a.top_rule is not None:
                    ue.setdefault(rkey(a.top_rule), set())
                    ue[rkey(a.top_rule)] |= set(a.events)
            res.actions = {c: {"ACCEPTED": "RECOMMENDED", "UNDECIDED": "UNDECIDED_REVIEW", "REJECTED": "REJECTED_BY_ARGUMENT"}.get(s, s)
                           for c, s in claims.items() if c.startswith("do:")}
            res.af_stats = {"arguments": len(af.args), "attacks": len(af.attacks), "defeats": len(af.defeats),
                            "attack_types": {t: sum(1 for x in af.attacks if x[2] == t) for t in ("REBUT", "UNDERMINE", "UNDERCUT")},
                            "preferred_extensions": len(af.preferred) if af.preferred_complete else None, "truncated": af.truncated}
            res.preferred = {c: v for c, v in af.claim_pref.items()}
            if method == "B6":
                acts = sorted({r.conclusion for r in sub_rules if r.conclusion.startswith("do:")
                               and (est.get(f"{r.module_id}/{r.rule_id}") or f"{r.module_id}/{r.rule_id}" in held)})
                res.csp = solve(acts, cons, comb._val)
        else:
            raise ValueError(method)
    if EXCLUSION_LOG_CLAIMS and res.claims is not None and res.method in ("B5", "B6"):
        for k, x in sorted(res.excluded.items()):                  # 실행 그래프 밖 결론: 제외 기록에서 NOT_APPLICABLE(사유 보존)
            c = x["conclusion"]
            if c and c not in res.claims and (x["activation"] in ("INACTIVE", "PROHIBITED", "DEPRECATED") or x["firing"] == "NOT_FIRED_FALSE"):
                res.claims[c] = "NOT_APPLICABLE"
                res.claim_source[c] = "EXCLUSION_LOG:" + k
        res.actions = {c: {"ACCEPTED": "RECOMMENDED", "UNDECIDED": "UNDECIDED_REVIEW", "REJECTED": "REJECTED_BY_ARGUMENT"}.get(st, st)
                       for c, st in res.claims.items() if c.startswith("do:")}
    res.dispositions = {m: disposition(d) for m, d in res.decisions.items()}
    res.alerts = _alerts(mods, res.established, res.held, record, ue)
    res.conflicts = classify_conflicts(integ, record, res.rule_evals, res.decisions, {**res.established, **{h: True for h in res.held}})
    res.evidence_deps = evidence_dependencies(record, {tuple(k.split("/", 1)): v for k, v in ue.items() if res.established.get(k)})
    res.seconds = time.perf_counter() - t0
    if measure_memory:
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        res.peak_kib = peak / 1024
    return res


def _per_module_actions(rules, est: dict, per: dict) -> dict:
    """B1·B2·B4 공정성 보정(v3): 모듈 안에서 같은 행동에 반대 결론이 함께 발화하면(값 C) CONFLICT_UNRESOLVED 로 보고."""
    out = {}
    for r in rules:
        if r.conclusion.startswith("do:") and est.get(f"{r.module_id}/{r.rule_id}"):
            v = per[r.module_id].values.get(r.conclusion) if r.module_id in per else None
            out[r.conclusion] = "CONFLICT_UNRESOLVED" if (v == "C" or out.get(r.conclusion) == "CONFLICT_UNRESOLVED") else "RECOMMENDED"
    return out


ACTION_CATEGORY = {"RECOMMENDED": "REC", "CONFLICT_UNRESOLVED": "REVIEW", "UNDECIDED_REVIEW": "REVIEW", "UNDETERMINED_BY_CONSTRAINT": "REVIEW"}


def action_categories(actions: dict) -> dict:
    """비교용 정규화(v3): REC(권고) / REVIEW(검토 요청) — 그 밖(거부·금지·적용 불가·정보 부족·미등장)은 '권고 없음'으로 생략."""
    return {a: ACTION_CATEGORY[s] for a, s in sorted(actions.items()) if s in ACTION_CATEGORY}


def summary(res: MethodResult) -> dict:
    return {"method": res.method, "status": {m: d.status for m, d in sorted(res.decisions.items())},
            "disposition": dict(sorted(res.dispositions.items())), "actions": dict(sorted(res.actions.items())),
            "action_cat": action_categories(res.actions),
            "review": {m: d.review_required for m, d in sorted(res.decisions.items())},
            "held": sorted(res.held), "alerts_shown": sum(1 for a in res.alerts if a[3] == "SHOWN"),
            "alerts_held": sum(1 for a in res.alerts if a[3] == "HELD"), "conflict_types": sorted({c["type"] for c in res.conflicts}),
            "graph": res.graph_stats, "af": res.af_stats}

"""04B 증분 갱신 기반: 선택(B3) → 선택된 규칙의 연결 성분별 계산 결과 캐시 → 새 근거가 오면 사실 지문이 바뀐 성분만 다시 계산.

성분 사이에는 논증·도출·실패-부정 상호작용이 없다(공유 원자가 없음) → 성분별 결과 합 = 선택 부분 전체 결과(04 tms 와 같은 원리).
캐시 키 = (지식 버전 토큰, 성분 규칙 키, 성분 원자들의 사실 지문, 환자 id, 판단 시점) — 다른 환자·시점·지식 버전 재사용 불가.
결론이 같아도 근거 사건이 바뀌면 지문이 바뀌어 다시 계산(설명 정보 갱신 누락 방지). 판단·행동·경고는 매번 합쳐서 다시 만든다(저비용).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from md04.activation import run_simple, classify
from md04.argumentation import build_af, claim_status, rkey, rule_outcomes
from md04.constraints import solve
from md04.decide import disposition
from md04.model import atom, is_neg
from md04.tms import _uf_components

from . import engine as EN


@dataclass
class IncState:
    cache: dict = field(default_factory=dict)
    last_log: dict = field(default_factory=dict)


def _fp(rec, atoms):
    out = []
    for a in sorted(atoms):
        f = rec.fact(a)
        out.append((a, f.value, f.reason, f.events))
    return tuple(out)


def evaluate_inc(kb, record, state: IncState, selective: bool = True):
    t0 = time.perf_counter()
    rec = EN.CountingRecord(record)
    idx = EN.select_closure(kb, rec)
    rules = [kb.rules[i] for i in sorted(idx)]
    comps, atoms_of = _uf_components(rules)
    claims, est, held, evals = {}, {}, set(), {}
    vals = {}
    recomputed, reused = 0, 0
    for root, rs in comps.items():
        key = (kb.version_token, tuple(sorted(f"{r.module_id}/{r.rule_id}" for r in rs)), _fp(rec, atoms_of[root]), record.patient_id, record.as_of)
        hit = state.cache.get(key)
        if hit is None:
            simple = run_simple(rs, rec)
            sig = EN._conflict_signals(rs, simple, rec)
            if (not selective) or atoms_of[root] & sig or any(f"applicable:{rkey(r)}" in sig for r in rs):
                af = build_af(rs, rec)
                cs = claim_status(af, rs, simple)
                e2, h2, _ = rule_outcomes(af)
                ce = {f"{r.module_id}/{r.rule_id}": bool(e2.get(rkey(r))) for r in rs}
                ch = set(h2)
            else:
                cs, ce, ch = EN._claims_from_simple(rs, simple)
            hit = (cs, ce, ch, dict(simple.rules), dict(simple.values))
            state.cache[key] = hit
            recomputed += len(rs)
        else:
            reused += len(rs)
        claims.update(hit[0])
        est.update(hit[1])
        held |= hit[2]
        evals.update(hit[3])
        vals.update(hit[4])
    res = EN.Result("04B-INC", total=len(kb.rules), selected=len(rules), rule_evals=evals)

    def val(lit):
        f = rec.fact(atom(lit)).value
        v = {"TRUE": "T", "FALSE": "F", "UNKNOWN": "U", "CONFLICT": "C"}[f]
        d = vals.get(atom(lit))
        if v == "U" and d is not None:
            v = d
        elif d in ("T", "F") and v in ("T", "F") and d != v:
            v = "C"
        return {"T": "F", "F": "T"}.get(v, v) if is_neg(lit) else v

    used = {atom(r.conclusion) for r in rules}
    sel_set = {(r.module_id, r.rule_id) for r in rules}
    counters = {"lazy": 0, "lazy_extra_rules": 0}

    class _S:                       # LazyVal 이 쓰는 최소 인터페이스(성분 합친 값)
        pass
    s0 = _S()
    s0._val = val
    lazy = EN.LazyVal(kb, rules, rec, s0, counters)
    for c, s in list(claims.items()):
        if s != "NOT_APPLICABLE":
            continue
        for i in kb.producers.get(atom(c), ()):
            r = kb.rules[i]
            if r.conclusion != c or (r.module_id, r.rule_id) in sel_set or r.status != "ACTIVE":
                continue
            e = classify(r, lazy)
            counters["lazy"] += 1
            if e.activation in ("PENDING", "CONFLICT") or e.firing in ("NOT_FIRED_UNKNOWN", "NOT_FIRED_PENDING"):
                claims[c] = "INSUFFICIENT_INFORMATION"
                break
    res.claims, res.established, res.held = claims, est, held
    res.decisions = EN._decisions(kb, evals, est, held, lazy, counters, used)
    res.dispositions = {m: disposition(d) for m, d in res.decisions.items()}
    res.actions = {c: {"ACCEPTED": "RECOMMENDED", "UNDECIDED": "UNDECIDED_REVIEW", "REJECTED": "REJECTED_BY_ARGUMENT"}.get(s, s)
                   for c, s in claims.items() if c.startswith("do:")}
    acts = sorted({r.conclusion for r in rules if r.conclusion.startswith("do:") and (est.get(f"{r.module_id}/{r.rule_id}") or
                                                                                         f"{r.module_id}/{r.rule_id}" in held)})
    res.csp = solve(acts, [c for c in kb.constraints if set(c.actions) & set(acts)], val)
    for m in kb.modules:
        for r in m.rules:
            k = f"{m.module_id}/{r.rule_id}"
            if r.alert and (est.get(k) or k in held):
                evs = set()
                for x in r.premises:
                    evs |= set(rec.fact(x.lstrip("-")).events)
                res.alerts.append((k, r.conclusion, tuple(sorted(evs)), "HELD" if k in held and not est.get(k) else "SHOWN"))
    sel_keys = {f"{r.module_id}/{r.rule_id}" for r in rules}
    res.not_evaluated = {r.conclusion for r in kb.rules if f"{r.module_id}/{r.rule_id}" not in sel_keys} - set(claims)
    res.fact_calls = rec.calls
    res.timings["total"] = time.perf_counter() - t0
    state.last_log = {"recomputed_rules": recomputed, "reused_rules": reused, "selected": len(rules), "total": len(kb.rules), "components": len(comps)}
    return res


def evaluate_inc_safe(kb, record, state: IncState, selective: bool = True):
    """증분 경로 + 안전 복귀(전체 B0). 복귀 사유는 결과 fallback 과 state.last_log 에 기록."""
    try:
        r = evaluate_inc(kb, record, state, selective)
        r.fallback = ""
        return r
    except EN.Fallback as e:
        r = EN.evaluate(kb, record, "04B-B0")
        r.method, r.fallback = "04B-INC", str(e)
        state.last_log = {"recomputed_rules": len(kb.rules), "reused_rules": 0, "selected": len(kb.rules), "total": len(kb.rules), "fallback": str(e)}
        return r

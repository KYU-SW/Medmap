"""STEP 3-A B6s v2 진입점. md04b engine.evaluate 의 B6s 경로 본문을 복사해 선택 함수만 select_closure_v2 로 바꿨다(원본 무수정).
FIX·R2 와 같은 순서(지식 최신 확인 → 유효 기록 → 평가 → 행동 안전 정책 → 설명)."""
from __future__ import annotations

import time

from md04.activation import classify, run_simple
from md04.argumentation import build_af, claim_status, rkey, rule_outcomes
from md04.constraints import solve
from md04.decide import disposition
from md04.model import atom
from md04.tms import _uf_components
from md04b import engine as EN
from md04bfix import engine_fix as EF
from md04bfix.kb_fix import ensure_current

from .select3a import select_closure_v2

METHOD = "04B-B6s-v2"


def evaluate_b6s_v2(kb, record):
    t_all = time.perf_counter()
    res = EN.Result(METHOD, total=len(kb.rules))
    rec = EN.CountingRecord(record, None)
    t = time.perf_counter()
    idx = select_closure_v2(kb, rec)
    res.timings["select"] = time.perf_counter() - t
    rules = [kb.rules[i] for i in sorted(idx)]
    res.selected = len(rules)
    t = time.perf_counter()
    simple = run_simple(rules, rec)
    res.timings["simple"] = time.perf_counter() - t
    res.rules_classified = len(rules)
    res.rule_evals = simple.rules
    res.fired = sum(1 for e in simple.rules.values() if e.firing.startswith("FIRED"))
    t = time.perf_counter()
    sig = EN._conflict_signals(rules, simple, rec)
    comps, atoms_of = _uf_components(rules)
    claims, est, held = EN._claims_from_simple(rules, simple)
    for root, rs in comps.items():
        if atoms_of[root] & sig or any(f"applicable:{rkey(r)}" in sig for r in rs):
            af = build_af(rs, rec)
            cs = claim_status(af, rs, simple)
            e2, h2, _ = rule_outcomes(af)
            res.arg_rules += len(rs)
            for r in rs:
                est[f"{r.module_id}/{r.rule_id}"] = bool(e2.get(rkey(r)))
            held |= h2
            claims.update(cs)
    res.timings["argument"] = time.perf_counter() - t
    t = time.perf_counter()
    counters = {"lazy": 0, "lazy_extra_rules": 0}
    lazy_val = EN.LazyVal(kb, rules, rec, simple, counters)
    sel_set = {(r.module_id, r.rule_id) for r in rules}
    for c, s in list(claims.items()):
        if s != "NOT_APPLICABLE":
            continue
        for i in kb.producers.get(atom(c), ()):
            r = kb.rules[i]
            if r.conclusion != c or (r.module_id, r.rule_id) in sel_set or r.status != "ACTIVE":
                continue
            e = classify(r, lazy_val)
            counters["lazy"] += 1
            if e.activation in ("PENDING", "CONFLICT") or e.firing in ("NOT_FIRED_UNKNOWN", "NOT_FIRED_PENDING"):
                claims[c] = "INSUFFICIENT_INFORMATION"
                break
    res.claims, res.established, res.held = claims, est, held
    res.decisions = EN._decisions(kb, simple.rules, est, held, lazy_val, counters, {atom(r.conclusion) for r in rules})
    res.lazy_classified = counters["lazy"]
    res.dispositions = {m: disposition(d) for m, d in res.decisions.items()}
    res.actions = {c: {"ACCEPTED": "RECOMMENDED", "UNDECIDED": "UNDECIDED_REVIEW", "REJECTED": "REJECTED_BY_ARGUMENT"}.get(s, s)
                   for c, s in claims.items() if c.startswith("do:")}
    acts = sorted({r.conclusion for r in rules if r.conclusion.startswith("do:") and (est.get(f"{r.module_id}/{r.rule_id}") or
                                                                                         f"{r.module_id}/{r.rule_id}" in held)})
    res.csp = solve(acts, [c for c in kb.constraints if set(c.actions) & set(acts)], simple._val)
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
    res.timings["output"] = time.perf_counter() - t
    res.fact_calls, res.cache_hits = rec.calls, rec.hits
    res.timings["total"] = time.perf_counter() - t_all
    return res


def evaluate(kb, store, record):
    """EF.evaluate 와 같은 안전 처리(오류 → 04B-B0 전체 기준선, 그 실패 → 계산 실패 결과)."""
    t0 = time.perf_counter()
    kb, note = ensure_current(kb, store)
    fix = EF.as_fix(record)
    plain = EF.usable_record(fix)
    try:
        r = evaluate_b6s_v2(kb, plain)
        r.fallback = note
    except Exception as e:  # noqa: BLE001
        try:
            r = EN.evaluate(kb, plain, "04B-B0")
            r.method, r.fallback = METHOD, ";".join(x for x in (note, f"FALLBACK_B0:{type(e).__name__}") if x)
        except Exception as e2:  # noqa: BLE001
            return EF.failed_result(kb, METHOD, f"{type(e).__name__}/{type(e2).__name__}"), kb
    try:
        EF._attach(r, kb, fix, plain)
    except Exception as e:  # noqa: BLE001
        return EF.failed_result(kb, METHOD, f"SAFETY_LAYER:{type(e).__name__}"), kb
    r.computation_failed = False
    r.timings["total_fix"] = time.perf_counter() - t0
    return r, kb

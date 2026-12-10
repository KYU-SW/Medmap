"""[STEP 3-A 사본: mdr2/inc_r2.py 와 같고 선택 함수만 select_closure_v2] 04B-TEMPORAL-R2 증분 엔진. mdtemp.inc_t 의 본문을 복사해 두 곳만 바꿨다(원본 무수정):
  1 기록 계층 = R2Record(as_r2) — 정정·철회 수정 반영
  2 opt=True(PERF-B4, 병목 측정 후 추가): B3 모드에서 쓰지 않는 전체 사건 내용 해시·시점 목록 생략, 사건 내용 해시를 사건 값(동등성) 기준으로 메모,
    개념 의미 서명을 (개념, 유효 사건 메모 해시, 사실 상태) 로 계산. 서명이 담는 정보(유효 사건 전 필드 + 사실 상태)는 같고 정규화 계산만 줄인다.
  성분 계산·병합·출력은 inc_t 와 같은 함수(_comp_result·changed_concepts·points_of·TempState) 를 import 해서 쓴다. 단계별 시간(t_component_loop) 추가.
"""
from __future__ import annotations

import time

from md04.activation import classify
from md04.constraints import solve
from md04.decide import disposition
from md04.model import atom, is_neg
from md04.tms import _uf_components
from md04b import engine as EN
from md04bfix import engine_fix as EF
from md04bfix.kb_fix import ensure_current

import _paths  # noqa: F401
from mdtemp import record_t as RT
from mdtemp.inc_t import MODES, POLICY as POLICY_T, TempState, _comp_result, changed_concepts, points_of  # noqa: F401

from mdr2.record_r2 import R2_POLICY, as_r2
from .select3a import select_closure_v2

POLICY = POLICY_T + "|" + R2_POLICY + "|select_v2@2026-11-27"
_DIGEST = {}


def _digest(e):
    """사건 내용 해시 메모(키 = 사건 값 자체 — 동등성 비교라 내용이 같을 때만 재사용). 크기 상한."""
    k = (type(e.value).__name__, type(e.ref_high).__name__, type(e.ref_low).__name__, e)       # 1 == 1.0 == True 이므로 형도 키에
    try:
        h = _DIGEST.get(k)
    except TypeError:
        return RT._h(RT.full_content(e))
    if h is None:
        h = RT._h(RT.full_content(e))
        if len(_DIGEST) > 200000:
            _DIGEST.clear()
        _DIGEST[k] = h
    return h


def _sig_opt(rec, concept, logic_only):
    k = ("opt", concept, logic_only)
    s = rec._sig.get(k)
    if s is None:
        if logic_only:
            s = rec.effective_signature(concept, True)
        else:
            evs = rec._index.get(concept, ())
            f = rec.fact(concept)
            body = sorted(_digest(rec._orig.get(e.event_id, e)) + ":" + e.status for e in evs)
            s = RT._h([POLICY, rec.patient_id, concept, [f.value, f.reason, list(f.events)], body])
        rec._sig[k] = s
    return s


def scope_of(rec, scope) -> tuple:
    return (rec.patient_id,) + tuple(scope)


def reset_reason(p, sc, kb, rec) -> str:
    if p is None:
        return ""
    if p["scope"] != sc:
        return "SCOPE_CHANGED"
    if p["khash"] != kb.content_hash:
        return "KNOWLEDGE_CHANGED"
    if rec.as_of < p["as_of"]:
        return "AS_OF_BACKWARD"
    return ""


def cache_key(kb, mode, sc, rk, fp) -> tuple:
    return (kb.content_hash, POLICY, mode, sc, rk, fp)


def select(kb, crec):
    return select_closure_v2(kb, crec)                  # STEP 3-A: 충돌 값 전파 선택


def evaluate(kb, store, record, state: TempState, mode: str = "TEMP-B3", scope: tuple = (), opt: bool = False):
    t0 = time.perf_counter()
    kb, note = ensure_current(kb, store)
    rec = as_r2(record)
    if hasattr(record, "time_states"):
        rec.time_states, rec.lab_registry = record.time_states, getattr(record, "lab_registry", {})
    sc = scope_of(rec, scope)
    p = state.prev
    reason = reset_reason(p, sc, kb, rec)
    if reason:
        state.reset()
        p = None
    try:
        r = _evaluate(kb, rec, state, mode, sc, p, opt)
        fb = reason
    except Exception as e:  # noqa: BLE001
        state.reset()
        plain = EF.usable_record(rec)
        try:
            r = EN.evaluate(kb, plain, "04B-B0")
        except Exception as e2:  # noqa: BLE001
            return EF.failed_result(kb, mode, f"{type(e).__name__}/{type(e2).__name__}"), kb
        r.method, fb = mode, f"FALLBACK_B0:{type(e).__name__}"
        state.log = {"recomputed_rules": len(kb.rules), "reused_rules": 0, "selected": len(kb.rules), "total": len(kb.rules), "fallback_full": 1}
    r.fallback = ";".join(x for x in (note, fb) if x)
    try:
        t = time.perf_counter()
        EF._attach(r, kb, rec, EF.usable_record(rec))
        state.log["t_safety_output"] = time.perf_counter() - t
    except Exception as e:  # noqa: BLE001
        state.reset()
        return EF.failed_result(kb, mode, f"SAFETY_LAYER:{type(e).__name__}"), kb
    r.computation_failed = False
    state.log["reset_reason"] = reason
    state.log["t_total"] = time.perf_counter() - t0
    r.timings["total_fix"] = state.log["t_total"]
    return r, kb


def _evaluate(kb, rec, state, mode, sc, p, opt=False):
    logic = mode == "TEMP-B5"
    plain = EF.usable_record(rec)
    crec = EN.CountingRecord(plain)
    t = time.perf_counter()
    idx = select(kb, crec)
    rules = [kb.rules[i] for i in sorted(idx)]
    comps, atoms_of = _uf_components(rules)
    t_sel = time.perf_counter() - t
    t = time.perf_counter()
    if opt and mode not in ("TEMP-B4", "TEMP-B5"):
        contents, pts = None, None                     # PERF-B4: B3 모드는 작업 목록을 쓰지 않으므로 전체 사건 내용 해시·시점 목록을 만들지 않는다
    else:
        contents = {e.event_id: _digest(e) if opt else RT._h(RT.full_content(e)) for e in rec.events}
        pts = points_of(rec)
    changed = None
    if mode in ("TEMP-B4", "TEMP-B5") and p is not None:
        changed = changed_concepts(p, rec, contents)
    volatile = {lit for lit, st in getattr(rec, "time_states", {}).items() if not st.supported} if mode != "TEMP-B2" else set()
    t_work = time.perf_counter() - t
    claims, est, held, evals, vals = {}, {}, set(), {}, {}
    recomputed = reused = sig_calls = reused_no_sig = comp_recomputed = 0
    t_sig = 0.0
    results = {}
    as_of_moved = p is not None and rec.as_of != p["as_of"]
    t_loop0 = time.perf_counter()
    for root, rs in comps.items():
        rk = tuple(sorted(f"{r.module_id}/{r.rule_id}" for r in rs))
        atoms = atoms_of[root]
        force = bool(atoms & volatile) and (as_of_moved or p is None)
        hit = None
        if changed is not None and not force and rk in p["results"] and not (atoms & changed):
            hit = p["results"][rk]
            reused_no_sig += 1
        if hit is None:
            ts = time.perf_counter()
            fp = tuple((a, (_sig_opt(rec, a, logic) if opt else rec.effective_signature(a, logic))) for a in sorted(atoms))
            sig_calls += len(atoms)
            t_sig += time.perf_counter() - ts
            key = cache_key(kb, mode, sc, rk, fp)
            hit = None if force else state.cache.get(key)
            if hit is None:
                hit = _comp_result(rs, crec, atoms)
                state.cache[key] = hit
                if len(state.cache) > state.max_entries:
                    state.cache.popitem(last=False)
                    state.evictions += 1
                recomputed += len(rs)
                comp_recomputed += 1
            else:
                state.cache.move_to_end(key)
                reused += len(rs)
        else:
            reused += len(rs)
        results[rk] = hit
        claims.update(hit[0])
        est.update(hit[1])
        held |= hit[2]
        evals.update(hit[3])
        vals.update(hit[4])
    t_comp_loop = time.perf_counter() - t_loop0
    t = time.perf_counter()
    res = EN.Result(mode, total=len(kb.rules), selected=len(rules), rule_evals=evals)

    def val(lit):
        f = crec.fact(atom(lit)).value
        v = {"TRUE": "T", "FALSE": "F", "UNKNOWN": "U", "CONFLICT": "C"}[f]
        d = vals.get(atom(lit))
        if v == "U" and d is not None:
            v = d
        elif d in ("T", "F") and v in ("T", "F") and d != v:
            v = "C"
        return {"T": "F", "F": "T"}.get(v, v) if is_neg(lit) else v

    sel_set = {(r.module_id, r.rule_id) for r in rules}
    counters = {"lazy": 0, "lazy_extra_rules": 0}

    class _S:
        pass
    s0 = _S()
    s0._val = val
    lazy = EN.LazyVal(kb, rules, crec, s0, counters)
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
    res.decisions = EN._decisions(kb, evals, est, held, lazy, counters, {atom(r.conclusion) for r in rules})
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
                    evs |= set(crec.fact(x.lstrip("-")).events)
                res.alerts.append((k, r.conclusion, tuple(sorted(evs)), "HELD" if k in held and not est.get(k) else "SHOWN"))
    sel_keys = {f"{r.module_id}/{r.rule_id}" for r in rules}
    res.not_evaluated = {r.conclusion for r in kb.rules if f"{r.module_id}/{r.rule_id}" not in sel_keys} - set(claims)
    res.fired = sum(1 for e in evals.values() if e.firing.startswith("FIRED"))
    res.fact_calls = crec.calls
    t_out = time.perf_counter() - t
    state.prev = {"scope": sc, "as_of": rec.as_of, "khash": kb.content_hash, "results": results, "contents": contents,
                  "events": {e.event_id: e for e in rec.events}, "points": pts}
    state.log = {"recomputed_rules": recomputed, "reused_rules": reused, "selected": len(rules), "total": len(kb.rules), "components": len(comps),
                 "components_recomputed": comp_recomputed, "components_reused_without_signature": reused_no_sig, "signature_calls": sig_calls,
                 "changed_concepts": None if changed is None else len(changed), "time_points": len(pts or ()), "volatile_time_literals": len(volatile),
                 "cache_entries": len(state.cache), "cache_evictions": state.evictions, "fact_calls": crec.calls,
                 "t_select": t_sel, "t_component_loop": t_comp_loop, "t_worklist": t_work, "t_signature": t_sig, "t_merge_output": t_out}
    return res

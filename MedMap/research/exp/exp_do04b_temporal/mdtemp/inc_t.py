"""04B-TEMPORAL 증분 엔진. md04b incremental.evaluate_inc 의 성분 계산 본문을 재사용하되 캐시 키에서 판단 시점을 뺀다.

성분 캐시 키 = (지식 내용 해시, 정책 버전, 범위(환자·방문·매핑·가설), 성분 규칙 키, 성분 원자들의 유효 의미 서명)
  유효 의미 서명(record_t.effective_signature)은 판단 시점 T 를 포함하지 않는다 → T 만 바뀌고 유효 사건·사실 상태가 같으면 재사용.
  T 의 영향은 '어떤 사건이 유효한가'(가용·정정·철회)와 시간 조건 파생 사건의 상태로만 들어오며, 둘 다 서명에 반영된다.
비교군(모드):
  TEMP-B2 유효 사실·근거 지문(보수: 유효 사건 전 필드 + 사실 상태)
  TEMP-B3 B2 + 시간 조건 추적: 지원하지 않는 시간 연산이 있는 성분은 T 가 바뀌면 항상 재계산(만료 경계는 서명이 반영)
  TEMP-B4 B3 + 시간 작업 목록: 직전 단계 이후 (T_prev, T] 에 가용·철회·정정·시간 경계가 든 개념과 내용이 바뀐 사건의 개념만 '변경'으로 보고,
          규칙 집합이 같고 원자가 변경 개념과 겹치지 않는 성분은 서명 계산 없이 직전 결과를 재사용
  TEMP-B5 B4 + 의미 계층 서명(사실 계산 필드만): 출처·근거 사건 id 만 바뀐 경우 논리 결과 재사용, 설명(근거 시점·출처)은 매번 새로 생성
판단·행동·경고·행동 안전 정책·설명은 성분 결과를 합친 뒤 매 단계 다시 만든다(캐시하지 않음).
안전 복귀(전체 재계산 = 상태 폐기 후 빈 캐시로 같은 경로): 판단 시점 역행, 범위 변경, 지식 내용 변경. 예외 → 04B-B0 → 실패 시 계산 실패 결과.
"""
from __future__ import annotations

import bisect
import time
from collections import OrderedDict

from md04.activation import classify, run_simple
from md04.argumentation import build_af, claim_status, rkey, rule_outcomes
from md04.constraints import solve
from md04.decide import disposition
from md04.model import atom, is_neg
from md04.tms import _uf_components
from md04b import engine as EN
from md04bfix import engine_fix as EF
from md04bfix.kb_fix import ensure_current

from . import record_t as RT

POLICY = "temporal_inc_v1@2026-11-26|" + RT.TIME_POLICY_VERSION
MODES = ("TEMP-B2", "TEMP-B3", "TEMP-B4", "TEMP-B5")


class TempState:
    def __init__(self, max_entries: int = 4096):
        self.cache = OrderedDict()
        self.max_entries = max_entries
        self.prev = None          # dict(scope, as_of, khash, comps{rulekeys: atoms}, results{rulekeys: hit}, contents{eid: hash}, points)
        self.log = {}
        self.resets = 0
        self.evictions = 0

    def reset(self):
        self.cache.clear()
        self.prev = None
        self.resets += 1


def _comp_result(rs, rec, atoms):
    """md04b incremental.evaluate_inc 의 성분 계산과 같은 본문(선택적 논증)."""
    simple = run_simple(rs, rec)
    sig = EN._conflict_signals(rs, simple, rec)
    if atoms & sig or any(f"applicable:{rkey(r)}" in sig for r in rs):
        af = build_af(rs, rec)
        cs = claim_status(af, rs, simple)
        e2, h2, _ = rule_outcomes(af)
        ce = {f"{r.module_id}/{r.rule_id}": bool(e2.get(rkey(r))) for r in rs}
        ch = set(h2)
    else:
        cs, ce, ch = EN._claims_from_simple(rs, simple)
    return (cs, ce, ch, dict(simple.rules), dict(simple.values))


def changed_concepts(prev, rec, contents):
    """시간 작업 목록: (T_prev, T] 에 든 시점 + 내용이 바뀐·추가·삭제된 사건(정정 대상 포함)의 개념."""
    ch = set()
    old = prev["contents"]
    by = {e.event_id: e for e in rec.events}
    for eid in set(old) | set(contents):
        if old.get(eid) != contents.get(eid):
            e = by.get(eid) or prev["events"].get(eid)
            ch.add(e.concept)
            tgt = RT._prov(e).get("supersedes")
            for src in (by, prev["events"]):
                if tgt in src:
                    ch.add(src[tgt].concept)
    pts = prev["points"]
    lo = bisect.bisect_right(pts, (prev["as_of"], "￿"))
    hi = bisect.bisect_right(pts, (rec.as_of, "￿"))
    ch |= {c for _t, c in pts[lo:hi]}
    return ch


def points_of(rec):
    pts = list(rec.time_points())
    for lit, st in getattr(rec, "time_states", {}).items():
        if st.next_boundary is not None:
            pts.append((st.next_boundary, lit))
    return sorted((t.astimezone(RT.timezone.utc), c) for t, c in pts)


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
    return EN.select_closure(kb, crec)


def evaluate(kb, store, record, state: TempState, mode: str = "TEMP-B2", scope: tuple = ()):
    t0 = time.perf_counter()
    kb, note = ensure_current(kb, store)
    rec = RT.as_temporal(record)
    if hasattr(record, "time_states"):
        rec.time_states, rec.lab_registry = record.time_states, getattr(record, "lab_registry", {})
    sc = scope_of(rec, scope)
    p = state.prev
    reason = reset_reason(p, sc, kb, rec)
    if reason:
        state.reset()
        p = None
    try:
        r = _evaluate(kb, rec, state, mode, sc, p)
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


def _evaluate(kb, rec, state, mode, sc, p):
    logic = mode == "TEMP-B5"
    plain = EF.usable_record(rec)
    crec = EN.CountingRecord(plain)
    t = time.perf_counter()
    idx = select(kb, crec)
    rules = [kb.rules[i] for i in sorted(idx)]
    comps, atoms_of = _uf_components(rules)
    t_sel = time.perf_counter() - t
    t = time.perf_counter()
    contents = {e.event_id: RT._h(RT.full_content(e)) for e in rec.events}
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
            fp = tuple((a, rec.effective_signature(a, logic)) for a in sorted(atoms))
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
                 "changed_concepts": None if changed is None else len(changed), "time_points": len(pts), "volatile_time_literals": len(volatile),
                 "cache_entries": len(state.cache), "cache_evictions": state.evictions, "fact_calls": crec.calls,
                 "t_select": t_sel, "t_worklist": t_work, "t_signature": t_sig, "t_merge_output": t_out}
    return res

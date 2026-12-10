"""04B-FIX 엔진 진입점(호환 확장 — md04b engine·incremental 무수정 호출).

모든 경로(04B-B0 전체 그래프, 04B-B6s, 04B-INC)가 같은 순서를 거친다:
  1 지식 인덱스 최신 확인(내용 해시 O(1) 비교, 다르면 재구축)  2 FixRecord 의미(가용 시점·철회·정정)로 사용 가능 사건만 남긴 기록
  3 사실 캐시 = 내용 해시 키 어댑터(04B CountingRecord 의 약한 키를 대체)  4 md04b 평가  5 행동 안전 정책(최종 출력)
  6 설명 정보(근거 사건의 시점·출처)는 매번 새로 생성.
안전 복귀: 선택 경로 Fallback·예외 → 같은 지식의 전체 B0. B0 자체가 실패하면 판단을 확정하지 않고 COMPUTATION_FAILED 결과(행동 전부 REVIEW 없음, 판단 UNKNOWN).
증분: 원 기록 변경 확인(개념 내용 해시) → 의미 변경 판정(사실 값) → 파생 근거 의존(labs reg) → 관련 성분 캐시 무효화 → 재계산(md04b 증분) → 판단·설명 갱신.
"""
from __future__ import annotations

import time

from md04.model import atom
from md04.patient import PatientRecord
from md04.activation import run_simple
from md04b import engine as EN, incremental as INC

from . import action_safety as AS
from .kb_fix import ensure_current
from .record_fix import as_fix


class FactCacheAdapter:
    """04B CountingRecord 가 쓰는 키 (환자, 시점, 약한 지문, 개념) 를 (환자, 시점, 개념, 개념 내용 해시) 로 바꿔 공유 저장소에 접근."""

    def __init__(self, store: dict, fix):
        self.store, self.fix = store, fix

    def _k(self, k):
        pid, as_of, _weak_fp, concept = k
        return (pid, as_of, concept, self.fix.concept_hash(concept))

    def get(self, k, default=None):
        return self.store.get(self._k(k), default)

    def __setitem__(self, k, v):
        self.store[self._k(k)] = v


def usable_record(fix) -> PatientRecord:
    return PatientRecord(fix.patient_id, fix.as_of, tuple(fix.usable()))


def condition_val(kb, rec):
    """행동 제약 조건 literal 값: 조건 원자의 생산자 역방향 폐쇄만 단순 평가(모든 방법에서 같은 값 — B0 의 전체 단순 평가와 같은 결과)."""
    conds = {atom(x) for c in kb.constraints for x in c.condition}
    rules = [kb.rules[i] for i in sorted(EN._backward_producers(kb, conds & set(kb.producers)))]
    return run_simple(rules, rec)._val


def _attach(res, kb, fix, plain, solver=None):
    AS.finalize(res, kb, condition_val(kb, plain), **({"solver": solver} if solver else {}))
    res.evidence = {a[0]: fix.evidence_view(a[2]) for a in res.alerts}
    res.content_hash = getattr(kb, "content_hash", "")
    res.excluded_reasons = dict(getattr(fix, "excluded_reasons", {}))
    return res


def failed_result(kb, method, why):
    r = EN.Result(method, total=len(kb.rules))
    r.fallback = f"COMPUTATION_FAILED:{why}"
    r.decisions, r.dispositions, r.final_actions, r.action_safety, r.evidence = {}, {}, {}, {}, {}
    r.computation_failed = True
    return r


def evaluate(kb, store, record, method="04B-B6s", cache: dict | None = None, solver=None):
    """반환 (결과, kb). record = labs_v3 해석 후 기록(FixRecord 권장)."""
    t0 = time.perf_counter()
    kb, note = ensure_current(kb, store)
    fix = as_fix(record)
    plain = usable_record(fix)
    adapter = FactCacheAdapter(cache, fix) if cache is not None else None
    try:
        r = EN.evaluate(kb, plain, method, cache=adapter)
        r.fallback = note
    except Exception as e:  # noqa: BLE001  (Fallback 포함 — 중간 결과를 확정하지 않고 전체 기준선으로)
        try:
            r = EN.evaluate(kb, plain, "04B-B0")
            r.method, r.fallback = method, ";".join(x for x in (note, f"FALLBACK_B0:{type(e).__name__}:{e}") if x)
        except Exception as e2:  # noqa: BLE001
            return failed_result(kb, method, f"{type(e).__name__}/{type(e2).__name__}"), kb
    try:
        _attach(r, kb, fix, plain, solver)
    except Exception as e:  # noqa: BLE001  (안전 정책을 적용하지 못한 결과는 내보내지 않는다)
        return failed_result(kb, method, f"SAFETY_LAYER:{type(e).__name__}"), kb
    r.computation_failed = False
    r.timings["total_fix"] = time.perf_counter() - t0
    return r, kb


class IncFixState:
    def __init__(self):
        self.inc = INC.IncState()
        self.prev = None                 # (환자, 판단 시점, {개념: 내용 해시}, {개념: 사실 값})
        self.log = {}


def evaluate_inc(kb, store, record, state: IncFixState, reg: dict | None = None):
    t0 = time.perf_counter()
    kb, note = ensure_current(kb, store)
    fix = as_fix(record)
    plain = usable_record(fix)
    concepts = {e.concept for e in fix.events}
    hashes = {c: fix.concept_hash(c) for c in concepts}
    facts = {c: plain.fact(c) for c in concepts}
    if state.prev is None or state.prev[0] != fix.patient_id or state.prev[1] != fix.as_of:
        changed = set(concepts)
        sem = set(concepts)
        if state.prev is not None and state.prev[0] != fix.patient_id:
            state.inc = INC.IncState()                    # 다른 환자 — 성분 캐시 전체 폐기(키에도 환자가 있지만 이중 안전)
    else:
        ph, pf = state.prev[2], state.prev[3]
        changed = {c for c in concepts | set(ph) if hashes.get(c) != ph.get(c)}
        sem = {c for c in changed if facts.get(c) != pf.get(c)}
    deriv = set()
    if reg:
        changed_raw = {e.event_id for e in fix.events if e.concept in changed}
        for d in reg.values():
            if set(d.source_event_ids) & changed_raw:
                deriv.add(d.literal)
    inval = 0
    for k in list(state.inc.cache):
        if k[3] == fix.patient_id and {x[0] for x in k[2]} & (changed | deriv):
            del state.inc.cache[k]
            inval += 1
    try:
        r = INC.evaluate_inc_safe(kb, plain, state.inc)
        fb = r.fallback
    except Exception as e:  # noqa: BLE001
        state.inc, state.prev = INC.IncState(), None        # 중간 캐시 폐기
        try:
            r = EN.evaluate(kb, plain, "04B-B0")
        except Exception as e2:  # noqa: BLE001
            return failed_result(kb, "04B-INC", f"{type(e).__name__}/{type(e2).__name__}"), kb
        r.method, fb = "04B-INC", f"FALLBACK_B0:{type(e).__name__}"
        state.inc.last_log = {"recomputed_rules": len(kb.rules), "reused_rules": 0, "selected": len(kb.rules), "total": len(kb.rules)}
    r.fallback = ";".join(x for x in (note, fb) if x)
    try:
        _attach(r, kb, fix, plain)
    except Exception as e:  # noqa: BLE001
        state.inc, state.prev = INC.IncState(), None
        return failed_result(kb, "04B-INC", f"SAFETY_LAYER:{type(e).__name__}"), kb
    r.computation_failed = False
    state.prev = (fix.patient_id, fix.as_of, hashes, facts)
    state.log = {**state.inc.last_log, "changed_concepts": len(changed), "semantic_changed_concepts": len(sem),
                 "derived_literals_affected": len(deriv), "cache_invalidations": inval, "index_note": note}
    r.timings["total_fix"] = time.perf_counter() - t0
    return r, kb

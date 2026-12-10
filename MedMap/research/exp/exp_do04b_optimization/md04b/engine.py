"""EXP-DO-04B 엔진: 규칙 역색인 + 평가 이전 규칙 선택 + 선택된 부분에서만 추론. md04 평가 함수(run_simple·build_af·decide 등)는 그대로 재사용.

비교군(04B 접두사)
  04B-B0  수정된 전체 그래프: 통합 전체 규칙(+제약 규칙)에 단순 3값 추론 + 전체 논증·제약(04 B6 의미) — 의미 기준선
  04B-B1  기존 04 E 전략(md04 pipeline B6: 전체 평가 후 추출) — 비교군
  04B-B2  역색인 사전 선택(씨앗만): 필요한 원자가 모두 기록에 있는 규칙 + 요구 원자 없는 규칙. 연쇄 없음 — 누락 위험 확인용
  04B-B3  역색인 + 의존성 폐쇄(정적 도달 가능성, Dowling–Gallier 식 카운터 전방 도달 + 부정 원자 역방향 생산자 폐쇄)
  04B-B4  B3 와 같은 선택을 평가 결과로 동적 확장(결론이 T/C/F 로 정해질 때만 사용자 규칙 추가)
  04B-B5  B4 + 조건(사실 조회) 캐시
  04B-B6  B5 + 선택적 논증(충돌 신호가 있는 연결 성분만 논증, 나머지는 단순 결과를 논증 상태로 대응)
  04B-B6s B3 정적 폐쇄 + 캐시 + 선택적 논증(B4 값 기준 동적 확장이 무작위 그래프 1건에서 반박 결론을 놓친 뒤 추가한 변형)
선택되지 않은 규칙의 결론: NOT_EVALUATED(구조 증명: 필요한 원자가 기록에 없고 도달 가능한 생산자도 없음) — 적용 불가라고 쓰지 않는다.
안전 복귀(전체 B0): 인덱스·지식 버전 불일치, 지원하지 않는 규칙 형식, 지연 판정 중 부정 원자(실패-부정) 의존, 반복 상한.
신규성: 역색인·전방 도달(카운터)·역방향 슬라이싱·작업 목록 고정점은 기존 알고리즘(공학적 조합).
"""
from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

from md04.activation import classify, run_simple
from md04.argumentation import build_af, claim_status, rkey, rule_outcomes
from md04.constraints import constraint_rules, solve
from md04.decide import decide, disposition
from md04.merge import integrate
from md04.model import atom, is_neg
from md04.patient import PatientRecord
from md04.tms import _uf_components

SUPPORTED_KINDS = ("STRICT", "DEFEASIBLE", "CONTEXT")


class Fallback(Exception):
    pass


class CountingRecord(PatientRecord):
    """사실 조회 횟수 계측(+선택 캐시). 캐시 키 = (환자, 판단 시점, 기록 지문, 원자) — 다른 환자·다른 시점·다른 근거 재사용 불가."""

    def __init__(self, rec: PatientRecord, cache: dict | None = None):
        super().__init__(rec.patient_id, rec.as_of, rec.events)
        self.calls = 0
        self.hits = 0
        self._cache = cache
        self._fp = hashlib.sha1(repr(sorted((e.event_id, e.concept, e.status) for e in rec.events)).encode()).hexdigest()

    def fact(self, concept):
        self.calls += 1
        if self._cache is not None:
            k = (self.patient_id, self.as_of, self._fp, concept)
            v = self._cache.get(k)
            if v is not None:
                self.hits += 1
                return v
            v = super().fact(concept)
            self._cache[k] = v
            return v
        return super().fact(concept)


@dataclass
class KB:
    modules: list
    rules: list                      # 통합 규칙 + 제약 규칙(B6 의미)
    constraints: list
    version_token: tuple
    users: dict = field(default_factory=dict)        # 원자 → 그 원자를 전제·조건·예외로 쓰는 규칙 idx
    req: dict = field(default_factory=dict)          # 규칙 idx → 필요한 원자(전제+조건) 집합
    producers: dict = field(default_factory=dict)    # 원자 → 그 원자(어느 극성이든)를 결론으로 내는 규칙 idx
    by_module: dict = field(default_factory=dict)
    no_req: list = field(default_factory=list)
    neg_derivable_users: dict = field(default_factory=dict)  # 규칙 idx → 부정으로 쓰는 파생 가능 원자
    build_seconds: float = 0.0
    module_has_k: dict = field(default_factory=dict)

    @staticmethod
    def token(modules) -> tuple:
        return tuple((m.module_id, m.version, len(m.rules), len(m.constraints)) for m in modules)


def build_kb(modules) -> KB:
    t0 = time.perf_counter()
    integ = integrate(modules)
    cons = integ.constraints
    rules = [r for r in integ.rules if r.kind != "CONTEXT"] + constraint_rules(cons)
    for r in rules:
        if r.kind not in SUPPORTED_KINDS:
            raise Fallback(f"UNSUPPORTED_KIND:{r.kind}")
    kb = KB(integ.modules, rules, cons, KB.token(modules))
    users, producers, req = defaultdict(set), defaultdict(set), {}
    for i, r in enumerate(rules):
        need = {atom(x) for x in r.premises + r.conditions}
        req[i] = need
        for x in r.premises + r.conditions + r.exceptions:
            users[atom(x)].add(i)
        producers[atom(r.conclusion)].add(i)
        if not need:
            kb.no_req.append(i)
        kb.by_module.setdefault(r.module_id, []).append(i)
    kb.users, kb.producers, kb.req = dict(users), dict(producers), req
    for i, r in enumerate(rules):
        negs = {atom(x) for x in r.premises + r.conditions if is_neg(x) and atom(x) in producers}
        if negs:
            kb.neg_derivable_users[i] = negs
    from md04.decide import DECISION_KNOWLEDGE, _target
    for m in kb.modules:
        kb.module_has_k[m.module_id] = any(r.status == "ACTIVE" and r.kind != "CONTEXT" and r.conclusion.startswith(DECISION_KNOWLEDGE)
                                          and _target(r.conclusion, m.disease_concept) for r in m.rules)
    kb.build_seconds = time.perf_counter() - t0
    return kb


# ── 선택 ────────────────────────────────────────────────────────────────────────────────
def _record_atoms(record) -> set:
    return set(record.concepts())


def _backward_producers(kb, atoms: set) -> set:
    """부정으로 쓰이는 파생 원자의 생산자와, 그 생산자들의 전제·조건·예외 원자의 생산자를 거꾸로 폐쇄(실패-부정 판정 정확성)."""
    out, q = set(), deque(atoms)
    seen = set(atoms)
    while q:
        a = q.popleft()
        for i in kb.producers.get(a, ()):
            if i in out:
                continue
            out.add(i)
            r = kb.rules[i]
            for x in r.premises + r.conditions + r.exceptions:
                b = atom(x)
                if b not in seen and b in kb.producers:
                    seen.add(b)
                    q.append(b)
    return out


def select_seeds(kb, record) -> set:
    known = _record_atoms(record)
    sel = set(kb.no_req)
    for a in known:
        for i in kb.users.get(a, ()):
            if kb.req[i] <= known:
                sel.add(i)
    return sel


def select_closure(kb, record) -> set:
    """정적 도달: 필요한 원자가 모두 '알려짐'(기록에 있음 또는 선택된 규칙의 결론)이면 선택(카운터 방식, O(도달 부분 크기))."""
    known = set(_record_atoms(record))
    missing = {i: len(kb.req[i] - known) for i in kb.req}
    sel, q = set(), deque(i for i, n in missing.items() if n == 0)
    newly = defaultdict(set)
    while q:
        i = q.popleft()
        if i in sel:
            continue
        sel.add(i)
        c = atom(kb.rules[i].conclusion)
        if c not in known:
            known.add(c)
            for j in kb.users.get(c, ()):
                if j not in sel and c in kb.req[j] and c not in newly[j]:
                    newly[j].add(c)
                    missing[j] -= 1
                    if missing[j] == 0:
                        q.append(j)
    return sel | _backward_producers(kb, _required_derivable(kb, sel))


def _required_derivable(kb, sel) -> set:
    """선택된 규칙이 쓰는(전제·조건·예외) 파생 가능 원자 — 그 생산자 전부가 있어야 실패-부정(F) 판정이 전체와 같다."""
    return {atom(x) for i in sel for x in kb.rules[i].premises + kb.rules[i].conditions + kb.rules[i].exceptions if atom(x) in kb.producers}


def select_dynamic(kb, record, rec_eval, max_rounds: int = 200):
    """씨앗에서 시작해 평가 → 값이 T/C/F 로 정해진 원자의 사용자 규칙 중 필요한 원자가 모두 알려진 규칙만 추가 → 고정점."""
    known_rec = _record_atoms(record)
    sel = select_seeds(kb, record)
    sel |= _backward_producers(kb, _required_derivable(kb, sel))
    rounds = 0
    while True:
        rounds += 1
        if rounds > max_rounds:
            raise Fallback("DYNAMIC_EXPANSION_LIMIT")
        res = run_simple([kb.rules[i] for i in sorted(sel)], rec_eval)
        decided = {a for a, v in res.values.items() if v in ("T", "C", "F")}
        known = known_rec | decided | {atom(kb.rules[i].conclusion) for i in sel if res.values.get(atom(kb.rules[i].conclusion)) in ("T", "C", "F")}
        add = set()
        for a in decided:
            for j in kb.users.get(a, ()):
                if j not in sel and kb.req[j] <= known:
                    add.add(j)
        if add:
            add |= _backward_producers(kb, _required_derivable(kb, add))
        add -= sel
        if not add:
            return sel, res, rounds
        sel |= add


# ── 평가 ────────────────────────────────────────────────────────────────────────────────
@dataclass
class Result:
    method: str
    decisions: dict = field(default_factory=dict)
    dispositions: dict = field(default_factory=dict)
    claims: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)
    held: set = field(default_factory=set)
    established: dict = field(default_factory=dict)
    rule_evals: dict = field(default_factory=dict)
    alerts: list = field(default_factory=list)
    csp: object = None
    selected: int = 0
    total: int = 0
    rules_classified: int = 0
    fired: int = 0
    fact_calls: int = 0
    cache_hits: int = 0
    arg_rules: int = 0
    lazy_classified: int = 0
    fallback: str = ""
    timings: dict = field(default_factory=dict)
    not_evaluated: set = field(default_factory=set)


def _conflict_signals(rules, simple, record) -> set:
    """논증이 필요한 원자(충돌 신호): 값 C, 성립한 반대 결론 쌍·관측과 반대 결론, 예외 T, 실패-부정 의존, 출처 있는 우선순위."""
    sig = set()
    concl = defaultdict(set)
    for r in rules:
        concl[atom(r.conclusion)].add(is_neg(r.conclusion))
    for a, v in simple.values.items():
        if v == "C":
            sig.add(a)
    for a, pols in concl.items():
        if len(pols) == 2:
            sig.add(a)
        fs = record.fact(a)
        if fs.value in ("TRUE", "FALSE", "CONFLICT"):
            sig.add(a) if (True in pols and fs.value in ("TRUE", "CONFLICT")) or (False in pols and fs.value in ("FALSE", "CONFLICT")) else None
    sig |= _cyclic_atoms(rules)                     # 순환 도출: 단순 엔진은 순환 규칙도 발화로 보지만 논증은 순환 논증을 만들지 않음(v2 추가)
    for r in rules:
        if r.exceptions:
            sig.add(f"applicable:{rkey(r)}")
            sig |= {atom(x) for x in r.exceptions}
        if r.priority_over:
            sig.add(atom(r.conclusion))
        for x in r.premises + r.conditions:
            a = atom(x)
            if record.fact(a).value == "CONFLICT":
                sig.add(a)
            if is_neg(x) and a in concl and record.fact(a).value == "UNKNOWN":
                sig.add(a)
    return sig


def _cyclic_atoms(rules) -> set:
    """원자 의존 그래프(전제·조건 원자 → 결론 원자)의 강한 연결 요소(크기>1 또는 자기 고리)에 속한 원자 — 반복형 Tarjan."""
    g = defaultdict(set)
    for r in rules:
        c = atom(r.conclusion)
        for x in r.premises + r.conditions:
            g[atom(x)].add(c)
    index, low, on, st, out, n = {}, {}, set(), [], set(), [0]
    for v0 in list(g):
        if v0 in index:
            continue
        stack = [(v0, iter(g[v0]))]
        index[v0] = low[v0] = n[0]
        n[0] += 1
        st.append(v0)
        on.add(v0)
        while stack:
            v, it = stack[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = n[0]
                    n[0] += 1
                    st.append(nxt)
                    on.add(nxt)
                    stack.append((nxt, iter(g.get(nxt, ()))))
                elif nxt in on:
                    low[v] = min(low[v], index[nxt])
            else:
                stack.pop()
                if stack:
                    low[stack[-1][0]] = min(low[stack[-1][0]], low[v])
                if low[v] == index[v]:
                    comp = []
                    while True:
                        w = st.pop()
                        on.discard(w)
                        comp.append(w)
                        if w == v:
                            break
                    if len(comp) > 1 or v in g.get(v, ()):
                        out |= set(comp)
    return out


def _claims_from_simple(rules, simple) -> tuple[dict, dict, set]:
    out, est, held = {}, {}, set()
    for r in rules:
        k = f"{r.module_id}/{r.rule_id}"
        e = simple.rules[(r.module_id, r.rule_id)]
        est[k] = e.firing == "FIRED"
    by = defaultdict(list)
    for r in rules:
        by[r.conclusion].append(r)
    for c, rs in by.items():
        if any(est[f"{r.module_id}/{r.rule_id}"] for r in rs):
            out[c] = "ACCEPTED"
        else:
            evs = [simple.rules[(r.module_id, r.rule_id)] for r in rs if r.status == "ACTIVE"]
            out[c] = "INSUFFICIENT_INFORMATION" if any(e.activation in ("PENDING", "CONFLICT") or e.firing in ("NOT_FIRED_UNKNOWN", "NOT_FIRED_PENDING")
                                                       for e in evs) else "NOT_APPLICABLE"
    return out, est, held


class LazyVal:
    """지연 판정용 값: 선택된 부분이 계산하지 않은 파생 원자를 만나면 그 원자의 생산자 역방향 폐쇄만 추가해 다시 계산(전체 평가 아님).
    (v2 — v1 은 이런 경우 LAZY_NAF_DEPENDENCY 로 전체 복귀했거나, 부분 값(U)을 그대로 써서 무작위 그래프 2건에서 NA/미확인이 달랐다)"""

    def __init__(self, kb, rules, rec, simple, counters):
        self.kb, self.rules, self.rec, self.res, self.counters = kb, rules, rec, simple, counters
        self.covered = {atom(r.conclusion) for r in rules}
        self.extra = set()

    def __call__(self, lit):
        a = atom(lit)
        if a in self.kb.producers and a not in self.covered:
            add = _backward_producers(self.kb, {a}) - self.extra
            self.extra |= add
            self.covered |= {atom(self.kb.rules[i].conclusion) for i in self.extra} | {a}
            self.res = run_simple(list(self.rules) + [self.kb.rules[i] for i in sorted(self.extra)], self.rec)
            self.counters["lazy_extra_rules"] = len(self.extra)
        return self.res._val(lit)


def _decisions(kb, evals, est, held, simple_val, counters, rules_used):
    from md04.decide import DECISION_KNOWLEDGE, SUPPORT_PREFIX, _target
    out = {}
    for m in kb.modules:
        e_local = {k: v for k, v in evals.items() if k[0] == m.module_id}
        est_l = {k.split("/", 1)[1]: v for k, v in est.items() if k.split("/", 1)[0] == m.module_id}
        held_l = {k.split("/", 1)[1] for k in held if k.split("/", 1)[0] == m.module_id}
        dec_rules = {r.rule_id for r in m.rules if r.conclusion.startswith(("cue:", "sup:", "weak:", "rec:"))}
        held_dec = held_l & dec_rules
        decided = any((est_l.get(r.rule_id) or r.rule_id in held_dec) and r.conclusion.startswith(SUPPORT_PREFIX + ("weak:",)) and
                      _target(r.conclusion, m.disease_concept) for r in m.rules)
        if not decided and kb.module_has_k.get(m.module_id):
            # 지연 판정: 선택 안 된 판정 규칙의 적용 조건만(전제 무관) 확인 — any_active 계산용
            if not any(e_local.get((m.module_id, r.rule_id)) and e_local[(m.module_id, r.rule_id)].activation == "ACTIVE"
                       for r in m.rules if r.conclusion.startswith(DECISION_KNOWLEDGE)):
                for r in m.rules:
                    if (m.module_id, r.rule_id) in e_local or not (r.status == "ACTIVE" and r.conclusion.startswith(DECISION_KNOWLEDGE)
                                                                  and _target(r.conclusion, m.disease_concept)):
                        continue
                    e_local[(m.module_id, r.rule_id)] = classify(r, simple_val)
                    counters["lazy"] += 1
                    if e_local[(m.module_id, r.rule_id)].activation == "ACTIVE":
                        break
        out[m.module_id] = decide(m, e_local, {**est_l, **{h: True for h in held_dec}}, held_dec, held_dec, ())
    return out


def evaluate(kb: KB, record, method: str = "04B-B6", modules_token: tuple | None = None, cache: dict | None = None) -> Result:
    from phase_a.fix_eval import fixed_action_categories  # noqa: F401  (행동 범주 보정은 비교 단계에서)
    t_all = time.perf_counter()
    res = Result(method, total=len(kb.rules))
    if modules_token is not None and modules_token != kb.version_token:
        raise Fallback("INDEX_VERSION_MISMATCH")
    rec = CountingRecord(record, cache if method in ("04B-B5", "04B-B6", "04B-B6s") else None)
    t = time.perf_counter()
    if method == "04B-B0":
        idx = set(range(len(kb.rules)))
        simple = None
    elif method == "04B-B2":
        idx, simple = select_seeds(kb, rec), None
    elif method in ("04B-B3", "04B-B6s"):
        idx, simple = select_closure(kb, rec), None
    elif method in ("04B-B4", "04B-B5", "04B-B6"):
        idx, simple, rounds = select_dynamic(kb, rec, rec)
        res.timings["dynamic_rounds"] = rounds
    else:
        raise ValueError(method)
    res.timings["select"] = time.perf_counter() - t
    rules = [kb.rules[i] for i in sorted(idx)]
    res.selected = len(rules)
    t = time.perf_counter()
    if simple is None:
        simple = run_simple(rules, rec)
    res.timings["simple"] = time.perf_counter() - t
    res.rules_classified = len(rules)
    res.rule_evals = simple.rules
    res.fired = sum(1 for e in simple.rules.values() if e.firing.startswith("FIRED"))
    t = time.perf_counter()
    if method in ("04B-B6", "04B-B6s"):
        sig = _conflict_signals(rules, simple, rec)
        comps, atoms_of = _uf_components(rules)
        claims, est, held = _claims_from_simple(rules, simple)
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
    else:
        af = build_af(rules, rec)
        claims = claim_status(af, rules, simple)
        e2, held, _ = rule_outcomes(af)
        est = {f"{r.module_id}/{r.rule_id}": bool(e2.get(rkey(r))) for r in rules}
        res.arg_rules = len(rules)
    res.timings["argument"] = time.perf_counter() - t
    t = time.perf_counter()
    counters = {"lazy": 0, "lazy_extra_rules": 0}
    used_atoms = {atom(r.conclusion) for r in rules}
    lazy_val = LazyVal(kb, rules, rec, simple, counters)
    # 지연 상세: 선택된 규칙만으로 '논증 없음'인 결론은 같은 결론을 내는 선택 밖 규칙의 적용 조건까지 봐야 미확인/적용 불가가 정해진다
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
    res.decisions = _decisions(kb, simple.rules, est, held, lazy_val, counters, used_atoms)
    res.lazy_classified = counters["lazy"]
    res.timings["lazy_extra_rules"] = counters["lazy_extra_rules"]
    res.dispositions = {m: disposition(d) for m, d in res.decisions.items()}
    res.actions = {c: {"ACCEPTED": "RECOMMENDED", "UNDECIDED": "UNDECIDED_REVIEW", "REJECTED": "REJECTED_BY_ARGUMENT"}.get(s, s)
                   for c, s in claims.items() if c.startswith("do:")}
    acts = sorted({r.conclusion for r in rules if r.conclusion.startswith("do:") and (est.get(f"{r.module_id}/{r.rule_id}") or
                                                                                         f"{r.module_id}/{r.rule_id}" in held)})
    res.csp = solve(acts, [c for c in kb.constraints if set(c.actions) & set(acts)], simple._val)
    sel_keys = {f"{r.module_id}/{r.rule_id}" for r in rules}
    for m in kb.modules:
        for r in m.rules:
            k = f"{m.module_id}/{r.rule_id}"
            if r.alert and (est.get(k) or k in held):
                evs = set()
                for x in r.premises:
                    evs |= set(rec.fact(x.lstrip("-")).events)
                res.alerts.append((k, r.conclusion, tuple(sorted(evs)), "HELD" if k in held and not est.get(k) else "SHOWN"))
    res.not_evaluated = {r.conclusion for r in kb.rules if f"{r.module_id}/{r.rule_id}" not in sel_keys} - set(claims)
    res.timings["output"] = time.perf_counter() - t
    res.fact_calls, res.cache_hits = rec.calls, rec.hits
    res.timings["total"] = time.perf_counter() - t_all
    return res


def evaluate_safe(kb, record, method, modules=None, **kw):
    """최적화 경로 + 안전 처리. 반환 (결과, kb) — kb 가 다시 만들어졌을 수 있다.
    - 지식 버전 불일치(오래된 인덱스): 주어진 modules 로 인덱스를 다시 만든 뒤 진행(오래된 인덱스로 계산하지 않음), 사유 기록
    - 인덱스를 만들 수 없음(지원하지 않는 규칙 형식): md04 전체 그래프 경로(04 B6, 추출 A)로 복귀
    - 선택 경로 실패(Fallback): 같은 kb 의 전체 B0 로 복귀. 복귀 비용 포함 시간."""
    t0 = time.perf_counter()
    note = ""
    if modules is not None and KB.token(modules) != kb.version_token:
        try:
            kb = build_kb(modules)
            note = "INDEX_REBUILT_STALE_VERSION"
        except Fallback as e:
            from md04.pipeline import run_method
            r = run_method("B6", modules, record, extraction="A")
            r.fallback, r.not_evaluated = f"MD04_FULL_PATH:{e}", set()
            return r, kb
    try:
        r = evaluate(kb, record, method, **kw)
        r.fallback = note
        return r, kb
    except Fallback as e:
        r = evaluate(kb, record, "04B-B0")
        r.method, r.fallback = method, (note + ";" if note else "") + str(e)
        r.timings["total"] = time.perf_counter() - t0
        return r, kb

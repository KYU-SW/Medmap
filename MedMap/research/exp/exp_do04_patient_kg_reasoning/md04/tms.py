"""증분 재추론 + 최소 진실 유지(TMS 일부 기능). 04-B7.

핵심 아이디어: 규칙·literal 의존 그래프를 연결 성분으로 나눈다(규칙은 자기 전제·조건·예외·결론·applicable:<자기> literal 과 같은 성분).
논증 구성(규칙 결합)과 공격(반대 literal·applicable literal)은 같은 literal 을 공유해야만 생기므로 성분 사이에는 논증·공격이 없다
→ 성분별 계산 결과의 합집합 = 전체 계산 결과(정확 분할). 새 정보는 그 사건 개념 literal 을 가진 성분만 다시 계산한다.

구현한 기능
  1 변경 관측 식별(사건 개념의 사실 상태 비교)  2 관련 규칙 탐색(literal → 성분)  3 영향 모듈 식별  4·6 영향 성분만 재계산(논증·제약 포함)
  5 부분 그래프 재구성(성분 단위)  7 새 판단 생성  8 변경 이유 기록(주장별 이력: 버전·시점·이전/이후 상태·원인 사건)
  철회(ACCEPTED→다른 상태) · 재활성화(다시 ACCEPTED) · 무관 모듈 결과 보존 · 이전 시점 결과 보존(이력 append, 삭제 없음)
  지식 버전 변경: 모듈 해시가 바뀐 성분 재계산(캐시 키에 지식 해시 포함 → 오래된 지식 재사용 불가) · 반복 갱신 상한(max_updates)
구현 안 함: JTMS/ATMS 의 가정 환경(label) 관리·nogood 학습·의존 지시 역추적. 정당화는 '논증 트리' 로만 보존.
복잡도: 분할 O(R·k α), 갱신 1회 = 영향 성분 크기에 대한 논증 계산 비용(전체 대비 감소분은 성분 분포에 따라 다름 — 실측 보고).
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from .activation import run_simple
from .argumentation import build_af, claim_status, rule_outcomes
from .constraints import constraint_rules
from .merge import integrate
from .model import atom


def _uf_components(rules):
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for r in rules:
        k = f"R::{r.module_id}/{r.rule_id}"
        find(k)
        for x in r.premises + r.conditions + r.exceptions + (r.conclusion,):
            union(k, "L::" + atom(x))
        union(k, f"L::applicable:{r.module_id}/{r.rule_id}")
    comps = {}
    for r in rules:
        k = f"R::{r.module_id}/{r.rule_id}"
        comps.setdefault(find(k), []).append(r)
    atoms_of = {}
    for root, rs in comps.items():
        atoms_of[root] = {atom(x) for r in rs for x in r.premises + r.conditions + r.exceptions + (r.conclusion,)}
    return comps, atoms_of


def _chash(rules, record, atoms) -> str:
    h = hashlib.sha256()
    for r in sorted(rules, key=lambda x: (x.module_id, x.rule_id)):
        h.update(repr((r.module_id, r.rule_id, r.kind, r.premises, r.conditions, r.conclusion, r.exceptions, r.priority_over,
                       r.status)).encode())
    h.update(repr(record.fingerprint(atoms)).encode())
    return h.hexdigest()


@dataclass
class CompResult:
    claims: dict
    est: dict
    held: set
    evals: dict
    n_args: int


@dataclass
class TMS:
    modules: list
    record: object
    with_constraints: bool = True
    max_updates: int = 1000
    history: dict = field(default_factory=dict)          # claim → [(version, as_of, before, after, cause)]
    log: list = field(default_factory=list)
    version: int = 0
    cache: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)

    def __post_init__(self):
        self._rebuild()
        self.results = {}
        self._compute(set(self.comps), cause="INITIAL")

    def _all_rules(self):
        integ = integrate(self.modules)
        rules = list(integ.rules)
        if self.with_constraints:
            rules += constraint_rules(integ.constraints)
        return rules

    def _rebuild(self):
        self.rules = self._all_rules()
        self.comps, self.atoms_of = _uf_components(self.rules)

    def _eval_comp(self, root):
        rs = self.comps[root]
        key = _chash(rs, self.record, self.atoms_of[root])
        if key in self.cache:
            self.stats["cache_hits"] = self.stats.get("cache_hits", 0) + 1
            return self.cache[key]
        comb = run_simple(rs, self.record)
        af = build_af(rs, self.record)
        claims = claim_status(af, rs, comb)
        est, held, _ = rule_outcomes(af)
        cr = CompResult(claims, est, held, comb.rules, len(af.args))
        self.cache[key] = cr
        return cr

    def _compute(self, roots, cause, before=None):
        t0 = time.perf_counter()
        before = self.claims() if before is None else before
        for root in roots:
            self.results[root] = self._eval_comp(root)
        for gone in set(self.results) - set(self.comps):
            del self.results[gone]
        after = self.claims()
        self.version += 1
        for c in sorted(set(before) | set(after)):
            if before.get(c) != after.get(c):
                self.history.setdefault(c, []).append((self.version, self.record.as_of.isoformat(), before.get(c), after.get(c), cause))
        self.log.append({"version": self.version, "cause": cause, "recomputed_components": len(roots), "total_components": len(self.comps),
                         "recomputed_rules": sum(len(self.comps[r]) for r in roots), "seconds": time.perf_counter() - t0})

    # ── 조회 ──
    def claims(self) -> dict:
        out = {}
        for r in self.results.values():
            out.update(r.claims)
        return out

    def established(self) -> tuple[dict, set]:
        est, held = {}, set()
        for r in self.results.values():
            est.update(r.est)
            held |= r.held
        return est, held

    def evals(self) -> dict:
        out = {}
        for r in self.results.values():
            out.update(r.evals)
        return out

    # ── 갱신 ──
    def add_events(self, events, cause="NEW_EVENTS"):
        if self.version > self.max_updates:
            raise RuntimeError("반복 갱신 상한 초과(무한 갱신 방지)")
        old = self.record
        self.record = old.with_events(events)
        changed = {atom(e.concept) for e in events}
        changed = {a for a in changed if old.fact(a) != self.record.fact(a)}
        roots = {root for root, ats in self.atoms_of.items() if ats & changed}
        self._compute(roots, cause=f"{cause}:{','.join(sorted(changed))}")
        return roots

    def set_as_of(self, as_of, cause="AS_OF_CHANGE"):
        old = self.record
        self.record = old.at(as_of)
        changed = {a for ats in self.atoms_of.values() for a in ats if old.fact(a) != self.record.fact(a)}
        roots = {root for root, ats in self.atoms_of.items() if ats & changed}
        self._compute(roots, cause=cause)
        return roots

    def replace_module(self, module, cause="KNOWLEDGE_CHANGE"):
        old_keys = {(r.module_id, r.rule_id, r.kind, r.premises, r.conditions, r.conclusion, r.exceptions, r.status) for r in self.rules}
        self.modules = [module if m.module_id == module.module_id else m for m in self.modules]
        if not any(m.module_id == module.module_id for m in self.modules):
            self.modules.append(module)
        before = self.claims()
        self._rebuild()
        new_keys = {(r.module_id, r.rule_id, r.kind, r.premises, r.conditions, r.conclusion, r.exceptions, r.status) for r in self.rules}
        diff_atoms = {atom(x) for k in (old_keys ^ new_keys) for x in k[3] + k[4] + (k[5],) + k[6]}
        roots = {root for root, ats in self.atoms_of.items() if ats & diff_atoms or any(
            (r.module_id, r.rule_id, r.kind, r.premises, r.conditions, r.conclusion, r.exceptions, r.status) in (old_keys ^ new_keys)
            for r in self.comps[root])}
        # 성분 id 가 바뀌었을 수 있다 → 영향 없는 성분은 캐시(지식+사실 해시)로 재사용
        self.results = {}
        for root in self.comps:
            if root not in roots:
                self.results[root] = self._eval_comp(root)
        self._compute(roots, cause=cause, before=before)
        return roots


def full_recompute(modules, record, with_constraints=True) -> TMS:
    return TMS(list(modules), record, with_constraints)

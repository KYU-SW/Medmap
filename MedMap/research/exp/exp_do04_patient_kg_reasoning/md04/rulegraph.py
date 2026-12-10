"""규칙 그래프(L2 지식 계층의 그래프 표현) + 환자별 활성 부분 그래프 추출 전략 A~E.

노드: lit:<atom>(개념·파생 literal), rule:<module>/<id>, src:<출처 키>, mod:<module>, cons:<id>(제약)
간선: (lit, PREMISE, rule) (lit, CONDITION, rule) (lit, EXCEPTION, rule) (rule, CONCLUDES, lit) (rule, CITES, src)
      (rule, DEPENDS_ON, rule) (rule, PRIORITY_OVER, rule) (mod, CONTAINS, rule) (cons, CONSTRAINS, lit)
부정 literal '-x' 는 같은 노드 lit:x 에 극성(속성)으로 둔다 — 반박 관계(x vs -x) 추적이 노드 하나로 된다.
트리 깊이·노드 위치는 판단에 쓰지 않는다(깊이 제한 B 는 계산량 비교군일 뿐).

추출 전략(입력: 모듈들, 환자 사실, 단순 평가 결과)
  A FULL        전체
  B DEPTH(k)    환자 사실 literal 에서 무방향 k 홉 이내
  C ACTIVE_PATH 발화한 규칙(FIRED*) + 그 전제·조건·결론 literal
  D DEPENDENCY  C 의 결론에서 역방향 폐쇄: 같은·반대 결론 규칙, 예외·undercut 규칙, 조건, depends_on, 출처 + 그 결론을 쓰는 규칙(전방 1단계씩 폐쇄)
  E ACTIVE+CLOSURE  D + PENDING·미확인 경로(질병 후보 보존) + 포함된 결론을 공격할 수 있는 모든 규칙(활성 여부 무관) + 그 규칙들의 의존성 폐쇄
복잡도: 그래프 크기 V+E 에 대해 각 전략 O(V+E)(폐쇄는 BFS).
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from .model import applicable, atom


@dataclass
class RuleGraph:
    nodes: dict = field(default_factory=dict)            # id → attrs
    edges: set = field(default_factory=set)              # (src, pred, dst)
    rules: dict = field(default_factory=dict)            # node id → Rule
    constraints: dict = field(default_factory=dict)

    def add_node(self, nid, **attrs):
        self.nodes.setdefault(nid, {}).update(attrs)

    def add_edge(self, a, p, b):
        self.edges.add((a, p, b))

    def adjacency(self):
        out, inc = defaultdict(set), defaultdict(set)
        for a, p, b in self.edges:
            out[a].add((p, b))
            inc[b].add((p, a))
        return out, inc

    def subgraph(self, keep: set) -> "RuleGraph":
        g = RuleGraph()
        for n in keep:
            if n in self.nodes:
                g.nodes[n] = dict(self.nodes[n])
        g.edges = {(a, p, b) for a, p, b in self.edges if a in keep and b in keep}
        g.rules = {k: v for k, v in self.rules.items() if k in keep}
        g.constraints = {k: v for k, v in self.constraints.items() if k in keep}
        return g

    def rule_list(self) -> list:
        return [self.rules[k] for k in sorted(self.rules)]

    def stats(self) -> dict:
        return {"nodes": len(self.nodes), "edges": len(self.edges), "rules": len(self.rules),
                "executable_rules": sum(1 for r in self.rules.values() if r.status == "ACTIVE" and r.kind != "CONTEXT")}


def rid(r) -> str:
    return f"rule:{r.module_id}/{r.rule_id}"


def lid(lit: str) -> str:
    return f"lit:{atom(lit)}"


def build_graph(modules) -> RuleGraph:
    g = RuleGraph()
    by_id = {}
    for m in modules:
        g.add_node(f"mod:{m.module_id}", type="Module", version=m.version, khash=m.khash()[:12])
        for r in m.rules:
            n = rid(r)
            by_id[(m.module_id, r.rule_id)] = n
            g.add_node(n, type="Rule", kind=r.kind, status=r.status, module=m.module_id, conclusion=r.conclusion)
            g.rules[n] = r
            g.add_edge(f"mod:{m.module_id}", "CONTAINS", n)
            for p in r.premises:
                g.add_node(lid(p), type="Literal")
                g.add_edge(lid(p), "PREMISE", n)
            for c in r.conditions:
                g.add_node(lid(c), type="Literal")
                g.add_edge(lid(c), "CONDITION", n)
            for x in r.exceptions:
                g.add_node(lid(x), type="Literal")
                g.add_edge(lid(x), "EXCEPTION", n)
            if r.conclusion:
                g.add_node(lid(r.conclusion), type="Literal")
                g.add_edge(n, "CONCLUDES", lid(r.conclusion))
            if r.source:
                s = "src:" + str(hash(r.source) & 0xFFFFFFFF)
                g.add_node(s, type="Source", source=dict(r.source))
                g.add_edge(n, "CITES", s)
        for c in m.constraints:
            n = f"cons:{m.module_id}/{c.cid}"
            g.add_node(n, type="Constraint", ctype=c.ctype, module=m.module_id)
            g.constraints[n] = c
            g.add_edge(f"mod:{m.module_id}", "CONTAINS", n)
            for a in c.actions + c.condition:
                g.add_node(lid(a), type="Literal")
                g.add_edge(n, "CONSTRAINS", lid(a))
    for m in modules:
        for r in m.rules:
            for d in r.depends_on:
                if (m.module_id, d) in by_id:
                    g.add_edge(rid(r), "DEPENDS_ON", by_id[(m.module_id, d)])
            for d in r.priority_over:
                if (m.module_id, d) in by_id:
                    g.add_edge(rid(r), "PRIORITY_OVER", by_id[(m.module_id, d)])
            # undercut 규칙(결론이 -applicable:<r>)은 대상 규칙과 연결
    for n, r in list(g.rules.items()):
        c = r.conclusion.lstrip("-")
        if c.startswith("applicable:"):
            target = c.split(":", 1)[1]
            for (mm, rr), tn in by_id.items():
                if rr == target or f"{mm}/{rr}" == target:
                    g.add_edge(n, "UNDERCUTS", tn)
    return g


def _rule_nodes_concluding(g, atoms: set) -> set:
    return {n for n, r in g.rules.items() if atom(r.conclusion) in atoms}


def _attackers(g, lits: set, rule_nodes: set) -> set:
    """lits 의 반대 결론을 내는 규칙 + rule_nodes 를 undercut 하는 규칙 + 예외 literal 을 결론으로 하는 규칙."""
    out = set()
    contra = {("-" + x) if not x.startswith("-") else x[1:] for x in lits}
    for n, r in g.rules.items():
        if r.conclusion in contra:
            out.add(n)
    for a, p, b in g.edges:
        if p == "UNDERCUTS" and b in rule_nodes:
            out.add(a)
    exc_atoms = {atom(x) for n in rule_nodes for x in g.rules[n].exceptions}
    out |= _rule_nodes_concluding(g, exc_atoms)
    return out


def _rule_closure(g, start_rules: set, include_attackers: bool) -> set:
    """규칙 집합의 의존성 폐쇄: 전제·조건·예외 literal 을 결론으로 하는 규칙, depends_on, (선택) 공격자."""
    keep = set(start_rules)
    q = deque(start_rules)
    while q:
        n = q.popleft()
        r = g.rules[n]
        need = {atom(x) for x in r.premises + r.conditions + r.exceptions}
        nxt = _rule_nodes_concluding(g, need)
        nxt |= {b for a, p, b in g.edges if a == n and p in ("DEPENDS_ON",)}
        if include_attackers:
            nxt |= _attackers(g, {r.conclusion}, {n})
        for x in nxt - keep:
            keep.add(x)
            q.append(x)
    return keep


def _materialize(g, rule_nodes: set, extra=()) -> set:
    keep = set(rule_nodes) | set(extra)
    for a, p, b in g.edges:
        if a in rule_nodes and p in ("CONCLUDES", "CITES"):
            keep.add(b)
        if b in rule_nodes and p in ("PREMISE", "CONDITION", "EXCEPTION", "CONTAINS"):
            keep.add(a)
        if a in rule_nodes and p in ("DEPENDS_ON", "PRIORITY_OVER", "UNDERCUTS") and b in rule_nodes:
            pass
    for n, c in g.constraints.items():
        if any(lid(a) in keep for a in c.actions):
            keep.add(n)
            keep |= {lid(a) for a in c.actions + c.condition}
            keep.add(f"mod:{c.module_id}")
    return keep


def extract(g: RuleGraph, strategy: str, record=None, simple=None, depth: int = 2) -> RuleGraph:
    if strategy == "A":
        return g.subgraph(set(g.nodes))
    if strategy == "B":
        facts = {lid(c) for c in record.concepts()} & set(g.nodes)
        out, inc = g.adjacency()
        seen, q = set(facts), deque((f, 0) for f in facts)
        while q:
            n, d = q.popleft()
            if d >= depth:
                continue
            for _p, b in out.get(n, set()) | inc.get(n, set()):
                if b not in seen:
                    seen.add(b)
                    q.append((b, d + 1))
        rules = {n for n in seen if n in g.rules}
        return g.subgraph(_materialize(g, rules, seen))
    fired = {n for n, r in g.rules.items()
             if simple.rules.get((r.module_id, r.rule_id)) and simple.rules[(r.module_id, r.rule_id)].firing.startswith("FIRED")}
    if strategy == "C":
        return g.subgraph(_materialize(g, fired))
    if strategy == "D":
        return g.subgraph(_materialize(g, _rule_closure(g, fired, include_attackers=True)))
    if strategy == "E":
        pend = {n for n, r in g.rules.items() if simple.rules.get((r.module_id, r.rule_id)) and (
            simple.rules[(r.module_id, r.rule_id)].activation in ("PENDING", "CONFLICT")
            or simple.rules[(r.module_id, r.rule_id)].firing in ("NOT_FIRED_UNKNOWN", "NOT_FIRED_PENDING", "FIRED_CONFLICT"))}
        start = fired | pend
        closed = _rule_closure(g, start, include_attackers=True)
        lits = {g.rules[n].conclusion for n in closed}
        closed |= _rule_closure(g, _attackers(g, lits, closed), include_attackers=True)
        return g.subgraph(_materialize(g, closed))
    raise ValueError(strategy)


def relayout_deeper(modules, extra_levels: int = 2):
    """트리 깊이만 바꾸는 변환(사례 22): 전제에서 원 규칙까지 의미 없는 STRICT 중계 literal 을 끼워 경로를 깊게 만든다.
    r: P→c  ⇒  P→relay:r:1 →…→ relay:r:k (STRICT 중계), r': relay:r:k → c (원 규칙 r 의 id·종류·조건·예외·우선순위 유지).
    원 규칙이 마지막 고리라 반박 대상·우선순위가 보존된다. 중계 literal 은 다른 곳에서 쓰지 않는다."""
    from dataclasses import replace
    from .model import Module, Rule
    out = []
    for m in modules:
        rules = []
        for r in m.rules:
            if r.kind == "CONTEXT" or r.status != "ACTIVE" or not r.premises:
                rules.append(r)
                continue
            prev = None
            for i in range(1, extra_levels + 1):
                nxt = f"relay:{r.module_id}/{r.rule_id}:{i}"
                rules.append(Rule(f"{r.rule_id}~relay{i}", r.module_id, "STRICT", premises=r.premises if prev is None else (prev,),
                                  conclusion=nxt, source=r.source, origin="RELAYOUT"))
                prev = nxt
            rules.append(replace(r, premises=(prev,)))
        out.append(Module(m.module_id, m.version + "+relay", m.disease_concept, rules, list(m.constraints), m.sources, m.scope,
                          dict(m.concept_map), list(m.concept_relations), dict(m.meta), m.synthetic))
    return out


__all__ = ["RuleGraph", "build_graph", "extract", "relayout_deeper", "applicable"]

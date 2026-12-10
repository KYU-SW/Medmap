"""질병별 (부분) 그래프 → 환자별 실행 그래프 통합(STEP 1~10) + 충돌 유형 분류(A~G).

STEP 1 표준 개념 id 정렬: 모듈 concept_map(로컬 → 표준 id)으로 literal 을 정규화. EXACT 만 같은 노드로 합친다.
STEP 2 정확 일치 연결 / STEP 3 상위·하위·관련 관계(concept_relations)는 합치지 않고 간선으로 보존.
STEP 4 공통 환자 관측: L1 사건은 환자당 하나(공유). 질병별 근거 귀속(module, rule, event)은 각각 유지.
STEP 5 중복 규칙: 의미 내용(content_key)이 같은 규칙은 한 내용 노드로 묶고 출처 목록을 합친다(규칙은 모듈별 귀속 유지).
       같은 모듈·같은 해시 중복 입력은 한 번만(멱등). 같은 모듈 id·다른 해시는 KNOWLEDGE_VERSION_CONFLICT 로 통합 거부.
STEP 6·7 활성 경로·보류 경로(rulegraph.extract E) 연결. STEP 8 공유 검사·증상 = 두 모듈 이상이 쓰는 literal.
STEP 9 질병 간 의존(다른 모듈 결론을 전제·조건으로 쓰는 규칙)과 실제 충돌 관계. STEP 10 실행 그래프(규칙 목록 + 제약).
근거 중복(같은 사건) 과 근거 의존(같은 문서의 다른 사건 SAME_SOURCE_DOC)은 구분: 중복만 하나로 세고, 의존은 표시만.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .model import Module, atom, is_neg, neg


class ModuleVersionConflict(ValueError):
    pass


def _canon(lit: str, cmap: dict) -> str:
    a = atom(lit)
    for pre in ("dx:", "hyp:", "cue:", "sup:", "weak:", "rec:", "state:", "risk:"):
        if a.startswith(pre) and a[len(pre):] in cmap:
            a = pre + cmap[a[len(pre):]]
            break
    else:
        a = cmap.get(a, a)
    return ("-" + a) if is_neg(lit) else a


def align_module(m: Module) -> Module:
    if not m.concept_map:
        return m
    cm = m.concept_map
    rules = [replace(r, premises=tuple(_canon(x, cm) for x in r.premises), conditions=tuple(_canon(x, cm) for x in r.conditions),
                     exceptions=tuple(_canon(x, cm) for x in r.exceptions), conclusion=_canon(r.conclusion, cm)) for r in m.rules]
    cons = [replace(c, actions=tuple(_canon(x, cm) for x in c.actions), condition=tuple(_canon(x, cm) for x in c.condition)) for c in m.constraints]
    return Module(m.module_id, m.version, cm.get(m.disease_concept, m.disease_concept), rules, cons, m.sources, m.scope, dict(cm),
                  list(m.concept_relations), dict(m.meta), m.synthetic)


@dataclass
class Integrated:
    modules: list
    rules: list
    constraints: list
    content_groups: dict = field(default_factory=dict)     # content_key → [rule key]
    shared_literals: dict = field(default_factory=dict)    # literal → {module}
    cross_module_deps: list = field(default_factory=list)  # (rule key, literal, providing modules)
    concept_relations: list = field(default_factory=list)
    duplicates_dropped: list = field(default_factory=list)
    alignment: dict = field(default_factory=dict)


def integrate(modules: list) -> Integrated:
    seen, mods, dropped = {}, [], []
    for m in modules:
        h = m.khash()
        if m.module_id in seen:
            if seen[m.module_id] == h:
                dropped.append(m.module_id)
                continue
            raise ModuleVersionConflict(f"{m.module_id}: 같은 모듈 id 의 서로 다른 지식 버전 동시 입력")
        seen[m.module_id] = h
        mods.append(align_module(m))
    rules = [r for m in mods for r in m.rules]
    cons = [c for m in mods for c in m.constraints]
    groups: dict = {}
    for r in rules:
        if r.kind != "CONTEXT":
            groups.setdefault(r.content_key(), []).append(f"{r.module_id}/{r.rule_id}")
    use: dict = {}
    for r in rules:
        for x in r.premises + r.conditions:
            use.setdefault(atom(x), set()).add(r.module_id)
    concl_by: dict = {}
    for r in rules:
        if r.kind != "CONTEXT" and r.status == "ACTIVE":
            concl_by.setdefault(atom(r.conclusion), set()).add(r.module_id)
    deps = []
    for r in rules:
        for x in r.premises + r.conditions + r.exceptions:
            prov = concl_by.get(atom(x), set()) - {r.module_id}
            if prov:
                deps.append((f"{r.module_id}/{r.rule_id}", x, tuple(sorted(prov))))
    return Integrated(mods, rules, cons, {k: v for k, v in groups.items() if len(v) > 1},
                      {k: v for k, v in use.items() if len(v) > 1}, deps, [t for m in mods for t in m.concept_relations], dropped,
                      {m.module_id: dict(m.concept_map) for m in mods})


def evidence_dependencies(record, used_events: dict) -> dict:
    """used_events: (module, rule) → 사건 id 집합. 같은 사건 여러 모듈 사용 = SHARED_EVENT(1회 계산), 같은 문서 다른 사건 = SAME_SOURCE_DOC."""
    ev = {e.event_id: e for e in record.usable()}
    shared, by_doc = {}, {}
    for k, es in used_events.items():
        for e in es:
            shared.setdefault(e, set()).add(k[0])
    for e in {x for es in used_events.values() for x in es}:
        d = ev[e].source_doc if e in ev else None
        if d:
            by_doc.setdefault(d, set()).add(e)
    return {"shared_events": {e: sorted(m) for e, m in shared.items() if len(m) > 1},
            "same_source_doc_groups": {d: sorted(es) for d, es in by_doc.items() if len(es) > 1},
            "duplicate_records_merged": list(record.merged_duplicates)}


CONFLICT_TYPES = {"A": "RECORD_CONFLICT", "B": "EVIDENCE_COEXISTENCE", "C": "APPLICABILITY_UNMET", "D": "RECOMMENDATION_CONFLICT",
                  "E": "KNOWLEDGE_SOURCE_CONFLICT", "F": "DISEASE_COEXISTENCE", "G": "SCOPE_DIFFERENCE"}


def classify_conflicts(integ: Integrated, record, evals: dict, decisions: dict, established: dict) -> list:
    out = []
    lits = {atom(x) for r in integ.rules for x in r.premises + r.conditions}
    for a in sorted(lits):
        fs = record.fact(a)
        if fs.value == "CONFLICT":
            out.append(("A", a, fs.events))
    for mid, d in decisions.items():
        if d.support_rules and d.weakening_rules:
            out.append(("B", d.disease, tuple(d.support_rules + d.weakening_rules)))
    for (mid, rid), e in evals.items():
        if e.activation in ("INACTIVE", "PENDING") and (e.unmet or e.missing) and e.reason.startswith("CONDITION"):
            out.append(("C", f"{mid}/{rid}", tuple(e.unmet or e.missing)))
    retained = [d for d in decisions.values() if d.status in ("SUPPORTED", "CONFLICT")]
    if len(retained) > 1:
        out.append(("F", "|".join(sorted(d.disease for d in retained)), ()))
    estab = [r for r in integ.rules if established.get(f"{r.module_id}/{r.rule_id}")]
    for i, r1 in enumerate(estab):
        for r2 in estab[i + 1:]:
            if r1.conclusion == neg(r2.conclusion):
                scope = any(neg(c) in r2.conditions for c in r1.conditions)
                if scope:
                    t = "G"
                elif r1.conclusion.lstrip("-").startswith("do:"):
                    t = "D"
                else:
                    t = "E"
                out.append((t, atom(r1.conclusion), (f"{r1.module_id}/{r1.rule_id}", f"{r2.module_id}/{r2.rule_id}")))
    for c in integ.constraints:
        if c.ctype == "MUTEX" and all(any(established.get(f"{r.module_id}/{r.rule_id}") and r.conclusion == a for r in integ.rules)
                                      for a in c.actions):
            out.append(("D", "|".join(c.actions), (c.cid,)))
    return [{"type": t, "name": CONFLICT_TYPES[t], "target": x, "detail": list(d)} for t, x, d in out]

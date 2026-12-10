"""검증기 A~G(산출물 12). 자동 수정 금지 — 발견만 보고한다.

심각도
  FORMAL_ERROR   형식 오류(스키마·순환·누수 등 기계적으로 틀림)
  EXPERT_REVIEW  전문가 검토 필요(출처 간 계층 불일치·기억 기반 근거·위험요인의 지지 사용 등 — 기계가 옳고 그름을 판정하지 않음)
  WARNING        주의(같은 출처 id 의 서지 표기 차이 등)
"""
from __future__ import annotations

from dataclasses import dataclass

from .schema import ALL_TYPES, ASSERTION_REQUIRED, EVIDENCE_TYPES, PATIENT_LAYER_TYPES, PREDICATES, TYPE2CAT
from .store import OntologyStore

FE, ER, WN = "FORMAL_ERROR", "EXPERT_REVIEW", "WARNING"
PERMITTED = ("ACTIVE_FOR_REASONING", "REFERENCE_ONLY", "UNVALIDATED", "PROHIBITED_FOR_REASONING", "DEPRECATED")
VALIDATION = ("UNVALIDATED", "SYNTHETIC_TEST_ONLY", "HUMAN_ANNOTATED", "EXPERT_REVIEWED")


@dataclass(frozen=True)
class Finding:
    category: str          # A~G
    code: str
    severity: str
    targets: tuple
    message: str = ""


# ── A 스키마 ──────────────────────────────────────────────────────────────────────────────
def validate_schema(store: OntologyStore) -> list[Finding]:
    out = []
    for c in store.concepts.values():
        if c.concept_type not in ALL_TYPES:
            out.append(Finding("A", "UNKNOWN_CONCEPT_TYPE", FE, (c.concept_id,), c.concept_type))
        if c.concept_type in PATIENT_LAYER_TYPES:
            out.append(Finding("A", "PATIENT_TYPE_IN_GENERAL_STORE", FE, (c.concept_id,)))
    for a in store.assertions.values():
        for f in ASSERTION_REQUIRED:
            v = getattr(a, f)
            if v is None or (isinstance(v, str) and not v.strip()):
                out.append(Finding("A", "REQUIRED_FIELD_EMPTY", FE, (a.assertion_id, f)))
        p = PREDICATES.get(a.predicate)
        if p is None:
            out.append(Finding("A", "UNKNOWN_PREDICATE", FE, (a.assertion_id, a.predicate)))
            continue
        if p.layer == "PATIENT":
            out.append(Finding("A", "PATIENT_PREDICATE_IN_GENERAL_STORE", FE, (a.assertion_id, a.predicate)))
        for role, cid, allowed in (("subject", a.subject_id, p.domain), ("object", a.object_id, p.range)):
            c = store.concepts.get(cid)
            if c is None:
                out.append(Finding("A", "MISSING_CONCEPT_REFERENCE", FE, (a.assertion_id, role, cid)))
            elif allowed and c.concept_type not in allowed:
                out.append(Finding("A", "TYPE_NOT_ALLOWED", FE, (a.assertion_id, role, cid, c.concept_type, a.predicate)))
        for cid in a.required_conditions:
            if cid not in store.concepts:
                out.append(Finding("A", "MISSING_CONDITION_CONCEPT", FE, (a.assertion_id, cid)))
        if a.permitted_use not in PERMITTED:
            out.append(Finding("A", "UNKNOWN_PERMITTED_USE", FE, (a.assertion_id, a.permitted_use)))
        if a.validation_status not in VALIDATION:
            out.append(Finding("A", "UNKNOWN_VALIDATION_STATUS", FE, (a.assertion_id, a.validation_status)))
    return out


# ── B 계층 ────────────────────────────────────────────────────────────────────────────────
def _cycles(store: OntologyStore) -> list[tuple]:
    WHITE, GREY, BLACK = 0, 1, 2
    color, found = {}, []
    for start in sorted(store.parents):
        if color.get(start, WHITE) != WHITE:
            continue
        stack = [(start, iter([p for p, _ in store.parents.get(start, ())]))]
        path = [start]
        color[start] = GREY
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = BLACK
                stack.pop()
                path.pop()
                continue
            st = color.get(nxt, WHITE)
            if st == GREY:
                found.append(tuple(path[path.index(nxt):] + [nxt]))
            elif st == WHITE:
                color[nxt] = GREY
                path.append(nxt)
                stack.append((nxt, iter([p for p, _ in store.parents.get(nxt, ())])))
    return found


def validate_hierarchy(store: OntologyStore) -> list[Finding]:
    from .query import hierarchy_disagreements
    out = []
    for a in store.assertions.values():
        if a.predicate in ("IS_A", "HAS_SUBTYPE"):
            if a.subject_id == a.object_id:
                out.append(Finding("B", "SELF_REFERENCE", FE, (a.assertion_id,)))
            s, o = store.concepts.get(a.subject_id), store.concepts.get(a.object_id)
            if s and o and TYPE2CAT.get(s.concept_type) != TYPE2CAT.get(o.concept_type):
                out.append(Finding("B", "IS_A_ACROSS_CATEGORY", FE, (a.assertion_id, s.concept_type, o.concept_type)))
            child, parent = (s, o) if a.predicate == "IS_A" else (o, s)
            if child and parent and child.concept_type == "Disease" and parent.concept_type == "DiseaseSubtype":
                out.append(Finding("B", "SUSPICIOUS_PARENT_CHILD_TYPES", ER, (a.assertion_id,)))
    for cyc in _cycles(store):
        out.append(Finding("B", "IS_A_CYCLE", FE, cyc))
    isa = {(a.subject_id, a.object_id) for a in store.assertions.values() if a.predicate == "IS_A"}
    for a in store.assertions.values():
        if a.predicate == "HAS_SUBTYPE" and (a.subject_id, a.object_id) in isa:
            out.append(Finding("B", "INVERSE_INCONSISTENT", FE, (a.assertion_id,), "HAS_SUBTYPE(a,b) 와 IS_A(a,b) 동시"))
    seen = {}
    for c in store.concepts.values():
        for m in c.codes:
            if m.match == "EXACT_MATCH":
                seen.setdefault((m.system, m.code), []).append(c.concept_id)
    for k, v in sorted(seen.items()):
        if len(v) > 1:
            out.append(Finding("B", "DUPLICATE_CONCEPT_CANDIDATE", ER, (k,) + tuple(sorted(v)), "같은 코드 EXACT 매핑 개념 2개 이상"))
    groups = {}
    for a in store.assertions.values():
        if a.conflict_group and a.predicate == "IS_A":
            groups.setdefault(a.conflict_group, []).append(a)
    for g, items in sorted(groups.items()):
        child = items[0].subject_id
        parents = sorted({x.object_id for x in items})
        targets = {p: hierarchy_disagreements(store, child, p) for p in parents}
        out.append(Finding("B", "HIERARCHY_SOURCE_DISAGREEMENT", ER, (g, child, tuple(parents)),
                           "출처별 상위 개념: " + "; ".join(f"{p}:{','.join(s for s, v in d.items() if v)}" for p, d in targets.items())))
    return out


# ── C 의료 의미(일반 지식) ─────────────────────────────────────────────────────────────────
def validate_semantics(store: OntologyStore) -> list[Finding]:
    out = []
    for a in store.of_predicate("MUST_NOT_MAP_TO"):
        s, t = store.concepts.get(a.subject_id), store.concepts.get(a.object_id)
        if not (s and t):
            continue
        tcodes = {(m.system, m.code) for m in t.codes}
        for m in s.codes:
            if (m.system, m.code) in tcodes and m.match in ("EXACT_MATCH", "NARROW_MATCH"):
                out.append(Finding("C", "PROHIBITED_MAPPING_PRESENT", FE, (a.relation_id, s.concept_id, m.code)))
        for b in store.out(s.concept_id, "EXACT_MATCH") + store.out(s.concept_id, "NARROW_MATCH"):
            if b.object_id == t.concept_id:
                out.append(Finding("C", "PROHIBITED_MAPPING_PRESENT", FE, (a.relation_id, b.assertion_id)))
        for b in store.out(s.concept_id, "IS_A"):
            if b.object_id == t.concept_id:
                out.append(Finding("C", "GENERAL_PLACED_UNDER_SPECIFIC", FE, (a.relation_id, b.assertion_id)))
    for a in store.of_predicate("HAS_RISK_FACTOR"):
        if a.permitted_use != "ACTIVE_FOR_REASONING":
            continue
        for p in ("SUPPORTS_HYPOTHESIS", "DISCRIMINATING_FOR_REVIEW"):
            for b in store.out(a.object_id, p):
                if b.object_id == a.subject_id and b.permitted_use == "ACTIVE_FOR_REASONING":
                    out.append(Finding("C", "RISK_FACTOR_USED_AS_SUPPORT", ER, (a.assertion_id, b.assertion_id)))
        obj = store.concepts.get(a.object_id)
        txt = (a.applicability_conditions + " " + a.limitations).lower()
        if obj and obj.concept_type == "MedicalHistory" and ("활성" in txt or "active" in txt) and not a.required_conditions:
            out.append(Finding("C", "ACTIVE_STATUS_CONDITION_NOT_STRUCTURED", FE, (a.assertion_id,), "과거력 ≠ 활성: 구조화 조건 없음"))
    for a in store.assertions.values():
        if a.result_polarity and a.predicate in ("SUPPORTS_HYPOTHESIS", "WEAKENS_HYPOTHESIS", "NOT_INFORMATIVE_FOR",
                                                 "DISCRIMINATING_FOR_REVIEW"):
            s = store.concepts.get(a.subject_id)
            if s and s.concept_type != "TestResult":
                out.append(Finding("C", "TEST_CONCEPT_USED_AS_RESULT", FE, (a.assertion_id, s.concept_type)))
        if a.subject_id.startswith(("patient:", "obs:", "diagnosis:")) or a.object_id.startswith(("patient:", "obs:", "diagnosis:")):
            out.append(Finding("C", "PATIENT_INSTANCE_IN_GENERAL_KNOWLEDGE", FE, (a.assertion_id,)))
    return out


def validate_patient_semantics(store: OntologyStore, kg, m3_inputs=None) -> list[Finding]:
    out = []
    for o in kg.observations.values():
        src = (o.evidence.provenance or {}).get("mapped_from_concept")
        if o.usable and src and o.concept_id:
            src_ids = store.resolve(src) or [src]
            from .query import _closure
            for s in src_ids:
                if o.concept_id in {n for n, _d, _p in _closure(store, s, False, None, ("ACTIVE_FOR_REASONING",))}:
                    out.append(Finding("C", "DOWNWARD_PROMOTION_PARENT_TO_CHILD", FE, (o.obs_id, s, o.concept_id),
                                       "상위 표현(예: 일반 흉통)을 하위 개념(흉막성)으로 사용"))
            for s in src_ids:
                for a in store.out(s, "MUST_NOT_MAP_TO"):
                    if a.object_id == o.concept_id:
                        out.append(Finding("C", "PROHIBITED_MAPPING_USED", FE, (o.obs_id, a.relation_id)))
    for n in kg.nodes.values():
        if n.node_type == "ConfirmedDiagnosis" and n.attr("explains_all_findings") is not False:
            out.append(Finding("C", "DIAGNOSIS_AUTO_EXPLAINS_ALL", FE, (n.node_id,)))
        if n.node_type == "ClinicalHypothesis" and n.attr("status") != "PROVISIONAL":
            out.append(Finding("C", "HYPOTHESIS_NOT_PROVISIONAL", FE, (n.node_id,)))
    if m3_inputs is not None:
        byid = {o.evidence.evidence_id: o for o in kg.observations.values()}
        for leg, it in list(m3_inputs.asof.items.items()) + list(m3_inputs.extra_items.items()):
            o = byid.get(it.evidence_id)
            if o is None:
                continue
            st = o.evidence.assertion_status.value
            if it.state == "CONFIRMED_NEGATIVE" and st != "ABSENT" and not (o.concept_id and store.concepts[o.concept_id].attr("polarity")):
                out.append(Finding("C", "UNCONFIRMED_AS_NEGATIVE", FE, (leg, o.obs_id, st)))
            if st == "HISTORICAL" and store.concepts[o.concept_id].concept_type in ("Symptom", "Sign", "ClinicalFinding"):
                out.append(Finding("C", "HISTORICAL_USED_AS_CURRENT", FE, (leg, o.obs_id)))
    return out


# ── D 출처 ────────────────────────────────────────────────────────────────────────────────
def validate_provenance(store: OntologyStore, kb=None) -> list[Finding]:
    out = []
    for a in store.assertions.values():
        p = PREDICATES.get(a.predicate)
        if p is None:
            continue
        if p.source_required and a.source_id not in store.sources:
            out.append(Finding("D", "UNKNOWN_SOURCE_REFERENCE", FE, (a.assertion_id, a.source_id)))
        if p.source_required and not str(a.source_version).strip():
            out.append(Finding("D", "SOURCE_VERSION_MISSING", FE, (a.assertion_id,)))
        if p.applicability_required and not str(a.applicability_conditions).strip():
            out.append(Finding("D", "APPLICABILITY_MISSING", FE, (a.assertion_id,)))
        if a.evidence_type not in EVIDENCE_TYPES:
            out.append(Finding("D", "EVIDENCE_TYPE_UNKNOWN", ER, (a.assertion_id, a.evidence_type)))
        if any(r.verification == "MEMORY" for r in a.source_refs):
            out.append(Finding("D", "EVIDENCE_FROM_MEMORY", ER, (a.assertion_id,)))
        if a.is_synthetic and a.permitted_use == "ACTIVE_FOR_REASONING":
            out.append(Finding("D", "SYNTHETIC_ASSERTION_ACTIVE", FE, (a.assertion_id,)))
        for r in a.source_refs:
            if r.source_id not in store.sources:
                out.append(Finding("D", "UNKNOWN_SOURCE_REFERENCE", FE, (a.assertion_id, r.source_id)))
    for sid, v in sorted(store.source_citation_variants.items()):
        if len(v) > 1:
            out.append(Finding("D", "SOURCE_CITATION_VARIANTS", WN, (sid, len(v))))
    if kb is not None:
        status = {}
        for a in store.assertions.values():
            status.setdefault(a.relation_id, set()).add(a.permitted_use)
        used = {r.id for r in kb.relations} | {v for v in kb.flags.values() if isinstance(v, str)} | \
               {x for v in kb.flags.values() if isinstance(v, list) for x in v}
        for rid in sorted(used):
            if status.get(rid) != {"ACTIVE_FOR_REASONING"}:
                out.append(Finding("D", "NON_ACTIVE_RELATION_USED_FOR_REASONING", FE, (rid, tuple(sorted(status.get(rid, ()))))))
    return out


# ── E 시간 ────────────────────────────────────────────────────────────────────────────────
def validate_time(kg, m3_inputs=None) -> list[Finding]:
    out = []
    for o in kg.observations.values():
        ev = o.evidence
        if ev.time_availability.value != "AVAILABLE_AS_OF":
            out.append(Finding("E", "NON_AVAILABLE_EVIDENCE_INCLUDED", FE, (o.obs_id, ev.time_availability.value)))
        if ev.available_at is None:
            out.append(Finding("E", "AVAILABLE_AT_MISSING", FE, (o.obs_id,)))
        elif ev.available_at > kg.as_of:
            out.append(Finding("E", "FUTURE_INFORMATION", FE, (o.obs_id,)))
        if ev.documented_at and ev.observed_at and ev.documented_at < ev.observed_at:
            out.append(Finding("E", "DOCUMENTED_BEFORE_OBSERVED", FE, (o.obs_id,), "작성 시점·관측 시점 혼동 가능"))
        if ev.available_at and ev.observed_at and ev.available_at < ev.observed_at:
            out.append(Finding("E", "AVAILABLE_BEFORE_OBSERVED", FE, (o.obs_id,)))
        if ev.documented_at and ev.documented_at > kg.as_of:
            out.append(Finding("E", "DOCUMENTED_AFTER_AS_OF_USED", FE, (o.obs_id,)))
    excl = {eid for eid, _w, _e in kg.excluded}
    for did, _cid, oid in kg.confirmed:
        if kg.observations[oid].evidence.evidence_id in excl:
            out.append(Finding("E", "POST_DIAGNOSIS_RECORD_USED", FE, (did,)))
    if m3_inputs is not None:
        for leg, it in list(m3_inputs.asof.items.items()) + list(m3_inputs.extra_items.items()):
            if it.evidence_id in excl:
                out.append(Finding("E", "EXCLUDED_EVIDENCE_IN_M3_INPUT", FE, (leg, it.evidence_id)))
            if it.available_at is not None and it.available_at > kg.as_of:
                out.append(Finding("E", "FUTURE_INFORMATION_IN_M3_INPUT", FE, (leg,)))
    return out


# ── F 단위·검사 ───────────────────────────────────────────────────────────────────────────
def validate_units_tests(store: OntologyStore, kg=None) -> list[Finding]:
    out = []
    for a in store.assertions.values():
        if a.predicate in ("SUPPORTS_HYPOTHESIS", "WEAKENS_HYPOTHESIS") and not a.required_conditions:
            out.append(Finding("F", "TEST_INTERPRETATION_WITHOUT_CONDITION", FE, (a.assertion_id,)))
        if a.predicate == "HAS_REFERENCE_RANGE":
            rr = store.concepts.get(a.object_id)
            if not a.population_scope.strip() or (rr and not rr.attr("population")):
                out.append(Finding("F", "REFERENCE_RANGE_POPULATION_MISSING", FE, (a.assertion_id,)))
    if kg is None:
        return out
    by_test = {}
    for m in kg.measurements:
        by_test.setdefault(m.test_concept_id, []).append(m)
        allowed = {x.object_id for x in store.out(m.test_concept_id, "HAS_UNIT")}
        if m.status == "RESULTED" and m.unit_concept_id and allowed and m.unit_concept_id not in allowed:
            out.append(Finding("F", "UNIT_NOT_DECLARED_FOR_TEST", FE, (m.measurement_id, m.unit_concept_id)))
        if m.status == "RESULTED" and m.value is not None and not m.unit_concept_id:
            out.append(Finding("F", "VALUE_WITHOUT_UNIT", FE, (m.measurement_id,)))
        if m.status != "RESULTED" and m.interpretation in ("NORMAL",):
            out.append(Finding("F", "NOT_PERFORMED_AS_NORMAL", FE, (m.measurement_id, m.status)))
        if m.reference_range_id:
            rr = store.concepts.get(m.reference_range_id)
            if rr is None:
                out.append(Finding("F", "REFERENCE_RANGE_UNKNOWN", FE, (m.measurement_id,)))
            else:
                if rr.attr("unit") != m.unit_concept_id:
                    out.append(Finding("F", "REFERENCE_RANGE_UNIT_MISMATCH", FE, (m.measurement_id, rr.attr("unit"), m.unit_concept_id)))
                if m.patient_population and rr.attr("population") != m.patient_population:
                    out.append(Finding("F", "REFERENCE_RANGE_POPULATION_MISMATCH", FE, (m.measurement_id, rr.attr("population"),
                                                                                       m.patient_population)))
        if m.status == "RESULTED" and m.interpretation is None and m.reference_range_id is None:
            out.append(Finding("F", "RESULT_WITHOUT_INTERPRETATION_BASIS", WN, (m.measurement_id,)))
    for t, ms in sorted(by_test.items()):
        res = [m for m in ms if m.status == "RESULTED"]
        if len({m.unit_concept_id for m in res}) > 1:
            out.append(Finding("F", "UNIT_MIXING_IN_SERIES", FE, (t,) + tuple(sorted(m.measurement_id for m in res))))
        if len({m.method for m in res}) > 1:
            out.append(Finding("F", "METHOD_MIXING_IN_SERIES", ER, (t,) + tuple(sorted(m.measurement_id for m in res)),
                               "방법이 다른 결과 직접 비교 금지"))
    return out


# ── G 변경(결정론·순서·버전·의미 보존·회귀) ───────────────────────────────────────────────────
def validate_change(build_core, build_full) -> list[Finding]:
    """build_core/build_full: () → (store, report). 01B 원 지식과의 의미 동일성은 adapter 비교로 확인."""
    from . import m3m4_adapter as AD
    out = []
    s1, _ = build_core()
    s2, _ = build_core()
    if s1.version_hash() != s2.version_hash():
        out.append(Finding("G", "NON_DETERMINISTIC_BUILD", FE, ()))
    rev = type(s1)(s1.name)
    for c in reversed(list(s1.concepts.values())):
        rev.add_concept(c)
    for s in reversed(list(s1.sources.values())):
        rev.add_source(s)
    for a in reversed(list(s1.assertions.values())):
        rev.add_assertion(a)
    if rev.version_hash() != s1.version_hash():
        out.append(Finding("G", "ORDER_DEPENDENT_VERSION", FE, ()))
    if AD.compare_kb(AD.ontology_to_kb(rev), AD.ontology_to_kb(s1)):
        out.append(Finding("G", "ORDER_DEPENDENT_ADAPTER", FE, ()))
    ref = AD.KL.load_relations()
    d = AD.compare_kb(AD.ontology_to_kb(s1), ref)
    if d:
        out.append(Finding("G", "COPD_PE_SEMANTICS_CHANGED", FE, tuple(d)))
    full, _ = build_full()
    d2 = AD.compare_kb(AD.ontology_to_kb(full), ref)
    if d2:
        out.append(Finding("G", "NEW_MODULE_REGRESSION", FE, tuple(d2)))
    if full.version_hash() == s1.version_hash():
        out.append(Finding("G", "VERSION_NOT_TRACKING_CHANGE", FE, ()))
    return out


def run_all(store: OntologyStore, kg=None, m3_inputs=None, kb=None) -> list[Finding]:
    out = validate_schema(store) + validate_hierarchy(store) + validate_semantics(store) + validate_provenance(store, kb)
    out += validate_units_tests(store, kg)
    if kg is not None:
        out += validate_patient_semantics(store, kg, m3_inputs) + validate_time(kg, m3_inputs)
    return out


def summarize(findings: list[Finding]) -> dict:
    s = {}
    for f in findings:
        s.setdefault(f.severity, {}).setdefault(f"{f.category}:{f.code}", 0)
        s[f.severity][f"{f.category}:{f.code}"] += 1
    return s

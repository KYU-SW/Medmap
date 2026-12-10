"""질의·추론 인터페이스 Q1~Q15(산출물 10).

추론 종류를 결과에 표시한다:
  HIERARCHY_INFERENCE  — 형식 계층(IS_A 전이 폐포) 탐색. 임상 추론 아님
  KNOWLEDGE_LOOKUP     — 단언 조회(출처·사용 허용 포함). 판정 아님
  PATIENT_STATE        — 환자 KG 상태 조회(시점 관문 통과분)
  IMPACT_ANALYSIS      — 지식 변경 영향 재계산(합성 입력)
미검증 자동 확장 금지: 기본적으로 ACTIVE_FOR_REASONING 단언만 따라가며, 다른 사용 상태는 별도 목록으로만 돌려준다.

공통 자료구조: OntologyStore 색인(by_subject/by_object/parents/children). 계층 BFS O(V+E)(방문 부분그래프 기준).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .store import OntologyStore

ACTIVE = "ACTIVE_FOR_REASONING"


@dataclass
class QueryResult:
    query: str
    inference_kind: str
    items: list
    reference_only: list = field(default_factory=list)   # 참조·미검증·합성 단언(판정 미사용)
    notes: list = field(default_factory=list)


def _ok(a, include: tuple) -> bool:
    return a.permitted_use in include


def _closure(store: OntologyStore, cid: str, up: bool, sources: set | None, include: tuple) -> list[tuple[str, int, tuple]]:
    adj = store.parents if up else store.children
    out, seen, q = [], {cid}, deque([(cid, 0, ())])
    while q:
        c, d, path = q.popleft()
        for n, aid in adj.get(c, ()):
            a = store.assertions[aid]
            if not _ok(a, include) or (sources and a.source_id not in sources) or n in seen:
                continue
            seen.add(n)
            out.append((n, d + 1, path + (aid,)))
            q.append((n, d + 1, path + (aid,)))
    return out


# Q1 하위 질병
def q1_subtypes(store, disease, sources=None, include=(ACTIVE,)) -> QueryResult:
    return QueryResult("Q1_SUBTYPES", "HIERARCHY_INFERENCE", _closure(store, disease, False, sources, include),
                       notes=["출처 필터 없으면 출처별 계층의 합집합 — 경로 단언 id 로 출처 구분"])


# Q2 상위 질병
def q2_supertypes(store, disease, sources=None, include=(ACTIVE,)) -> QueryResult:
    return QueryResult("Q2_SUPERTYPES", "HIERARCHY_INFERENCE", _closure(store, disease, True, sources, include))


def hierarchy_disagreements(store, child: str, ancestor: str) -> dict:
    """출처별로 child 가 ancestor 의 하위인지(전이 포함) — 출처 간 불일치 확인(병합하지 않음)."""
    srcs = sorted({a.source_id for a in store.assertions.values() if a.predicate == "IS_A"})
    return {s: any(n == ancestor for n, _d, _p in _closure(store, child, True, {s}, (ACTIVE,))) for s in srcs}


def _states(store, disease) -> list[str]:
    return [disease] + [a.object_id for a in store.out(disease, "HAS_STATE")] + [n for n, _d, _p in _closure(store, disease, False, None, (ACTIVE,))]


# Q3 상태에서 설명 가능한 소견
def q3_explainable_findings(store, state, include=(ACTIVE,)) -> QueryResult:
    act, ref = [], []
    for a in store.out(state, "CAN_EXPLAIN") + store.out(state, "HAS_PHENOTYPE"):
        (act if _ok(a, include) else ref).append((a.object_id, a.relation_id, a.permitted_use))
    return QueryResult("Q3_EXPLAINABLE", "KNOWLEDGE_LOOKUP", sorted(act), sorted(ref),
                       ["CAN_EXPLAIN ≠ 유일 원인. 보유 상태와 악화 상태는 별도 질의(합치지 않음)"])


# Q4 두 질병의 공유 소견
def q4_shared_findings(store, d1, d2, include=(ACTIVE,)) -> QueryResult:
    def fset(d):
        s = {}
        for st in _states(store, d):
            for a in store.out(st, "CAN_EXPLAIN") + store.out(st, "HAS_PHENOTYPE"):
                if _ok(a, include):
                    s.setdefault(a.object_id, []).append(a.relation_id)
        return s
    f1, f2 = fset(d1), fset(d2)
    both = sorted(set(f1) & set(f2))
    s1, s2 = set(_states(store, d1)), set(_states(store, d2))
    declared = {}
    for a in store.of_predicate("SHARED_NONSPECIFIC"):
        if _ok(a, include) and a.object_id in s1 | s2:
            declared.setdefault(a.subject_id, set()).add(a.object_id)
    declared_both = sorted(c for c, objs in declared.items() if objs & s1 and objs & s2)
    return QueryResult("Q4_SHARED", "KNOWLEDGE_LOOKUP", [("BOTH_CAN_EXPLAIN", both), ("DECLARED_SHARED_NONSPECIFIC", declared_both)],
                       notes=["공유 소견은 구별 근거가 아님"])


# Q5 별개 질병 검토 근거
def q5_review_cues(store, alt, include=(ACTIVE,)) -> QueryResult:
    act, ref = [], []
    for a in store.inc(alt, "DISCRIMINATING_FOR_REVIEW"):
        row = (a.subject_id, a.relation_id, a.required_conditions, "SINGLE_SCORE_ITEM" in a.semantic_tags)
        (act if _ok(a, include) else ref).append(row)
    return QueryResult("Q5_REVIEW_CUES", "KNOWLEDGE_LOOKUP", sorted(act), sorted(ref), ["검토 단서 ≠ 확진·배제"])


# Q6 검사 해석 적용 조건
def q6_test_conditions(store, test) -> QueryResult:
    rows = [("CONDITION", a.object_id, a.relation_id, a.permitted_use, a.applicability_conditions)
            for a in store.out(test, "HAS_APPLICABILITY_CONDITION")]
    for r in store.out(test, "HAS_RESULT"):
        for a in store.out(r.object_id, "WEAKENS_HYPOTHESIS") + store.out(r.object_id, "SUPPORTS_HYPOTHESIS") + \
                store.out(r.object_id, "NOT_INFORMATIVE_FOR"):
            rows.append((a.predicate, r.object_id, a.relation_id, a.permitted_use, a.required_conditions))
    for a in store.out(test, "HAS_REFERENCE_RANGE"):
        rows.append(("REFERENCE_RANGE", a.object_id, a.relation_id, a.permitted_use, a.population_scope))
    return QueryResult("Q6_TEST_CONDITIONS", "KNOWLEDGE_LOOKUP", rows)


# Q7 환자의 미확인 필요 정보 / Q13 누락 vs 확인된 음성
def _patient_status(kg, store, cid) -> str:
    st = set()
    for o in kg.observations.values():
        if o.concept_id == cid and o.usable:
            st.add(o.evidence.assertion_status.value)
    if not st:
        return "NOT_IN_RECORD"
    if "PRESENT" in st and "ABSENT" in st:
        return "CONFLICT"
    return sorted(st)[0] if len(st) == 1 else "|".join(sorted(st))


def q7_missing_information(store, kg, alt, include=(ACTIVE,)) -> QueryResult:
    need = []
    for a in store.inc(alt, "DISCRIMINATING_FOR_REVIEW") + store.inc(alt, "WEAKENS_HYPOTHESIS"):
        if not _ok(a, include):
            continue
        for c in (a.subject_id,) + tuple(a.required_conditions):
            s = _patient_status(kg, store, c)
            if s in ("NOT_IN_RECORD", "NOT_MENTIONED", "UNCERTAIN", "CONFLICT"):
                need.append((c, s, a.relation_id))
    return QueryResult("Q7_MISSING_INFO", "PATIENT_STATE", sorted(set(need)), notes=["미확인 ≠ 음성. 검사 권고 아님"])


def q13_missing_vs_negative(store, kg, concepts) -> QueryResult:
    return QueryResult("Q13_MISSING_VS_NEGATIVE", "PATIENT_STATE",
                       [(c, {"ABSENT": "CONFIRMED_NEGATIVE", "NOT_MENTIONED": "NOT_MENTIONED(음성 아님)",
                             "NOT_IN_RECORD": "NO_RECORD(음성 아님)"}.get(_patient_status(kg, store, c), _patient_status(kg, store, c)))
                        for c in concepts])


# Q8 관계 출처·제한
def q8_provenance(store, relation_id) -> QueryResult:
    rows = []
    for aid in store.by_relation.get(relation_id, ()):
        a = store.assertions[aid]
        rows.append({"assertion_id": aid, "triple": (a.subject_id, a.predicate, a.object_id), "permitted_use": a.permitted_use,
                     "evidence_type": a.evidence_type, "certainty": a.certainty, "applicability": a.applicability_conditions,
                     "limitations": a.limitations, "sources": [(r.source_id, r.citation, r.location, r.verification) for r in a.source_refs],
                     "validation_status": a.validation_status})
    return QueryResult("Q8_PROVENANCE", "KNOWLEDGE_LOOKUP", rows)


# Q9 표준 코드·매핑 정확도
def q9_codes(store, cid) -> QueryResult:
    c = store.concepts[cid]
    return QueryResult("Q9_CODES", "KNOWLEDGE_LOOKUP", [(m.system, m.code, m.match, m.provenance, m.validation) for m in c.codes],
                       notes=[] if c.codes else ["표준 코드 없음(UNMAPPED 로 보존)"])


# Q10 판단 시점 이후 근거 제외
def q10_excluded_after_asof(kg) -> QueryResult:
    return QueryResult("Q10_EXCLUDED", "PATIENT_STATE", [(eid, why) for eid, why, _ in kg.excluded],
                       notes=["원본은 excluded 에 보존, 추론 입력에서만 제외"])


# Q11 모순·중복 관계 검출
CONFLICTING_PREDICATES = (("DISCRIMINATING_FOR_REVIEW", "SHARED_NONSPECIFIC"), ("SUPPORTS_HYPOTHESIS", "WEAKENS_HYPOTHESIS"),
                          ("DISCRIMINATING_FOR_REVIEW", "NOT_INFORMATIVE_FOR"))


def q11_conflicts_duplicates(store, include_synthetic: bool = True) -> QueryResult:
    trip, pair = {}, {}
    for a in store.assertions.values():
        if a.is_synthetic and not include_synthetic:
            continue
        trip.setdefault((a.subject_id, a.predicate, a.object_id), []).append(a.assertion_id)
        pair.setdefault((a.subject_id, a.object_id), {}).setdefault(a.predicate, []).append(a.assertion_id)
    dups = [(k, v) for k, v in sorted(trip.items()) if len(v) > 1]
    confl = []
    for (s, o), preds in sorted(pair.items()):
        for p1, p2 in CONFLICTING_PREDICATES:
            if p1 in preds and p2 in preds:
                confl.append(((s, o), p1, p2, preds[p1] + preds[p2]))
    groups = {}
    for a in store.assertions.values():
        if a.conflict_group:
            groups.setdefault(a.conflict_group, []).append(a.assertion_id)
    return QueryResult("Q11_CONFLICTS", "KNOWLEDGE_LOOKUP", [("DUPLICATE_TRIPLES", dups), ("CONFLICTING_PREDICATES", confl),
                                                            ("DECLARED_CONFLICT_GROUPS", sorted(groups.items()))],
                       notes=["자동 해소 안 함(덮어쓰기 금지) — 전문가 검토 대상"])


# Q12 기존+별개 질병 동시 검토 관계
def q12_coexistence_bundle(store, chronic, alt, include=(ACTIVE,)) -> QueryResult:
    s1 = set(_states(store, chronic))
    coex = [(a.subject_id, a.object_id, a.relation_id, a.permitted_use) for a in store.of_predicate("COEXISTENCE_PLAUSIBLE") if _ok(a, include) and (
            (a.subject_id in s1 and a.object_id == alt) or (a.object_id in s1 and a.subject_id == alt))]
    return QueryResult("Q12_COEXISTENCE", "KNOWLEDGE_LOOKUP", [
        ("COEXISTENCE_PLAUSIBLE", sorted(set(coex))),
        ("SHARED", q4_shared_findings(store, chronic, alt, include).items),
        ("REVIEW_CUES_FOR_ALT", q5_review_cues(store, alt, include).items),
        ("EXPLAINED_BY_CHRONIC_STATES", {st: q3_explainable_findings(store, st, include).items for st in sorted(s1) if st != chronic})])


# Q14 알고리즘이 사용하지 못한 환자 정보
def q14_unused_patient_info(kg, m3_inputs=None) -> QueryResult:
    rows = [(eid, f"EXCLUDED:{why}") for eid, why, _ in kg.excluded]
    rows += [(o.obs_id, f"MAPPING:{o.mapping_reason}") for o in kg.observations.values() if not o.usable]
    if m3_inputs is not None:
        rows += [(oid, f"M3_UNUSED:{why}") for oid, why in m3_inputs.unused]
    return QueryResult("Q14_UNUSED", "PATIENT_STATE", sorted(set(rows)))


# Q15 관계 변경·삭제의 영향 추적
def q15_impact(store, relation_id: str, cases: list, run_case) -> QueryResult:
    """cases: [(name, payload)] 합성 입력. run_case(store, payload) → 판정(비교 가능한 값).
    관계 id 의 단언을 지운 복사본으로 재계산해 판정이 바뀐 사례를 돌려준다(원 저장소 불변)."""
    affected_concepts = sorted({x for aid in store.by_relation.get(relation_id, ()) for x in
                                (store.assertions[aid].subject_id, store.assertions[aid].object_id)})
    mod = store.copy()
    for aid in list(mod.by_relation.get(relation_id, ())):
        mod.remove_assertion(aid)
    changed = []
    for name, payload in cases:
        before, after = run_case(store, payload), run_case(mod, payload)
        if before != after:
            changed.append((name, before, after))
    return QueryResult("Q15_IMPACT", "IMPACT_ANALYSIS", changed,
                       notes=[f"affected_concepts={affected_concepts}", f"version {store.version_hash()[:12]} → {mod.version_hash()[:12]}"])

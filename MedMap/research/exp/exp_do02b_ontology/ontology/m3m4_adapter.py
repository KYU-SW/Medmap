"""온톨로지 → 01B M3(coexistence_audit)·M4(PCT) 지식 어댑터(산출물 11). M3·M4 코드는 수정하지 않고 import 만 한다.

알고리즘(ontology_to_kb)
  입력  : OntologyStore, chronic_disease(예 MM:COPD), alt_disease(예 MM:PE)
  자료  : 단언 목록(원 관계 순서 legacy.order → sub_index 정렬), 개념 legacy_m3_id, HAS_STATE·HAS_RESULT 색인
  단계  : 1 사용 허용 분류 — ACTIVE_FOR_REASONING 만 판정 관계 후보, REFERENCE_ONLY → context, PROHIBITED → forbidden
          2 술어 → 01B 내부 술어 변환(일반 규칙, 관계 id 하드코딩 없음)
             CAN_EXPLAIN(만성 질병의 상태 → 소견)              → EXPLAINED_BY_STATE(상태)
             SHARED_NONSPECIFIC(소견 → alt)                    → SHARED_NONSPECIFIC(alt)
             DISCRIMINATING_FOR_REVIEW(소견 → alt)             → DISCRIMINATES_FOR(alt)  (+ SINGLE_SCORE_ITEM 표지 → single_item_review)
             HAS_RISK_FACTOR(alt → 요인)                        → RISK_FACTOR_FOR(alt), required_conditions → requires
             WEAKENS_HYPOTHESIS(음성 결과 → alt, 조건 필수)      → EXCLUSION_TEST(검사, requires)  (결과 범주 → HAS_RESULT 역으로 검사)
             semantic_tags 'FLAG:x'                            → flags[x] = relation_id
             그 밖의 ACTIVE 단언(판정 경로 없음)                 → trace_only
          3 개념 → 01B 입력 이름: legacy_m3_id, 결과 범주는 그 검사의 legacy_m3_id
  출력  : knowledge_loader.KnowledgeBase(origin='RELATIONS_YAML' — M3 의 '출처 있는 공존 근거 필수' 분기를 그대로 타게 함)
  복잡도: 단언 m → O(m log m)(정렬) 시간, O(m) 공간
  실패  : ACTIVE 단언의 개념에 legacy id 가 없고 판정 경로가 필요한 경우 → trace_only 로 보고(조용히 판정에 넣지 않음)
          PROHIBITED/REFERENCE 단언이 판정 관계에 들어가면 M3 자체 가드(RuntimeError)가 막는다
"""
from __future__ import annotations

import sys
from pathlib import Path

from .store import OntologyStore

EXP = Path(__file__).resolve().parents[2]
for _d in ("exp_do01b_coexistence", "exp_do01_overshadowing", "exp01b_graph_engine"):
    if str(EXP / _d) not in sys.path:
        sys.path.insert(0, str(EXP / _d))
sys.dont_write_bytecode = True                         # 01B·01A 폴더에 캐시 파일을 만들지 않음

import knowledge_loader as KL  # noqa: E402  (읽기 전용 import)


def _order(a) -> tuple:
    return (a.leg("order", 10 ** 9), a.leg("sub_index", 0), a.assertion_id)


def legacy_of(store: OntologyStore, cid: str) -> str | None:
    c = store.concepts.get(cid)
    if c is None:
        return None
    if c.legacy_m3_id:
        return c.legacy_m3_id
    if c.concept_type == "TestResult":
        tests = [a.subject_id for a in store.inc(cid, "HAS_RESULT")]
        legs = sorted({store.concepts[t].legacy_m3_id for t in tests if store.concepts[t].legacy_m3_id})
        if len(legs) == 1:
            return legs[0]
    return None


def _finding_side(a) -> str:
    """관계의 '소견 쪽' 개념(01B finding 자리): CAN_EXPLAIN·HAS_RISK_FACTOR 는 목적어, 나머지는 주어."""
    return a.object_id if a.predicate in ("CAN_EXPLAIN", "HAS_RISK_FACTOR") else a.subject_id


def _source_str(a) -> str:
    return "; ".join(f"{r.source_id}:{r.citation}[{r.verification or '?'}]" for r in a.source_refs)


def ontology_to_kb(store: OntologyStore, chronic: str = "MM:COPD", alt: str = "MM:PE",
                   include_synthetic: bool = False) -> "KL.KnowledgeBase":
    alt_leg = legacy_of(store, alt)
    states = {a.object_id for a in store.out(chronic, "HAS_STATE")}
    rels, context, forbidden, trace_only, flags, ctx_subj = [], [], [], [], {}, {}
    seen_ctx, seen_forb, seen_trace = set(), set(), set()
    for a in sorted(store.assertions.values(), key=_order):
        if a.is_synthetic and not include_synthetic:
            continue                                  # 합성 스키마 검증용 단언은 판정 지식에 들어가지 않는다
        if a.leg("order") is None and a.permitted_use != "ACTIVE_FOR_REASONING":
            continue                                  # 구조 단언(모듈)·참조 단언은 01B 에 대응 항목이 없음
        rid = a.relation_id
        if a.permitted_use == "PROHIBITED_FOR_REASONING":
            if rid not in seen_forb:
                forbidden.append(rid)
                seen_forb.add(rid)
            continue
        if a.permitted_use == "REFERENCE_ONLY":
            if rid not in seen_ctx:
                context.append(rid)
                seen_ctx.add(rid)
                f = (a.leg("finding") or {})
                cs = legacy_of(store, _finding_side(a)) if f.get("concept") is not None and "|" not in str(f.get("concept")) else None
                if cs:
                    ctx_subj.setdefault(cs, []).append(rid)
            continue
        if a.permitted_use != "ACTIVE_FOR_REASONING":
            continue                                  # UNVALIDATED·DEPRECATED 는 판정에 쓰지 않음
        raw = str((a.leg("finding") or {}).get("concept"))
        src = _source_str(a)
        req = tuple(legacy_of(store, c) or c for c in a.required_conditions)
        made = False
        for t in a.semantic_tags:
            if t.startswith("FLAG:"):
                flags[t[5:]] = rid
                made = True
        if a.predicate == "CAN_EXPLAIN" and a.subject_id in states:
            s = legacy_of(store, a.object_id)
            if s:
                rels.append(KL.Relation(rid, "USE", s, "EXPLAINED_BY_STATE", legacy_of(store, a.subject_id), src, (), req, raw))
                made = True
        elif a.predicate == "SHARED_NONSPECIFIC" and a.object_id == alt:
            s = legacy_of(store, a.subject_id)
            if s:
                rels.append(KL.Relation(rid, "USE", s, "SHARED_NONSPECIFIC", alt_leg, src, (), req, raw))
                made = True
        elif a.predicate == "SHARED_NONSPECIFIC":
            made = True if legacy_of(store, a.subject_id) else made   # 상태 쪽 쌍: 01B 는 alt 쪽 1건만 만든다(같은 관계 id)
        elif a.predicate == "DISCRIMINATING_FOR_REVIEW" and a.object_id == alt:
            s = legacy_of(store, a.subject_id)
            if s:
                rels.append(KL.Relation(rid, "USE", s, "DISCRIMINATES_FOR", alt_leg, src, (), req, raw))
                if "SINGLE_SCORE_ITEM" in a.semantic_tags:
                    flags.setdefault("single_item_review", []).append(rid)
                made = True
        elif a.predicate == "HAS_RISK_FACTOR" and a.subject_id == alt:
            s = legacy_of(store, a.object_id)
            if s:
                rels.append(KL.Relation(rid, "USE", s, "RISK_FACTOR_FOR", alt_leg, src, (), req, raw))
                made = True
        elif a.predicate == "WEAKENS_HYPOTHESIS" and a.object_id == alt and a.result_polarity == "NEGATIVE" and a.required_conditions:
            s = legacy_of(store, a.subject_id)
            if s:
                rels.append(KL.Relation(rid, "USE", s, "EXCLUSION_TEST", alt_leg, src, (), req, raw))
                made = True
        if not made and rid not in seen_trace and rid not in {r.id for r in rels} and rid not in flags.values():
            if a.leg("order") is not None:            # 01B 원 관계(USE)인데 판정 경로가 없음 → 추적 전용(01B 와 같은 의미)
                trace_only.append(rid)
                seen_trace.add(rid)
            # 모듈 단언(계층·구조 등 ACTIVE)은 M3 판정 경로가 없는 정상 상태 — 01B 지식 객체에 넣지 않는다
    return KL.KnowledgeBase(rels, "RELATIONS_YAML", [], context, forbidden, flags, trace_only, ctx_subj)


def kb_structure(kb) -> dict:
    """구조 비교용 정규형."""
    return {"relations": [(r.id, r.status, r.subject, r.predicate, r.object, r.source, r.qualifier, r.requires, r.raw_subject)
                          for r in kb.relations],
            "context": list(kb.context), "forbidden": list(kb.forbidden), "flags": dict(kb.flags), "trace_only": list(kb.trace_only),
            "context_subjects": {k: list(v) for k, v in kb.context_subjects.items()}, "origin": kb.origin}


def compare_kb(a, b) -> list[str]:
    sa, sb = kb_structure(a), kb_structure(b)
    return [k for k in sa if sa[k] != sb[k]]

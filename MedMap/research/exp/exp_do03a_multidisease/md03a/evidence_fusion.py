"""근거 의존성·중복 묶음(사양 §8-1·2, M3 근거 의존성). 묶음 계산은 재작성하지 않고 graph_engine.eval_disease 의
union-find(같은 source_id · DEPENDS_ON · IS_A)를 01B coexistence_audit.independent_groups 와 같은 방식으로 호출한다.

묶음 사유(모두 기록)
  SAME_CONCEPT_MULTI_DOCUMENT  같은 개념이 여러 문서에 기록(02B dup_groups: POSSIBLE_DUPLICATE_DIFFERENT_SOURCES) — 노드가 같아 1 묶음
  SAME_RECORD                  provenance['same_record_as'] 또는 ['derived_from_test'] 가 같은 근거(같은 검사·같은 원천 행에서 파생)
  DERIVED                      02B 후조합(DERIVED_FROM)·계층 유도(상위 개념) — 원 관측과 같은 evidence 를 공유
  DEPENDS_ON                   저장소의 DEPENDS_ON 단언(현재 01B 지식에는 0건 — 구조만 지원)
레코드 키 규칙(사전 고정): provenance['same_record_as'] > provenance['derived_from_test'] > evidence_id.
  같은 문서(source_id)의 서로 다른 소견은 같은 사건으로 가정하지 않는다(문서 하나에 여러 독립 소견이 적힐 수 있음).
개념 키(사전 고정): 그 개념의 관측 중 명시 키(same_record_as/derived_from_test)가 있으면 그중 사전순 첫 키, 없으면 가장 이른 관측의 evidence_id.
한계: 한 개념이 서로 다른 명시 키를 둘 이상 가지면 첫 키만 union 에 쓴다(문서화된 단순화).
"""
from __future__ import annotations

from . import _paths  # noqa: F401
import graph_engine as GE  # noqa: E402


def _explicit_key(ev) -> str | None:
    p = ev.provenance or {}
    k = p.get("same_record_as") or p.get("derived_from_test")
    return str(k) if k else None


def record_key(ev) -> str:
    p = ev.provenance or {}
    return str(p.get("same_record_as") or p.get("derived_from_test") or ev.evidence_id)


def group_items(store, kg, items: list) -> list[dict]:
    """items: EvidenceItem 목록(같은 개념 여러 관측 가능). 반환: [{group_id, concepts, obs_ids, reasons}] 그리고 각 item.group_id 설정."""
    if not items:
        return []
    concepts = sorted({i.concept_id for i in items})
    first = {}
    for i in sorted(items, key=lambda x: (x.available_at or "", x.obs_id)):
        first.setdefault(i.concept_id, i)
    ckey = {}
    for c in concepts:
        exp = sorted({k for i in items if i.concept_id == c for k in [_explicit_key(kg.observations[i.obs_id].evidence)] if k})
        ckey[c] = exp[0] if exp else record_key(kg.observations[first[c].obs_id].evidence)
    g = GE.MedGraph("DO03A_FUSION")
    g.add_node("DX:ANY", "DISEASE", "any", "TOY", "grouping-only")
    for c in concepts:
        g.add_node(c, "FINDING", c, "TOY", "grouping-only")
        g.add_edge(c, "SUGGESTS", "DX:ANY", "TOY", "grouping-only")
    dep = []
    for a in store.of_predicate("DEPENDS_ON"):
        if a.subject_id in concepts and a.object_id in concepts and a.permitted_use == "ACTIVE_FOR_REASONING":
            g.add_edge(a.subject_id, "DEPENDS_ON", a.object_id, "TOY", a.assertion_id)
            dep.append(a.assertion_id)
    view = {}
    for c in concepts:
        view[c] = GE.EvidenceRecord(c, GE.Status.POSITIVE, ckey[c], 0.0, 0.0, "record", evidence_id=first[c].obs_id)
    de = GE.eval_disease(g, "DX:ANY", view, {})
    out = []
    for gp in sorted(de.support_groups, key=lambda s: sorted(s)):
        gid = "G:" + "+".join(sorted(gp))
        members = [i for i in items if i.concept_id in gp]
        for i in members:
            i.group_id = gid
        reasons = set()
        obs = sorted({i.obs_id for i in members})
        for c in gp:
            n_obs = len({i.obs_id.split("#")[0] for i in members if i.concept_id == c})
            if n_obs > 1:
                reasons.add("SAME_CONCEPT_MULTI_DOCUMENT")
        if any("#" in o for o in obs) or any(i.note.startswith("HIERARCHY_DERIVED") for i in members):
            reasons.add("DERIVED")
        if len(gp) > 1:
            keys = {ckey[c] for c in gp}
            if len(keys) < len(gp):
                reasons.add("SAME_RECORD")
            if any(a for a in dep if store.assertions[a].subject_id in gp):
                reasons.add("DEPENDS_ON")
        out.append({"group_id": gid, "concepts": tuple(sorted(gp)), "obs_ids": tuple(obs), "reasons": tuple(sorted(reasons)) or ("SINGLE",)})
    return out

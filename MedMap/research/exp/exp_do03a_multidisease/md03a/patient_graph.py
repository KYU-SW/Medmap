"""환자별 시간 KG 통합층(M3). 02B build_patient_kg(재사용)가 만든 PatientKG 를 바꾸지 않고, 그 위에 '질병별 판단층'만 덧붙인다.

- 환자마다 새 온톨로지를 만들지 않는다: 노드 유형은 02B 스키마 G_PATIENT_PROCESS 의 DiagnosticAssessment·EvidenceAttribution(기존 57 종류)을 쓴다.
- 관계: 02B 41관계를 먼저 재사용(DERIVED_FROM). 02B 에 의미가 맞는 것이 없는 4개만 03A 환자층 확장으로 둔다(ASSESSMENT_PREDICATES) —
  02B 스키마 파일은 수정하지 않고 대조표는 docs/RELATION_CROSSWALK.md.
- 모든 판단층 간선 속성: source(환자 원천 + 지식 단언 출처), time(이용 가능 시각), confidence(단언 certainty 원문), meaning,
  patient_applicable(이 환자에 적용됐는지), module_version.
- 일반 지식과 환자 기록 분리: 판단층 간선은 kg.edges 에 넣지 않고 assessment_edges 에 따로 둔다(02B 검증기·원본 불변).
"""
from __future__ import annotations

from dataclasses import dataclass, field

ASSESSMENT_PREDICATES = {
    # name: (domain node types, range, meaning, 02B 대응 검토 결과)
    "HAS_ASSESSMENT": ({"Encounter"}, {"DiagnosticAssessment"}, "방문 → 질병 모듈 1개의 판단(진단 아님)",
                       "02B HAS_HYPOTHESIS 는 '잠정 가설' 의미라 모듈 판단 결과(UNKNOWN·NOT_APPLICABLE 포함)와 다름 → 확장"),
    "ASSESSES": ({"DiagnosticAssessment"}, {"CONCEPT"}, "판단 → 대상 질병 개념",
                 "02B INSTANCE_OF 는 '인스턴스 → 일반 개념'(그 질병의 사례) 의미 — 판단 대상과 다름 → 확장"),
    "HAS_ATTRIBUTION": ({"DiagnosticAssessment"}, {"EvidenceAttribution"}, "판단 → 근거 귀속 1건(역할·적용 여부)",
                        "02B 에 환자층 근거 귀속 관계 없음(SUPPORTS_HYPOTHESIS 는 일반층 개념 간) → 확장"),
    "USES_KNOWLEDGE": ({"EvidenceAttribution"}, {"KnowledgeAssertion"}, "근거 귀속 → 사용한 지식 단언 id",
                       "02B SUPPORTED_BY_SOURCE 는 출처 문헌 연결 — 단언 자체 연결 없음 → 확장"),
    "CO_RETAINED_WITH": ({"DiagnosticAssessment"}, {"DiagnosticAssessment"}, "두 판단이 동시에 유지됨(대칭) — 공존 확정 아님",
                         "02B COEXISTENCE_PLAUSIBLE 은 일반 지식(공존 가능성) — 환자 사실과 혼동 금지 → 확장"),
}
REUSED_PREDICATES = ("DERIVED_FROM",)      # 귀속 → 관측(02B PROVENANCE)


@dataclass
class IntegratedKG:
    base: object                                    # 02B PatientKG(불변)
    nodes: dict = field(default_factory=dict)       # id → (type, attrs)
    assessment_edges: list = field(default_factory=list)   # (src, predicate, dst, attrs)
    timeline: list = field(default_factory=list)    # (available_at, observed_at, obs_id, concept, assertion) — 시간순 재구성
    excluded: list = field(default_factory=list)

    def edges_of(self, predicate):
        return [e for e in self.assessment_edges if e[1] == predicate]


def build_integrated_kg(kg, assessments: dict, dispositions: dict, store) -> IntegratedKG:
    ik = IntegratedKG(kg)
    enc = f"encounter:{kg.encounter_id}"
    for mid in sorted(assessments):
        a = assessments[mid]
        aid = f"assessment:{kg.patient_id}:{mid}"
        ik.nodes[aid] = ("DiagnosticAssessment", {"status": a.assessment_status, "disposition": dispositions[mid],
                                                  "module_version": a.disease_module_version, "knowledge_hash": a.knowledge_hash[:16],
                                                  "review_required": a.review_required, "uncertainty": a.uncertainty_reason})
        base = {"module_version": a.disease_module_version, "time": kg.as_of.isoformat()}
        ik.assessment_edges.append((enc, "HAS_ASSESSMENT", aid, {**base, "meaning": ASSESSMENT_PREDICATES["HAS_ASSESSMENT"][2],
                                                                 "source": "03A engine", "confidence": None, "patient_applicable": True}))
        ik.assessment_edges.append((aid, "ASSESSES", a.disease_id, {**base, "meaning": ASSESSMENT_PREDICATES["ASSESSES"][2],
                                                                     "source": "module file", "confidence": None, "patient_applicable": True}))
        rows = [(i, True) for i in list(a.supporting_evidence) + list(a.contradicting_evidence)]
        for r in a.inactive_rules:                                    # 비적용 규칙 중 환자 소견이 있는 것: 적용 안 됨으로 귀속
            if r.state == "INACTIVE" and r.finding_concept:
                for oid, _n in _present_obs(kg, r.finding_concept):
                    rows.append((("RULE", r, oid), False))
        for row, applicable in rows:
            if applicable:
                i = row
                at = f"attr:{mid}:{i.obs_id}:{i.role}:{'|'.join(i.assertion_ids) or 'record'}"
                asr = [store.assertions[x] for x in i.assertion_ids if x in store.assertions]
                conf = "|".join(sorted({x.certainty for x in asr if x.certainty})) or None
                src = {"patient_source": (i.source_id, i.source_type),
                       "knowledge": [(x.assertion_id, x.relation_id, [(s.source_id, s.location) for s in x.source_refs]) for x in asr]}
                attrs = {"role": i.role, "group_id": i.group_id, "concept": i.concept_id, "note": i.note}
                obs, time, assertion_ids = i.obs_id, i.available_at, i.assertion_ids
            else:
                _k, r, oid = row
                at = f"attr:{mid}:{oid}:NOT_APPLICABLE:{r.assertion_id}"
                x = store.assertions[r.assertion_id]
                conf = x.certainty or None
                src = {"patient_source": (kg.observations[oid].evidence.source_id, kg.observations[oid].evidence.source_type),
                       "knowledge": [(x.assertion_id, x.relation_id, [(s.source_id, s.location) for s in x.source_refs])]}
                attrs = {"role": "RULE_NOT_APPLICABLE", "reason": r.reason, "unmet": r.unmet_conditions, "concept": r.finding_concept}
                obs = oid
                ev = kg.observations[oid].evidence
                time = ev.available_at.isoformat() if ev.available_at else None
                assertion_ids = (r.assertion_id,)
            ik.nodes[at] = ("EvidenceAttribution", {**attrs, "patient_applicable": applicable})
            e_attrs = {**base, "time": time, "source": src, "confidence": conf, "patient_applicable": applicable}
            ik.assessment_edges.append((aid, "HAS_ATTRIBUTION", at, {**e_attrs, "meaning": ASSESSMENT_PREDICATES["HAS_ATTRIBUTION"][2]}))
            ik.assessment_edges.append((at, "DERIVED_FROM", obs, {**e_attrs, "meaning": "귀속 → 원 관측(02B DERIVED_FROM 재사용)"}))
            for x in assertion_ids:
                ik.assessment_edges.append((at, "USES_KNOWLEDGE", x, {**e_attrs, "meaning": ASSESSMENT_PREDICATES["USES_KNOWLEDGE"][2]}))
    kept = sorted(m for m, d in dispositions.items() if d in ("RETAINED", "HELD_UNKNOWN", "HELD_WEAKENED"))
    for i, m1 in enumerate(kept):
        for m2 in kept[i + 1:]:
            ik.assessment_edges.append((f"assessment:{kg.patient_id}:{m1}", "CO_RETAINED_WITH", f"assessment:{kg.patient_id}:{m2}",
                                        {"meaning": ASSESSMENT_PREDICATES["CO_RETAINED_WITH"][2], "source": "03A integration",
                                         "time": kg.as_of.isoformat(), "confidence": None, "patient_applicable": True,
                                         "module_version": f"{m1}|{m2}"}))
    for o in sorted(kg.observations.values(), key=lambda x: ((x.evidence.available_at.isoformat() if x.evidence.available_at else ""), x.obs_id)):
        if o.derived_from:
            continue
        ev = o.evidence
        ik.timeline.append((ev.available_at.isoformat() if ev.available_at else None, ev.observed_at.isoformat() if ev.observed_at else None,
                            o.obs_id, o.concept_id or ev.concept_id, ev.assertion_status.value, ev.temporality))
    ik.excluded = sorted((e, w) for e, w, _o in kg.excluded)
    return ik


def _present_obs(kg, cid):
    return [(o.obs_id, "") for o in sorted(kg.observations.values(), key=lambda x: x.obs_id)
            if o.usable and o.concept_id == cid and o.evidence.assertion_status.value in ("PRESENT", "HISTORICAL")]


def validate_integrated(ik: IntegratedKG, patient_evidence_ids: set, store=None) -> list[str]:
    """판단층 간선의 정의역·치역, 출처·시간 속성, 다른 환자 혼입을 검사. 문제 목록(빈 목록 = 통과)."""
    probs = []
    types = {k: v[0] for k, v in ik.nodes.items()}
    kg = ik.base
    for o in kg.observations.values():
        if o.evidence.evidence_id not in patient_evidence_ids:
            probs.append(f"FOREIGN_OBSERVATION:{o.obs_id}")
    for s, p, d, at in ik.assessment_edges:
        if p in ASSESSMENT_PREDICATES:
            dom, rng, _m, _w = ASSESSMENT_PREDICATES[p]
            st = "Encounter" if s.startswith("encounter:") else types.get(s)
            if st not in dom:
                probs.append(f"DOMAIN:{p}:{s}")
            if "CONCEPT" in rng:
                if store is not None and d not in store.concepts:
                    probs.append(f"RANGE_CONCEPT:{p}:{d}")
            elif "KnowledgeAssertion" in rng:
                if store is not None and d not in store.assertions:
                    probs.append(f"RANGE_ASSERTION:{p}:{d}")
            elif types.get(d) not in rng:
                probs.append(f"RANGE:{p}:{d}")
            if s.startswith("assessment:") and not s.startswith(f"assessment:{kg.patient_id}:"):
                probs.append(f"FOREIGN_ASSESSMENT:{s}")
        elif p in REUSED_PREDICATES:
            if d not in kg.observations:
                probs.append(f"DANGLING_OBS:{d}")
        else:
            probs.append(f"UNKNOWN_PREDICATE:{p}")
        for k in ("meaning", "source", "time", "patient_applicable", "module_version"):
            if k not in at:
                probs.append(f"MISSING_ATTR:{k}:{p}:{s}")
    return probs

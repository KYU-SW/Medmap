"""환자별 임상 KG 생성기(산출물 9) + 01B M3 입력 어댑터 + graph_engine EvidenceRecord 어댑터.

일반 온톨로지(OntologyStore)와 분리된 '환자 인스턴스 층'. 별도 저장 시스템을 만들지 않는다:
환자 근거의 원본은 contract.ClinicalEvidence 목록(02A 산출)이고, PatientKG 는 그 위의 시점 고정 '뷰'다(재생성 가능, 결정론).
엔진 연결은 기존 graph_engine.PatientRecord·EvidenceRecord(재사용)와 01A AsOfInput/AsOfItem(재사용)로 변환한다.

알고리즘(build_patient_kg)
  입력  : store, patient_id, encounter_id, as_of(tz-aware), evidences[ClinicalEvidence], hypotheses[HypothesisInput], measurements[MeasurementInput]
  자료  : nodes(dict id→PNode), edges(list PEdge), observations(dict evidence_id→ObsView), excluded(list), dup_groups, conflicts
  단계  : 1 evidence_id 정렬(입력 순서 무관·결정론) 2 시간 관문: AVAILABLE_AS_OF + available_at 존재 + available_at ≤ as_of + documented_at ≤ as_of
             만 포함, 나머지는 원본 그대로 excluded(사유: NOT_AVAILABLE_AS_OF/TIME_UNCERTAIN/RETROSPECTIVE_ONLY/AVAILABLE_AT_MISSING/
             AVAILABLE_AFTER_AS_OF/DOCUMENTED_AFTER_AS_OF) 3 매핑 결정(codes.evidence_mapping_decision) — 관측 노드는 매핑 실패여도 보존
          4 INSTANCE_OF·OBSERVED_AT·AVAILABLE_AT·SUPPORTED_BY_SOURCE 간선 5 후조합 유도(좌우 수식어: 개념 attrs 규칙, DERIVED_FROM)
          6 중복 후보 묶음(같은 개념·단언·좌우, 다른 원 문서) — 병합하지 않고 POSSIBLE_DUPLICATE 표시, 독립 근거 수는 묶음 단위
          7 모순(같은 개념 PRESENT·ABSENT 동시) 표시 8 계층 유도: PRESENT 관측의 IS_A 상위 개념만(하위 유도 금지), HIERARCHY_DERIVED 로 구분
          9 가설 노드(ClinicalHypothesis, 잠정) / 확진 노드(ConfirmedDiagnosis: 시점 이전 이용 가능 + provenance.diagnosis_status=CONFIRMED 일 때만)
  복잡도: 근거 n, 계층 깊이 d → O(n log n + n·d) 시간, O(n·d) 공간
  실패  : PHYSICIAN_RECORDED 가설에 시점 이전 근거가 없으면 PatientKGError. 시간 필드 tz 없음은 계약이 먼저 거부
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .codes import evidence_mapping_decision
from .store import OntologyStore

EXP = Path(__file__).resolve().parents[2]
for _d in ("exp_do02_common", "exp_do01b_coexistence", "exp_do01_overshadowing", "exp01b_graph_engine"):
    if str(EXP / _d) not in sys.path:
        sys.path.insert(0, str(EXP / _d))
sys.dont_write_bytecode = True
from contract import AssertionStatus, ClinicalEvidence, TimeAvailability  # noqa: E402,F401

HYP_ORIGINS = ("PHYSICIAN_RECORDED", "EXPERIMENTAL_ASSIGNED", "AUDIT_CANDIDATE")
CURRENT_FINDING_TYPES = ("Symptom", "Sign", "Phenotype", "ClinicalFinding", "TestResult", "PhysiologicalMeasurement")
HISTORY_TYPES = ("MedicalHistory", "RiskFactor", "Demographic", "Disease", "DiseaseSubtype", "ApplicabilityCondition", "Exposure",
                 "LifestyleFactor", "FamilyHistory")


class PatientKGError(ValueError):
    pass


@dataclass(frozen=True)
class HypothesisInput:
    hypothesis_id: str
    concept_id: str
    origin: str                          # PHYSICIAN_RECORDED / EXPERIMENTAL_ASSIGNED / AUDIT_CANDIDATE
    source_evidence_id: str | None = None

    def __post_init__(self):
        if self.origin not in HYP_ORIGINS:
            raise PatientKGError(f"가설 출처 {self.origin}")
        if self.origin == "PHYSICIAN_RECORDED" and not self.source_evidence_id:
            raise PatientKGError("PHYSICIAN_RECORDED 가설은 근거 기록 id 필요 — 의사 판단을 만들어내지 않음")


@dataclass(frozen=True)
class MeasurementInput:
    """02B 내부 합성 전용(계약에 값·단위 필드가 없음 → CONTRACT_CHANGES.md 제안). 실제 데이터 경로 없음."""
    measurement_id: str
    evidence_id: str                     # 이 측정을 담은 ClinicalEvidence(검사 개념)
    test_concept_id: str
    status: str                          # RESULTED / NOT_PERFORMED / PENDING
    value: float | None = None
    unit_concept_id: str | None = None
    method: str | None = None            # 예: LOINC 코드(방법이 다르면 직접 비교 금지)
    reference_range_id: str | None = None
    interpretation: str | None = None    # 원천 정의 범주(NORMAL/LOW/HIGH/ABNORMAL) — 없으면 None
    patient_population: str | None = None


@dataclass(frozen=True)
class PNode:
    node_id: str
    node_type: str
    attrs: tuple = ()

    def attr(self, k, d=None):
        return dict(self.attrs).get(k, d)


@dataclass(frozen=True)
class PEdge:
    src: str
    predicate: str
    dst: str
    attrs: tuple = ()


@dataclass
class ObsView:
    obs_id: str
    evidence: ClinicalEvidence
    concept_id: str | None               # 온톨로지 개념(매핑 성공 시)
    usable: bool                         # 추론 사용 가능(매핑·단언 상태 기준)
    mapping_reason: str
    derived_from: str | None = None      # 후조합 유도 관측이면 원 관측 id


@dataclass
class PatientKG:
    patient_id: str
    encounter_id: str
    as_of: datetime
    ontology_version: str
    nodes: dict = field(default_factory=dict)
    edges: list = field(default_factory=list)
    observations: dict = field(default_factory=dict)
    excluded: list = field(default_factory=list)          # (evidence_id, reason, ClinicalEvidence 원본)
    dup_groups: list = field(default_factory=list)        # [(key, (obs_id, ...))] 2건 이상만
    conflicts: list = field(default_factory=list)         # [(concept_id, (obs_ids...))]
    hierarchy_derived: list = field(default_factory=list)  # [(obs_id, ancestor_concept_id, assertion_ids)]
    hypotheses: list = field(default_factory=list)
    confirmed: list = field(default_factory=list)
    measurements: list = field(default_factory=list)

    def add_node(self, n: PNode):
        self.nodes.setdefault(n.node_id, n)

    def add_edge(self, e: PEdge):
        self.edges.append(e)

    def independent_present_groups(self) -> list:
        """PRESENT·추론 사용 가능 관측을 (개념, 좌우) 묶음으로 센다 — 같은 소견 여러 문서 = 1(독립 근거 수 증가 금지)."""
        keys = {}
        for o in self.observations.values():
            if o.usable and o.evidence.assertion_status is AssertionStatus.PRESENT and o.concept_id:
                keys.setdefault((o.concept_id, o.evidence.laterality), []).append(o.obs_id)
        return sorted((k, tuple(sorted(v))) for k, v in keys.items())


def _excl_reason(ev: ClinicalEvidence, as_of: datetime) -> str | None:
    ta = ev.time_availability
    if ta is not TimeAvailability.AVAILABLE_AS_OF:
        return ta.value
    if ev.available_at is None:
        return "AVAILABLE_AT_MISSING"
    if ev.available_at > as_of:
        return "AVAILABLE_AFTER_AS_OF"
    if ev.documented_at is not None and ev.documented_at > as_of:
        return "DOCUMENTED_AFTER_AS_OF"
    return None


def _ancestors(store: OntologyStore, cid: str) -> list[tuple[str, tuple]]:
    """IS_A 상위 개념 전부(BFS, ACTIVE 단언만). 반환: (상위 개념, 경로 단언 id 들)."""
    out, seen, frontier = [], {cid}, [(cid, ())]
    while frontier:
        nxt = []
        for c, path in frontier:
            for p, aid in store.parents.get(c, ()):
                if store.assertions[aid].permitted_use != "ACTIVE_FOR_REASONING" or p in seen:
                    continue
                seen.add(p)
                out.append((p, path + (aid,)))
                nxt.append((p, path + (aid,)))
        frontier = nxt
    return out


def build_patient_kg(store: OntologyStore, patient_id: str, encounter_id: str, as_of: datetime, evidences,
                     hypotheses=(), measurements=()) -> PatientKG:
    if as_of.tzinfo is None:
        raise PatientKGError("as_of 는 timezone-aware")
    kg = PatientKG(patient_id, encounter_id, as_of, store.version_hash()[:16])
    pid, enc = f"patient:{patient_id}", f"encounter:{encounter_id}"
    kg.add_node(PNode(pid, "Patient"))
    kg.add_node(PNode(enc, "Encounter", (("as_of", as_of.isoformat()),)))
    kg.add_edge(PEdge(pid, "HAS_ENCOUNTER", enc))
    seen_ids = set()
    for ev in sorted(evidences, key=lambda e: e.evidence_id):
        if ev.evidence_id in seen_ids:
            raise PatientKGError(f"중복 evidence_id {ev.evidence_id}")
        seen_ids.add(ev.evidence_id)
        why = _excl_reason(ev, as_of)
        if why:
            kg.excluded.append((ev.evidence_id, why, ev))       # 원본 보존, 추론 제외
            continue
        dec = evidence_mapping_decision(store, ev)
        oid = f"obs:{ev.evidence_id}"
        kg.observations[oid] = ObsView(oid, ev, dec.concept_id, dec.usable_for_reasoning, dec.reason)
        kg.add_node(PNode(oid, "ClinicalObservation", (("assertion", ev.assertion_status.value), ("laterality", ev.laterality),
                                                        ("temporality", ev.temporality), ("experiencer", ev.experiencer))))
        kg.add_edge(PEdge(enc, "HAS_OBSERVATION", oid))
        kg.add_edge(PEdge(oid, "INSTANCE_OF", dec.concept_id or ev.concept_id, (("mapping", dec.reason),)))
        kg.add_edge(PEdge(oid, "OBSERVED_AT", str(ev.observed_at.isoformat() if ev.observed_at else None)))
        kg.add_edge(PEdge(oid, "AVAILABLE_AT", ev.available_at.isoformat()))
        src = f"source:{ev.source_id}"
        kg.add_node(PNode(src, "SourceDocument", (("source_type", ev.source_type),)))
        kg.add_edge(PEdge(oid, "SUPPORTED_BY_SOURCE", src))
    # 5 후조합 유도(개념 attrs 규칙: postcoord_focus_concepts × postcoord_laterality_values)
    rules = [(c.concept_id, set(c.attr("postcoord_focus_concepts") or ()), set(c.attr("postcoord_laterality_values") or ()))
             for c in store.concepts.values() if c.attr("postcoord_focus_concepts")]
    for o in list(kg.observations.values()):
        for target, focus, lats in rules:
            if o.concept_id in focus and o.evidence.laterality in lats and o.usable:
                did = f"{o.obs_id}#postcoord:{target}"
                kg.observations[did] = ObsView(did, o.evidence, target, True, f"POSTCOORDINATED:{o.evidence.laterality}", o.obs_id)
                kg.add_node(PNode(did, "ClinicalObservation", (("assertion", o.evidence.assertion_status.value), ("derived", True))))
                kg.add_edge(PEdge(did, "INSTANCE_OF", target))
                kg.add_edge(PEdge(did, "DERIVED_FROM", o.obs_id))
    # 6 중복 후보 묶음
    groups: dict = {}
    for o in kg.observations.values():
        if o.derived_from:
            continue
        key = (o.concept_id or o.evidence.concept_id, o.evidence.assertion_status.value, o.evidence.laterality)
        groups.setdefault(key, []).append(o.obs_id)
    for key, ids in sorted(groups.items(), key=lambda kv: str(kv[0])):
        srcs = {kg.observations[i].evidence.source_id for i in ids}
        if len(ids) > 1:
            kg.dup_groups.append((key, tuple(sorted(ids)), "SAME_SOURCE" if len(srcs) == 1 else "POSSIBLE_DUPLICATE_DIFFERENT_SOURCES"))
    # 7 모순
    by_c: dict = {}
    for o in kg.observations.values():
        if o.usable and o.concept_id:
            by_c.setdefault((o.concept_id, o.evidence.laterality), {}).setdefault(o.evidence.assertion_status.value, []).append(o.obs_id)
    for (cid, lat), st in sorted(by_c.items(), key=lambda kv: str(kv[0])):
        if "PRESENT" in st and "ABSENT" in st:
            kg.conflicts.append((cid, tuple(sorted(st["PRESENT"] + st["ABSENT"]))))
    # 8 계층 유도(상위만)
    for o in sorted(kg.observations.values(), key=lambda x: x.obs_id):
        if o.usable and o.concept_id and o.evidence.assertion_status is AssertionStatus.PRESENT:
            for anc, path in _ancestors(store, o.concept_id):
                kg.hierarchy_derived.append((o.obs_id, anc, path))
    # 9 가설·확진
    avail_ids = {o.evidence.evidence_id for o in kg.observations.values()}
    for h in sorted(hypotheses, key=lambda x: x.hypothesis_id):
        if h.concept_id not in store.concepts:
            raise PatientKGError(f"가설 개념 없음 {h.concept_id}")
        if h.origin == "PHYSICIAN_RECORDED" and h.source_evidence_id not in avail_ids:
            raise PatientKGError(f"PHYSICIAN_RECORDED 가설 {h.hypothesis_id} 의 근거가 시점 이전 이용 가능 근거가 아님")
        hid = f"hypothesis:{h.hypothesis_id}"
        kg.add_node(PNode(hid, "ClinicalHypothesis", (("concept", h.concept_id), ("origin", h.origin), ("status", "PROVISIONAL"))))
        kg.add_edge(PEdge(enc, "HAS_HYPOTHESIS", hid))
        kg.add_edge(PEdge(hid, "INSTANCE_OF", h.concept_id))
        kg.hypotheses.append(h)
    for o in kg.observations.values():
        ev = o.evidence
        if (o.usable and ev.concept_type in ("Disease", "DiseaseSubtype", "ConfirmedDiagnosis")
                and ev.assertion_status is AssertionStatus.PRESENT and (ev.provenance or {}).get("diagnosis_status") == "CONFIRMED"):
            did = f"diagnosis:{ev.evidence_id}"
            kg.add_node(PNode(did, "ConfirmedDiagnosis", (("concept", o.concept_id), ("explains_all_findings", False))))
            kg.add_edge(PEdge(enc, "HAS_CONFIRMED_DIAGNOSIS", did))
            kg.add_edge(PEdge(did, "DERIVED_FROM", o.obs_id))
            kg.confirmed.append((did, o.concept_id, o.obs_id))
    for m in sorted(measurements, key=lambda x: x.measurement_id):
        if f"obs:{m.evidence_id}" not in kg.observations:
            kg.excluded.append((m.evidence_id, "MEASUREMENT_EVIDENCE_NOT_AVAILABLE", m))
            continue
        kg.measurements.append(m)
        mid = f"measurement:{m.measurement_id}"
        kg.add_node(PNode(mid, "ClinicalObservation", (("status", m.status), ("value", m.value), ("unit", m.unit_concept_id),
                                                       ("method", m.method), ("interpretation", m.interpretation))))
        kg.add_edge(PEdge(mid, "DERIVED_FROM", f"obs:{m.evidence_id}"))
        kg.add_edge(PEdge(mid, "INSTANCE_OF", m.test_concept_id))
    return kg


# ── 01B M3 입력 어댑터 ──────────────────────────────────────────────────────────────────────
_STATE = {"PRESENT": "CONFIRMED_POSITIVE", "ABSENT": "CONFIRMED_NEGATIVE", "UNCERTAIN": "INDETERMINATE", "NOT_EVALUABLE": "INDETERMINATE",
          "NOT_MENTIONED": "NO_RECORD"}


@dataclass
class M3Inputs:
    asof: object                       # asof_adapter.AsOfInput
    chronic: object                    # coexistence_audit.ChronicContext
    extra_items: dict
    unused: list                       # [(obs_id, reason)] — M3 가 쓰지 못한 환자 정보(Q14)
    item_sources: dict                 # legacy → [obs_id] (중복 후보 추적)


def _legacy_and_state(store: OntologyStore, o: ObsView) -> tuple[str | None, str | None, str]:
    from .m3m4_adapter import legacy_of
    ev, c = o.evidence, store.concepts.get(o.concept_id) if o.concept_id else None
    if not o.usable or c is None:
        return None, None, f"NOT_USABLE:{o.mapping_reason}"
    leg = legacy_of(store, c.concept_id)
    if not leg:
        return None, None, "NO_M3_INPUT_CONCEPT"
    st = ev.assertion_status.value
    if ev.experiencer not in (None, "PATIENT"):
        return None, None, f"NOT_PATIENT:{ev.experiencer}"
    if st in ("NOT_PATIENT", "CONDITIONAL"):
        return None, None, f"ASSERTION_{st}"
    if st == "HISTORICAL" or ev.temporality == "PAST":
        if c.concept_type in HISTORY_TYPES:
            return leg, "CONFIRMED_POSITIVE" if st in ("HISTORICAL", "PRESENT") else _STATE.get(st), "HISTORY_ITEM"
        return None, None, "HISTORICAL_NOT_CURRENT_FINDING"
    if c.concept_type == "TestResult":
        pol = c.attr("polarity")
        if st == "PRESENT" and pol in ("POSITIVE", "NEGATIVE"):
            return leg, "CONFIRMED_POSITIVE" if pol == "POSITIVE" else "CONFIRMED_NEGATIVE", "TEST_RESULT_CATEGORY"
        return leg, "INDETERMINATE", "TEST_RESULT_UNCLEAR"
    return leg, _STATE[st], "OK"


def to_m3_inputs(store: OntologyStore, kg: PatientKG, chronic_disease: str = "MM:COPD",
                 present_state: str = "MM:COPD_PRESENT", exac_state: str = "MM:COPD_EXACERBATION") -> M3Inputs:
    import asof_adapter as A
    import coexistence_audit as M3
    base = A.build_asof(kg.patient_id, [], kg.as_of, ())
    items, extra, unused, srcs = dict(base.items), {}, [], {}
    cand: dict = {}
    present_ev = None
    for o in sorted(kg.observations.values(), key=lambda x: x.obs_id):
        if o.concept_id in (chronic_disease, present_state) and o.usable and o.evidence.assertion_status in (
                AssertionStatus.PRESENT, AssertionStatus.HISTORICAL):
            present_ev = present_ev or o.evidence.evidence_id
            continue
        leg, st, why = _legacy_and_state(store, o)
        if leg is None:
            unused.append((o.obs_id, why))
            continue
        if A.CONCEPTS.get(leg, {}).get("reference"):
            unused.append((o.obs_id, "REFERENCE_STANDARD_NOT_MODEL_INPUT"))
            continue
        cand.setdefault(leg, []).append((o, st))
    for leg, lst in sorted(cand.items()):
        states = {st for _o, st in lst}
        o0 = sorted((o for o, _s in lst), key=lambda o: (o.evidence.available_at, o.obs_id))[0]
        st = states.pop() if len(states) == 1 else "INDETERMINATE"      # 모순 기록 → 판정 불가(조용히 한쪽 선택 금지)
        srcs[leg] = [o.obs_id for o, _s in lst]
        it = A.AsOfItem(leg, st, None, None, None, None, o0.evidence.observed_at, o0.evidence.available_at, o0.evidence.evidence_id,
                        f"{kg.patient_id}:{leg}:{o0.evidence.source_id}",
                        (("MERGED_POSSIBLE_DUPLICATES:" + "|".join(srcs[leg])),) if len(lst) > 1 else ())
        if leg in A.CONCEPTS:
            items[leg] = it
        else:
            extra[leg] = it
    exac = next((h for h in kg.hypotheses if h.concept_id == exac_state), None)
    origin = None if exac is None else ("EXPERIMENTAL_ASSIGNED" if exac.origin == "AUDIT_CANDIDATE" else exac.origin)
    chronic = M3.ChronicContext(present=present_ev is not None, present_evidence=present_ev,
                                exacerbation_origin=origin if present_ev else None,
                                exacerbation_source_event=exac.source_evidence_id if exac else None)
    asof = A.AsOfInput(base.case_key, base.as_of, items, base.hypotheses, dict(base.audit))
    return M3Inputs(asof, chronic, extra, unused, srcs)


def to_engine_patient_record(store: OntologyStore, kg: PatientKG):
    """graph_engine.PatientRecord(재사용)로 변환. node_id = 개념의 첫 EXACT 코드(HPO 우선) 또는 concept_id."""
    import graph_engine as GE
    st = {"PRESENT": GE.Status.POSITIVE, "ABSENT": GE.Status.NEGATIVE, "UNCERTAIN": GE.Status.UNCERTAIN,
          "NOT_MENTIONED": GE.Status.NOT_RECORDED, "NOT_EVALUABLE": GE.Status.UNCERTAIN}
    pr = GE.PatientRecord(kg.patient_id)
    for o in sorted(kg.observations.values(), key=lambda x: x.obs_id):
        ev = o.evidence
        if not o.usable or ev.assertion_status.value not in st or o.derived_from:
            continue
        c = store.concepts[o.concept_id]
        nid = next((m.code for m in c.codes if m.system == "HPO" and m.match == "EXACT_MATCH"), c.concept_id)
        t = ev.available_at.timestamp()
        pr.add(GE.EvidenceRecord(nid, st[ev.assertion_status.value], ev.source_id, (ev.observed_at or ev.available_at).timestamp(), t,
                                 ev.source_type, evidence_id=ev.evidence_id))
    return pr

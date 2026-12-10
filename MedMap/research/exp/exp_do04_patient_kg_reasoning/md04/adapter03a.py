"""03A(01B 46관계 → 02B 단언 → 03A 모듈) 지식과 02B PatientKG 를 md04 일반 형식으로 옮기는 어댑터(원본 무수정, 읽기 전용).

지식 변환(03A engine._role 과 같은 역할 판정 재사용 — 관계 id 하드코딩 없음):
  DISCRIMINATING_FOR_REVIEW f→D   : premises (f,)  conditions req → cue:D   (경고 단위)
  SUPPORTS_HYPOTHESIS               : → sup:D
  WEAKENS_HYPOTHESIS                : → weak:D(적용 조건 필수 — 구조화 조건 없으면 'UNSTRUCTURED_APPLICABILITY' 조건으로 보류)
  SHARED_NONSPECIFIC / NOT_INFORMATIVE_FOR : → nonspec:D / noinfo:D (판정 미사용)
  HAS_RISK_FACTOR D→f               : → risk:D(맥락)
  CAN_EXPLAIN S→f                   : premises (f,) conditions (state:S,) → expl:D:f
  COEXISTENCE_PLAUSIBLE / HAS_APPLICABILITY_CONDITION : CONTEXT(지식 맥락, 환자 사실 아님)
  MUST_NOT_MAP_TO                   : PROHIBITED(매핑 금지)
  진단 기록: STRICT dx:<t> → rec:D (t ∈ {D} ∪ 상태들; 하위 질병은 02B 계층 유도로 dx:D 가 생김)
  상태 활성(모듈 state_activation 데이터): DIAGNOSIS_RECORD dx:D → state:S / STATE_OBSERVATION dx:S → state:S / HYPOTHESIS hyp:S → state:S
지식 상태: permitted_use ACTIVE_FOR_REASONING → ACTIVE, PROHIBITED_FOR_REASONING → PROHIBITED, 그 외 → REFERENCE_ONLY, 합성 스키마 → REFERENCE_ONLY.
환자 변환: 관측(usable·환자 경험) → Event. 질병 유형 개념은 'dx:' 접두, 가설은 'hyp:' 접두(사실과 가설 분리), 계층 유도 상위 개념도 사건으로(derived 표시).
  검사 측정 NOT_PERFORMED·PENDING → 그 검사의 결과 개념들에 같은 상태 사건(03A PatientIndex 의 사유 규칙과 같다).
"""
from __future__ import annotations

from . import _paths  # noqa: F401
from .model import Module, Rule
from .patient import Event, PatientRecord

from md03a.engine import DISEASE_TYPES, _role  # noqa: E402
from md03a.core import (ROLE_DISCRIMINATING, ROLE_EXPLAINED, ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE, ROLE_RISK,  # noqa: E402
                        ROLE_SUPPORTS, ROLE_WEAKENS)
from ontology.patient_kg import HISTORY_TYPES  # noqa: E402

PREFIX = {ROLE_DISCRIMINATING: "cue", ROLE_SUPPORTS: "sup", ROLE_WEAKENS: "weak", ROLE_NONSPECIFIC: "nonspec",
          ROLE_NOT_INFORMATIVE: "noinfo", ROLE_RISK: "risk"}


def _kstatus(a) -> str:
    if a.is_synthetic:
        return "REFERENCE_ONLY"
    return {"ACTIVE_FOR_REASONING": "ACTIVE", "PROHIBITED_FOR_REASONING": "PROHIBITED"}.get(a.permitted_use, "REFERENCE_ONLY")


def _src(a) -> tuple:
    refs = [(r.source_id, r.location) for r in a.source_refs] or [(a.source_id, a.source_location)]
    return (("assertion_id", a.assertion_id), ("certainty", str(a.certainty)), ("refs", repr(refs)))


def module_from_03a(store, mi) -> Module:
    m = mi.module
    D = m.disease_concept
    states = sorted({a.object_id for a in store.out(D, "HAS_STATE")})
    targets = {D} | set(states)
    rules: list[Rule] = []
    mid = m.module_id
    for t in sorted(targets):
        rules.append(Rule(f"{mid}:REC:{t}", mid, "STRICT", premises=(f"dx:{t}",), conclusion=f"rec:{D}", origin="DIAGNOSIS_RECORD",
                          source=(("basis", "03A engine 진단 기록 규칙"),)))
    for s, (kinds, basis) in sorted(m.activation().items()):
        for k in kinds:
            p = {"DIAGNOSIS_RECORD": f"dx:{D}", "STATE_OBSERVATION": f"dx:{s}", "HYPOTHESIS": f"hyp:{s}"}[k]
            rules.append(Rule(f"{mid}:STATE:{s}:{k}", mid, "STRICT", premises=(p,), conclusion=f"state:{s}", origin=f"STATE_ACTIVATION:{k}",
                              source=(("basis", basis),)))
    seen_ctx = set()
    for a in mi.assertions:
        role, f = _role(a, targets)
        st = _kstatus(a)
        rid = f"{mid}:{a.assertion_id}"
        req = tuple(a.required_conditions)
        if role is None:
            if a.predicate == "COEXISTENCE_PLAUSIBLE" and (a.subject_id in targets or a.object_id in targets):
                if a.relation_id in seen_ctx:
                    continue
                seen_ctx.add(a.relation_id)
                rules.append(Rule(rid, mid, "CONTEXT", conclusion=f"coexist:{a.subject_id}|{a.object_id}", status=st, origin=a.relation_id,
                                  source=_src(a)))
            elif a.predicate == "MUST_NOT_MAP_TO":
                rules.append(Rule(rid, mid, "DEFEASIBLE", premises=(a.subject_id,), conclusion=a.object_id, status="PROHIBITED",
                                  origin=a.relation_id, source=_src(a)))
            elif a.predicate == "HAS_APPLICABILITY_CONDITION":
                rules.append(Rule(rid, mid, "CONTEXT", conclusion=f"testcond:{a.subject_id}:{a.object_id}", status=st, origin=a.relation_id,
                                  source=_src(a)))
            continue
        if role == ROLE_EXPLAINED:
            conds = req + ((f"state:{a.subject_id}",) if a.subject_id in states else ())
            rules.append(Rule(rid, mid, "DEFEASIBLE", premises=(f,), conditions=conds, conclusion=f"expl:{D}:{f}", status=st,
                              origin=a.relation_id, source=_src(a)))
            continue
        if role == ROLE_WEAKENS and not req:
            req = ("UNSTRUCTURED_APPLICABILITY",)
        rules.append(Rule(rid, mid, "DEFEASIBLE", premises=(f,), conditions=req, conclusion=f"{PREFIX[role]}:{D}", status=st,
                          origin=a.relation_id, source=_src(a), alert=role in (ROLE_DISCRIMINATING, ROLE_SUPPORTS, ROLE_WEAKENS)))
    return Module(module_id=mid, version=m.version, disease_concept=D, rules=rules, scope=m.description,
                  meta={"knowledge_hash_03a": mi.khash, "origin": "03A module + 02B store"})


_STATUS = {"PRESENT": "PRESENT", "ABSENT": "ABSENT", "UNCERTAIN": "UNCERTAIN", "NOT_MENTIONED": "NOT_RECORDED", "HISTORICAL": "PRESENT"}
_HYP = {"EXPERIMENTAL_ASSIGNED": "EXPERIMENTAL", "PHYSICIAN_RECORDED": "PHYSICIAN"}


def record_from_kg(store, kg) -> PatientRecord:
    evs: list[Event] = []
    pid = kg.patient_id
    for o in sorted(kg.observations.values(), key=lambda x: x.obs_id):
        if not o.usable or not o.concept_id:
            continue
        e = o.evidence
        if e.experiencer not in (None, "PATIENT") or e.assertion_status.value in ("NOT_PATIENT", "CONDITIONAL", "NOT_EVALUABLE"):
            continue
        c = store.concepts.get(o.concept_id)
        ctype = c.concept_type if c else e.concept_type
        st = _STATUS.get(e.assertion_status.value)
        if st is None:
            continue
        hist = e.assertion_status.value == "HISTORICAL" or e.temporality == "PAST"
        is_dx = ctype in DISEASE_TYPES or e.concept_type in DISEASE_TYPES
        if is_dx:
            if o.derived_from:
                continue
            kind, concept, temp = "DIAGNOSIS", f"dx:{o.concept_id}", "CURRENT"
        elif ctype in HISTORY_TYPES:
            kind, concept, temp = "HISTORY", o.concept_id, "CURRENT"
        else:
            kind, concept, temp = "FINDING", o.concept_id, "HISTORICAL" if hist else "CURRENT"
        evs.append(Event(o.obs_id, pid, concept, st, kind=kind, temporality=temp, observed_at=e.observed_at, available_at=e.available_at,
                         source_doc=e.source_id, provenance=(("derived_from", o.derived_from or ""), ("mapping", o.mapping_reason))))
    obs_present = {o for o, ob in kg.observations.items()}
    for obs_id, anc, _path in kg.hierarchy_derived:
        o = kg.observations[obs_id]
        e = o.evidence
        if obs_id not in obs_present or not o.usable or e.assertion_status.value not in ("PRESENT", "HISTORICAL"):
            continue
        c = store.concepts.get(o.concept_id)
        ctype = c.concept_type if c else e.concept_type
        is_dx = ctype in DISEASE_TYPES or e.concept_type in DISEASE_TYPES
        hist = e.assertion_status.value == "HISTORICAL" or e.temporality == "PAST"
        if not is_dx and ctype not in HISTORY_TYPES and hist:
            continue
        evs.append(Event(f"{obs_id}^{anc}", pid, f"dx:{anc}" if is_dx else anc, "PRESENT", kind="DIAGNOSIS" if is_dx else "FINDING",
                         observed_at=e.observed_at, available_at=e.available_at, source_doc=e.source_id,
                         provenance=(("hierarchy_derived_from", obs_id),)))
    for h in kg.hypotheses:
        org = _HYP.get(h.origin)
        if org:
            evs.append(Event(f"HYP:{h.hypothesis_id}", pid, f"hyp:{h.concept_id}", "PRESENT", kind="HYPOTHESIS", hyp_origin=org))
    for m in kg.measurements:
        if m.status in ("NOT_PERFORMED", "PENDING"):
            for a in store.out(m.test_concept_id, "HAS_RESULT"):
                evs.append(Event(f"MEAS:{m.measurement_id}:{a.object_id}", pid, a.object_id, m.status, kind="LAB",
                                 method=m.method, provenance=(("measurement", m.measurement_id),)))
    return PatientRecord(pid, kg.as_of, tuple(evs))

"""공통 질병 CDSS 엔진: 질병 모듈(데이터) 1개 × 환자 KG(02B PatientKG, 시점 고정) → DiseaseAssessment(§6).

엔진은 질병·관계 id 를 모른다. 규칙의 역할은 02B 스키마의 술어 선언(reasoning_use)과 '대상이 이 모듈 질병(또는 그 상태)인가'로만 정한다.
새 의학 규칙·임계값·확률 없음. 확인 수준: 연구용 구조 검증, 임상 성능 주장 없음.

알고리즘(evaluate)
  입력  : store(02B), ModuleIndex(모듈 + 선택 단언), kg(PatientKG)
  1 환자 상태 색인: 사용 가능 관측(매핑 EXACT·시점 이전)만. 개념별 PRESENT/ABSENT/CONFLICT/UNKNOWN(사유: NOT_IN_RECORD·NOT_MENTIONED·
    UNCERTAIN·NOT_PERFORMED·PENDING). 과거(HISTORICAL/PAST)는 과거력 유형만 PRESENT, 현재 소견 유형은 HISTORICAL_NOT_CURRENT(미사용).
    계층 유도(02B hierarchy_derived)는 상위 개념만 PRESENT(하위 유도 금지).
  2 상태 활성: 모듈 state_activation(데이터) — DIAGNOSIS_RECORD / STATE_OBSERVATION / HYPOTHESIS
  3 규칙 평가(단언마다): 사용 허용(ACTIVE·비합성)만 판정. 역할 = reasoning_use × 방향. 적용 조건(required_conditions) 모두 PRESENT 일 때만 사용.
  4 진단 기록(질병 개념·하위 개념·상태 개념, PRESENT/HISTORICAL) → DIAGNOSIS_RECORD 근거
  5 근거 묶음(evidence_fusion) → 상태 결정(core.py 정의): CONFLICT > SUPPORTED > (EXCLUDED: 선언된 검증 배제 규칙만) > WEAKENED >
    UNKNOWN(판정 지식 없음 → executable=False) > NOT_APPLICABLE(판정 규칙 전부 적용 전제 미충족) > UNKNOWN
  복잡도: 단언 m, 관측 n → O(m·k + n·d)(k = 개념당 관측 수, d = 계층 깊이)
"""
from __future__ import annotations

from . import _paths  # noqa: F401
from .core import (ROLE_DISCRIMINATING, ROLE_EXPLAINED, ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE, ROLE_RECORD, ROLE_RISK, ROLE_SUPPORTS,
                   ROLE_WEAKENS, STATUS_ROLES, DiseaseAssessment, EvidenceItem, RuleRecord)
from .evidence_fusion import group_items
from ontology.schema import PREDICATES  # noqa: E402  (02B 술어 선언 — 읽기 전용)
from ontology.patient_kg import HISTORY_TYPES  # noqa: E402

DISEASE_TYPES = ("Disease", "DiseaseSubtype", "DiseaseState", "ConfirmedDiagnosis")
DECISION_ROLES = (ROLE_DISCRIMINATING, ROLE_SUPPORTS, ROLE_WEAKENS, ROLE_EXPLAINED)
POWER = {ROLE_DISCRIMINATING: "검토 단서(출처 서술상 약~중간, 확진·배제 기준 아님)", ROLE_SUPPORTS: "지지 관계(확진 아님)",
         ROLE_WEAKENS: "약화 관계(배제 확정 아님, 적용 조건 필수)", ROLE_NONSPECIFIC: "구별력 없음(공유 비특이)",
         ROLE_NOT_INFORMATIVE: "방향 없음(비정보)", ROLE_RISK: "위험요인 맥락(판정 미사용)", ROLE_EXPLAINED: "설명 범위(유일 원인 아님)"}


# ── 1 환자 상태 색인 ──────────────────────────────────────────────────────────────────────
class PatientIndex:
    def __init__(self, store, kg):
        self.kg, self.store = kg, store
        self.status: dict = {}          # concept → set(PRESENT/ABSENT/UNCERTAIN/NOT_MENTIONED/HISTORICAL_NOT_CURRENT)
        self.obs: dict = {}             # concept → [(obs_id, note)] PRESENT 관측
        self.obs_absent: dict = {}
        for o in sorted(kg.observations.values(), key=lambda x: x.obs_id):
            if not o.usable or not o.concept_id:
                continue
            ev, c = o.evidence, store.concepts.get(o.concept_id)
            if ev.experiencer not in (None, "PATIENT") or ev.assertion_status.value in ("NOT_PATIENT", "CONDITIONAL", "NOT_EVALUABLE"):
                continue
            st = ev.assertion_status.value
            ctype = c.concept_type if c else ev.concept_type
            if st == "HISTORICAL" or ev.temporality == "PAST":
                st = "PRESENT" if (ctype in HISTORY_TYPES and st in ("HISTORICAL", "PRESENT")) else "HISTORICAL_NOT_CURRENT"
            self.status.setdefault(o.concept_id, set()).add(st)
            if st == "PRESENT":
                self.obs.setdefault(o.concept_id, []).append((o.obs_id, "DERIVED:" + o.mapping_reason if o.derived_from else ""))
            elif st == "ABSENT":
                self.obs_absent.setdefault(o.concept_id, []).append(o.obs_id)
        for obs_id, anc, path in kg.hierarchy_derived:            # 상위 개념만(02B: 하위 유도 금지)
            o = kg.observations[obs_id]
            if obs_id in [x for x, _n in self.obs.get(o.concept_id, [])]:
                self.status.setdefault(anc, set()).add("PRESENT")
                self.obs.setdefault(anc, []).append((obs_id, "HIERARCHY_DERIVED:" + "|".join(path)))
        self.meas = {}                                            # 검사 개념 → 측정 상태들
        for m in kg.measurements:
            self.meas.setdefault(m.test_concept_id, set()).add(m.status)

    def state(self, cid: str) -> tuple[str, str]:
        st = self.status.get(cid, set()) - {"HISTORICAL_NOT_CURRENT"}
        if "PRESENT" in st and "ABSENT" in st:
            return "CONFLICT", "PRESENT_AND_ABSENT_RECORDED"
        if "PRESENT" in st:
            return "PRESENT", ""
        if "ABSENT" in st:
            return "ABSENT", ""
        why = "|".join(sorted(st)) if st else ("HISTORICAL_NOT_CURRENT" if cid in self.status else "NOT_IN_RECORD")
        tests = [a.subject_id for a in self.store.inc(cid, "HAS_RESULT")]
        ms = set().union(*[self.meas.get(t, set()) for t in tests]) if tests else set()
        if "NOT_PERFORMED" in ms:
            why = "TEST_NOT_PERFORMED"
        elif "PENDING" in ms:
            why = "TEST_RESULT_PENDING"
        return "UNKNOWN", why


def _items(pi: PatientIndex, cid: str, role: str, a, note_extra: str = "") -> list:
    out = []
    for obs_id, note in pi.obs.get(cid, []):
        ev = pi.kg.observations[obs_id].evidence
        out.append(EvidenceItem(obs_id, cid, ev.assertion_status.value, role, (a.assertion_id,) if a else (), (a.relation_id,) if a else (),
                                ev.source_id, ev.source_type, ev.observed_at.isoformat() if ev.observed_at else None,
                                ev.available_at.isoformat() if ev.available_at else None, None, (note + " " + note_extra).strip()))
    return out


def _role(a, targets: set) -> tuple[str | None, str | None]:
    """(역할, 소견 쪽 개념). 대상(모듈 질병·상태)과 무관한 단언은 (None, None)."""
    p = a.predicate
    if p == "DISCRIMINATING_FOR_REVIEW" and a.object_id in targets:
        return ROLE_DISCRIMINATING, a.subject_id
    if p == "SUPPORTS_HYPOTHESIS" and a.object_id in targets:
        return ROLE_SUPPORTS, a.subject_id
    if p == "WEAKENS_HYPOTHESIS" and a.object_id in targets:
        return ROLE_WEAKENS, a.subject_id
    if p == "SHARED_NONSPECIFIC" and a.object_id in targets:
        return ROLE_NONSPECIFIC, a.subject_id
    if p == "NOT_INFORMATIVE_FOR" and a.object_id in targets:
        return ROLE_NOT_INFORMATIVE, a.subject_id
    if p == "HAS_RISK_FACTOR" and a.subject_id in targets:
        return ROLE_RISK, a.object_id
    if p == "CAN_EXPLAIN" and a.subject_id in targets:
        return ROLE_EXPLAINED, a.object_id
    return None, None


def _srcref(a) -> dict:
    return {"assertion_id": a.assertion_id, "relation_id": a.relation_id, "permitted_use": a.permitted_use, "evidence_type": a.evidence_type,
            "certainty": a.certainty, "applicability": a.applicability_conditions,
            "refs": [(r.source_id, r.citation, r.location, r.verification) for r in a.source_refs] or [(a.source_id, "", a.source_location, "")]}


def evaluate(store, mi, kg, ablation_ignore_conditions: bool = False) -> DiseaseAssessment:
    """ablation_ignore_conditions=True 는 추가 실험 F 비교 전용(적용 조건을 무시하는 '순진한' 규칙 적용 — 정답 아님, 기본 False)."""
    m = mi.module
    D = m.disease_concept
    states = {a.object_id for a in store.out(D, "HAS_STATE")}
    targets = {D} | states
    pi = PatientIndex(store, kg)
    act = m.activation()

    # 4 진단 기록: 질병·상태 개념 또는 그 하위 개념(계층 유도로 D 가 상위에 있음)인 질병 유형 관측
    rec_items = []
    for o in sorted(kg.observations.values(), key=lambda x: x.obs_id):
        if not o.usable or not o.concept_id or o.derived_from:
            continue
        ev = o.evidence
        c = store.concepts.get(o.concept_id)
        if (c is None or c.concept_type not in DISEASE_TYPES) and ev.concept_type not in DISEASE_TYPES:
            continue
        if ev.assertion_status.value not in ("PRESENT", "HISTORICAL") or ev.experiencer not in (None, "PATIENT"):
            continue
        ancs = {anc for ob, anc, _p in kg.hierarchy_derived if ob == o.obs_id}
        if o.concept_id in targets or D in ancs:
            rec_items.append(EvidenceItem(o.obs_id, o.concept_id, ev.assertion_status.value, ROLE_RECORD, (), (), ev.source_id,
                                          ev.source_type, ev.observed_at.isoformat() if ev.observed_at else None,
                                          ev.available_at.isoformat() if ev.available_at else None, None,
                                          "diagnosis_status=" + str((ev.provenance or {}).get("diagnosis_status"))))
    # 2 상태 활성(모듈 데이터)
    active_states, state_basis = set(), {}
    hyp_states = {h.concept_id: h.origin for h in kg.hypotheses}
    for s, (kinds, basis) in act.items():
        why = []
        if "DIAGNOSIS_RECORD" in kinds and any(i.concept_id == D or i.concept_id not in states for i in rec_items):
            why.append("DIAGNOSIS_RECORD")
        if "STATE_OBSERVATION" in kinds and any(i.concept_id == s for i in rec_items):
            why.append("STATE_OBSERVATION")
        if "HYPOTHESIS" in kinds and s in hyp_states:
            why.append(f"HYPOTHESIS:{hyp_states[s]}")
        if why:
            active_states.add(s)
            state_basis[s] = (tuple(why), basis)

    sup, contra, unknown, trig, inactive, paths, srcs = [], [], [], [], [], [], []
    has_decision_knowledge, any_decision_active = False, False
    seen_ctx = set()
    for a in mi.assertions:
        role, f = _role(a, targets)
        spec = PREDICATES.get(a.predicate)
        use = spec.reasoning_use if spec else "?"
        if a.is_synthetic or a.permitted_use != "ACTIVE_FOR_REASONING":
            if role or a.predicate in ("MUST_NOT_MAP_TO", "COEXISTENCE_PLAUSIBLE"):
                inactive.append(RuleRecord(a.assertion_id, a.relation_id, a.predicate, use, "INACTIVE",
                                           "SYNTHETIC_SCHEMA_NOT_REASONING" if a.is_synthetic else f"PERMITTED_USE:{a.permitted_use}", f or "",
                                           tuple(a.required_conditions), (), a.permitted_use))
                srcs.append(_srcref(a))
            continue
        if role is None:
            if a.predicate == "COEXISTENCE_PLAUSIBLE" and (a.subject_id in targets or a.object_id in targets) and a.relation_id not in seen_ctx:
                seen_ctx.add(a.relation_id)
                trig.append(RuleRecord(a.assertion_id, a.relation_id, a.predicate, use, "KNOWLEDGE_CONTEXT",
                                       "공존·흉내 가능(지식 맥락, 환자 사실 아님)", a.subject_id if a.object_id in targets else a.object_id,
                                       tuple(a.required_conditions), (), a.permitted_use))
                srcs.append(_srcref(a))
            continue                                         # 구조·검사 해석·계층 단언: 판정 역할 없음
        if role in DECISION_ROLES:
            has_decision_knowledge = True
        unmet = () if ablation_ignore_conditions else tuple(c for c in a.required_conditions if pi.state(c)[0] != "PRESENT")
        state_ok = True
        if role == ROLE_EXPLAINED and a.subject_id in states and a.subject_id not in active_states:
            state_ok = False
        if role == ROLE_WEAKENS and not a.required_conditions and not ablation_ignore_conditions:
            unmet = ("APPLICABILITY_NOT_STRUCTURED",)        # 02B 선언: 적용 조건 미충족이면 사용 금지 → 구조화 조건 없으면 미사용
        fstate, fwhy = pi.state(f)
        srcs.append(_srcref(a))
        if not state_ok or unmet:
            reason = f"STATE_NOT_ACTIVE:{a.subject_id}" if not state_ok else "APPLICABILITY_UNMET"
            inactive.append(RuleRecord(a.assertion_id, a.relation_id, a.predicate, use, "INACTIVE", reason, f, tuple(a.required_conditions),
                                       unmet, a.permitted_use))
            if role in (ROLE_DISCRIMINATING, ROLE_SUPPORTS, ROLE_WEAKENS):     # 적용 조건 미충족 판정 근거 = 미확인(어느 방향으로도 미사용)
                unknown.append({"concept": f, "patient_status": fstate, "relation_ids": (a.relation_id,), "why": reason,
                                "unmet_conditions": unmet, "finding_why": fwhy})
            paths.append({"path_id": a.assertion_id, "relation_id": a.relation_id, "role": role, "active": False, "satisfied": (),
                          "unconfirmed": unmet if state_ok else (a.subject_id,), "finding": f, "finding_status": fstate,
                          "discriminating_power": POWER.get(role, ""), "evidence_quality": (a.evidence_type, a.certainty)})
            continue
        if role in DECISION_ROLES:
            any_decision_active = True
        sat = tuple(a.required_conditions) + ((f"STATE:{a.subject_id}",) if role == ROLE_EXPLAINED and a.subject_id in states else ())
        if fstate in ("PRESENT", "CONFLICT"):
            items = _items(pi, f, role, a, "CONFLICT_RECORDED" if fstate == "CONFLICT" else "")
            (contra if role == ROLE_WEAKENS else sup).extend(items)
            trig.append(RuleRecord(a.assertion_id, a.relation_id, a.predicate, use, "TRIGGERED", fstate, f, tuple(a.required_conditions), (),
                                   a.permitted_use))
            paths.append({"path_id": a.assertion_id, "relation_id": a.relation_id, "role": role, "active": True, "satisfied": sat + (f,),
                          "unconfirmed": (), "finding": f, "finding_status": fstate, "discriminating_power": POWER.get(role, ""),
                          "evidence_quality": (a.evidence_type, a.certainty)})
        else:
            st = "NOT_TRIGGERED_ABSENT" if fstate == "ABSENT" else "NOT_TRIGGERED_UNKNOWN"
            trig_rec = RuleRecord(a.assertion_id, a.relation_id, a.predicate, use, st, fwhy or fstate, f, tuple(a.required_conditions), (),
                                  a.permitted_use)
            inactive.append(trig_rec)
            if fstate == "UNKNOWN" and role in (ROLE_DISCRIMINATING, ROLE_SUPPORTS, ROLE_WEAKENS):
                unknown.append({"concept": f, "patient_status": "UNKNOWN", "relation_ids": (a.relation_id,), "why": fwhy,
                                "unmet_conditions": (), "finding_why": fwhy})
            paths.append({"path_id": a.assertion_id, "relation_id": a.relation_id, "role": role, "active": False, "satisfied": sat,
                          "unconfirmed": (f,) if fstate == "UNKNOWN" else (), "finding": f, "finding_status": fstate,
                          "discriminating_power": POWER.get(role, ""), "evidence_quality": (a.evidence_type, a.certainty),
                          "note": "확인 음성 단서 — 배제 근거로 쓰지 않음" if fstate == "ABSENT" else "미확인 ≠ 음성"})
    sup = rec_items + sup
    if rec_items:
        paths.insert(0, {"path_id": "RECORD", "relation_id": None, "role": ROLE_RECORD, "active": True,
                         "satisfied": tuple(i.obs_id for i in rec_items), "unconfirmed": (), "finding": D, "finding_status": "PRESENT",
                         "discriminating_power": "판단 시점 이전 진단 기록(추론 아님)", "evidence_quality": ("PATIENT_RECORD", "")})
    status_items = [i for i in sup if i.role in STATUS_ROLES]
    deps = group_items(store, kg, status_items)
    other = [i for i in sup if i.role not in STATUS_ROLES] + contra
    deps_other = group_items(store, kg, other) if other else []
    groups = sorted({i.group_id for i in status_items})
    weak = [i for i in contra]
    conflict_concepts = sorted({i.concept_id for i in sup + contra if "CONFLICT_RECORDED" in i.note and i.role in STATUS_ROLES + (ROLE_WEAKENS,)})
    # 6 배제(선언된 검증 배제 규칙만)
    ex_eval = []
    for ex in m.exclusion_rules:
        exd = dict(ex)
        a = store.assertions.get(exd["assertion_id"])
        met = bool(a and "VERIFIED_EXCLUSION" in a.semantic_tags and any(r.assertion_id == a.assertion_id and r.state == "TRIGGERED"
                                                                       for r in trig))
        ex_eval.append({**exd, "met": met})
    reasons = []
    executable = True
    excl_met = any(e["met"] for e in ex_eval)
    if conflict_concepts or (groups and (weak or excl_met)):
        status = "CONFLICT"
        reasons = ([f"CONFLICTING_RECORDS:{c}" for c in conflict_concepts] + (["SUPPORT_AND_APPLICABLE_WEAKENING"] if groups and weak else [])
                   + (["SUPPORT_AND_VERIFIED_EXCLUSION"] if groups and excl_met else []))
    elif groups:
        status = "SUPPORTED"
        reasons = [f"INDEPENDENT_GROUP:{g}" for g in groups]
        if [i for i in status_items if i.role != ROLE_RECORD] and not [i for i in status_items if i.role == ROLE_RECORD]:
            reasons.append("REVIEW_CUE_NOT_DIAGNOSIS")
    elif excl_met:
        status, reasons = "EXCLUDED", [f"VERIFIED_EXCLUSION:{e['assertion_id']}" for e in ex_eval if e["met"]]
    elif weak:
        status, reasons = "WEAKENED", [f"APPLICABLE_WEAKENING:{i.concept_id}" for i in weak] + ["WEAKENED_NOT_EXCLUDED"]
    elif not has_decision_knowledge:
        status, executable, reasons = "UNKNOWN", False, ["NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE"]
    elif not any_decision_active:
        status, reasons = "NOT_APPLICABLE", ["ALL_DECISION_RULES_PRECONDITION_UNMET(≠부재)"] + sorted(
            {r.reason for r in inactive if r.state == "INACTIVE" and r.reason.startswith("STATE_NOT_ACTIVE")})
    else:
        status = "UNKNOWN"
        reasons = sorted({f"UNCONFIRMED_DECISION_EVIDENCE:{u['concept']}:{u['why']}" for u in unknown}) or ["NO_DECISION_EVIDENCE_PRESENT"]
    review = status == "CONFLICT" or (status == "SUPPORTED" and any(i.role in (ROLE_DISCRIMINATING, ROLE_SUPPORTS) for i in status_items))
    temporal = {"as_of": kg.as_of.isoformat(),
                "evidence_times": sorted({(i.obs_id, i.observed_at, i.available_at) for i in sup + contra}, key=lambda x: (x[2] or "", x[0])),
                "excluded_after_as_of": sorted((e, w) for e, w, _o in kg.excluded),
                "active_states": {s: state_basis[s] for s in sorted(active_states)}}
    patient_src = sorted({(i.source_id, i.source_type) for i in sup + contra})
    return DiseaseAssessment(
        disease_id=D, disease_module_version=f"{m.module_id}@{m.version}", assessment_status=status, supporting_evidence=sup,
        contradicting_evidence=contra, unknown_evidence=sorted(unknown, key=lambda u: (u["concept"], u["relation_ids"])), triggered_rules=trig,
        inactive_rules=inactive, exclusion_rules=ex_eval, decision_path=paths, evidence_dependencies=deps + deps_other,
        source_references=srcs + [{"patient_source": s} for s in patient_src], temporal_information=temporal,
        uncertainty_reason=tuple(reasons), review_required=review, module_id=m.module_id, executable=executable, knowledge_hash=mi.khash)

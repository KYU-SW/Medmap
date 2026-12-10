"""R1 구조 평가 경로(사양 §11 STEP 2~10). **참조 기준(CTPA 판독·Ext-PE 라벨·하위 유형)을 모르는 코드**다.

입력 객체 StructCase 에는 사례 키·도착 시각·T1·01A 추상 이벤트 행·COPD 진단 기록만 있다(필드 고정, 알 수 없는 키 거부).
참조 기준 관련 키가 들어오면 ReferenceLeak 으로 중단한다. 이 모듈은 결과를 군(群)별로 나누는 코드를 갖지 않는다(정적 테스트가 확인).

처리(사례 1개 × 시점 T)
  STEP2 T0/T1: 01A 사전 고정 규칙 그대로(T0 = min(도착+60분, T1), T1 = 첫 CTPA 시행 − 1초 — T1 값은 코호트 층이 01A 로더에서 받아 넘김)
  STEP3 시점 이전 자료만: 01A asof_adapter.build_asof(재사용, replay·available_at≤T) — 참조 개념 행은 미리 차단·계수
  STEP4 새 계약 변환: AsOfItem → R1EvidenceV2(값·단위·방법·기준·검사 상태·시각·원천 행 키) + COPD 진단 기록 투영(copd_mapping)
  STEP5~6 환자 KG: R1 → 기존 계약 어댑터 → 02B build_patient_kg(재사용, 시간 관문·매핑·중복·모순·계층)
  STEP7 COPD·PE 모듈 독립 실행(03A run_modules 재사용)  STEP8 M1·M2·M3(03A 재사용) + M0a/M0b/M0c(03A run_m0 재사용, 같은 KG)
  STEP9 근거 귀속·충돌·미확인·비적용·경고 기록 → 요약(summarize_case)  STEP10 집계는 aggregate.py
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import _paths  # noqa: F401
from .contract_r1 import (AssertionStatus, ContractError, DiagnosisStatus, DiseaseState, MappingStatus, R1EvidenceV2, TestStatus,
                          TimeAvailability, ValidationStatus, roundtrip_equal, to_legacy)
from .copd_mapping import DiagnosisRecord, PatientMixError, StandardMappingTable, project_record

T0_OFFSET = timedelta(minutes=60)               # 01A run_dev_pilot.T0_OFFSET 와 같은 값(테스트가 대조)
FORBIDDEN_KEYS = frozenset({"label", "label_subtype", "exac_subgroup", "ref_available_at", "confounders", "type_of_pe", "Type_of_PE",
                            "ctpa", "reference", "selection"})
SOURCE_VERSION = "MIMIC-IV 3.1 hosp + MIMIC-IV-ED 2.2 via EXP-DO-01A run_dev_pilot 01A loader (01B FREEZE SHA)"
ONTOLOGY_VERSION = "02B core_copd_pe + 01B relations.yaml(FREEZE a1a45f01)"
KEY_CONCEPTS = {   # 사양 §13-E 근거 가용성 특별 항목 → 02B 개념(없는 것은 KG 밖)
    "pleuritic_chest_pain": "MM:PLEURITIC_CHEST_PAIN", "unilateral_leg": "MM:UNILATERAL_LEG_PAIN_OR_SWELLING",
    "hemoptysis": "MM:CC_HEMOPTYSIS", "prior_vte": "MM:HX_VTE", "active_malignancy": "MM:ACTIVE_MALIGNANCY_DOCUMENTED",
    "pretest_probability_non_high": "MM:PRETEST_NON_HIGH_DOCUMENTED", "ddimer_negative": "MM:DDIMER_RESULT_NEGATIVE",
    "ddimer_positive": "MM:DDIMER_RESULT_POSITIVE"}
WELLS_GENEVA = ("MM:WELLS_PE", "MM:REVISED_GENEVA")


class ReferenceLeak(PermissionError):
    pass


class OtherEncounterLink(PermissionError):
    pass


@dataclass(frozen=True)
class StructCase:
    case_key: str
    intime: datetime
    t1: datetime
    rows: tuple
    copd_records: tuple = ()

    def __post_init__(self):
        if self.intime.tzinfo is None or self.t1.tzinfo is None:
            raise ValueError("intime·t1 은 tz-aware")
        for r in self.rows:
            bad = FORBIDDEN_KEYS & set(r)
            if bad:
                raise ReferenceLeak(f"참조 기준 키가 구조 입력 행에 있음: {sorted(bad)}")
            if r.get("case_key") != self.case_key:
                raise PatientMixError("다른 사례 행이 섞임")
        for d in self.copd_records:
            if not isinstance(d, DiagnosisRecord) or d.patient_key != self.case_key:
                raise PatientMixError("다른 환자 진단 기록이 섞임")

    @classmethod
    def from_mapping(cls, d: dict) -> "StructCase":
        bad = FORBIDDEN_KEYS & set(d)
        if bad:
            raise ReferenceLeak(f"참조 기준 키가 구조 입력에 있음: {sorted(bad)}")
        extra = set(d) - {"case_key", "intime", "t1", "rows", "copd_records"}
        if extra:
            raise ValueError(f"알 수 없는 입력 키 {sorted(extra)}")
        return cls(d["case_key"], d["intime"], d["t1"], tuple(d["rows"]), tuple(d.get("copd_records", ())))


def timepoints(case: StructCase) -> list[tuple[str, datetime]]:
    return [("T0", min(case.intime + T0_OFFSET, case.t1)), ("T1", case.t1)]


def current_encounter(case_key: str) -> str:
    return f"enc:{case_key}"


# ── STEP4 AsOfItem → R1 ─────────────────────────────────────────────────────────────────────
_VITAL = {"HR": "MM:HR", "RR": "MM:RR", "SPO2": "MM:SPO2"}
_CC = {c: f"MM:{c}" for c in ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_COUGH", "CC_LEG_PAIN_OR_SWELLING")}
_HX = {"HX_VTE": "MM:HX_VTE", "HX_AF": "MM:HX_AF", "HX_MALIGNANCY": "MM:HX_MALIGNANCY", "HX_RECENT_SURGERY_OR_FRACTURE": "MM:HX_RECENT_SURGERY_OR_FRACTURE",
       "HX_IMMOBILIZATION": "MM:HX_IMMOBILIZATION"}
_LAB = {"DDIMER": ("MM:DDIMER", "MM:DDIMER_RESULT_POSITIVE", "MM:DDIMER_RESULT_NEGATIVE"),
        "BNP": ("MM:BNP", "MM:BNP_RESULT_ELEVATED", None)}       # BNP 정상 범주 개념은 02B 에 없음 → '상승' ABSENT 로 표기(손실은 Q9 지표)
_UNMAPPED = {"SBP": "PhysiologicalMeasurement", "TEMP": "PhysiologicalMeasurement", "TROPONIN": "LaboratoryTest", "ECG_AF": "ClinicalFinding"}
_STATE2ASSERT = {"CONFIRMED_POSITIVE": AssertionStatus.PRESENT, "CONFIRMED_NEGATIVE": AssertionStatus.ABSENT,
                 "INDETERMINATE": AssertionStatus.UNCERTAIN}


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _indeterminate_status(reasons) -> TestStatus:
    r = " ".join(reasons or ())
    if "UNIT_MISMATCH" in r:
        return TestStatus.INTERPRETATION_CONDITIONS_INSUFFICIENT
    if "IMPLAUSIBLE" in r or "NONNUMERIC" in r or "VALUE_UNPARSEABLE" in r:
        return TestStatus.INTERPRETATION_CONDITIONS_INSUFFICIENT
    if "NO_PREREGISTERED_CUTOFF" in r:
        return TestStatus.REFERENCE_CRITERIA_UNKNOWN
    return TestStatus.INTERPRETATION_CONDITIONS_INSUFFICIENT


def asof_item_to_r1(case_key: str, T: datetime, concept: str, it, source_type: str | None) -> tuple[R1EvidenceV2 | None, str]:
    """반환 (근거 또는 None, 처리 사유). NO_RECORD·기록 없는 NOT_PERFORMED 는 근거를 만들지 않는다(원천 행이 없음 — 기록 생성 금지)."""
    import asof_adapter as A
    if it.state == "NO_RECORD":
        return None, "NO_RECORD"
    if it.state == "NOT_PERFORMED" and not it.lineage_id:
        return None, "NOT_PERFORMED_NO_SOURCE_ROW(01A 부재 규칙 — 미시행과 기록 없음 구분 불가)"
    if not it.lineage_id:
        return None, f"NO_SOURCE_ROW:{it.state}"
    enc = current_encounter(case_key)
    val, unit = _f(it.value), (it.unit or None)
    base = dict(patient_key=case_key, evidence_id=f"{case_key}:{it.evidence_id or it.lineage_id}", source_record_key=it.lineage_id,
                clinical_event_key=it.lineage_id, source_type=source_type or "01A_ASOF_ROW", source_version=SOURCE_VERSION,
                time_availability=TimeAvailability.AVAILABLE_AS_OF if it.available_at else TimeAvailability.TIME_UNCERTAIN,
                encounter_key=enc, observed_at=it.observed_at, documented_at=None, available_at=it.available_at, decision_time=T,
                experiencer="PATIENT", temporality="CURRENT", validation_status=ValidationStatus.UNVALIDATED,
                provenance={"asof_state": it.state, "asof_reasons": list(it.reasons), "extraction_method": "01A_ASOF_ADAPTER"},
                ontology_version=ONTOLOGY_VERSION,
                original_concept=f"01A:{concept}", concept_name=concept)
    if concept in _VITAL:
        if it.state not in _STATE2ASSERT:
            return None, f"VITAL_STATE:{it.state}"
        cut = A.CUTOFFS.get(concept)
        if it.state == "INDETERMINATE":
            ts, interp, rr, meth = _indeterminate_status(it.reasons), None, None, None
        else:
            ts, interp = TestStatus.INTERPRETED, ("POSITIVE" if it.state == "CONFIRMED_POSITIVE" else "NEGATIVE")
            rr = f"{cut[0]}{cut[1]} {cut[2]}" if cut else None
            meth = f"RESEARCHER_CUTOFF:{A.CUTOFF_SOURCE.get(concept, '')}" if "SOURCE_CATEGORY" not in it.reasons else "SOURCE_CATEGORY"
        if val is not None and not unit:
            ts, interp = (TestStatus.UNIT_UNKNOWN, None) if ts is not TestStatus.INTERPRETED else (ts, interp)
        return R1EvidenceV2(concept_id=_VITAL[concept], concept_type="Sign", mapping_status=MappingStatus.EXACT_MATCH,
                            assertion_status=_STATE2ASSERT[it.state], numeric_value=val, measurement_unit=unit, test_status=ts,
                            result_interpretation=interp, reference_range=rr, measurement_method=meth, **base), "OK"
    if concept in _CC:
        if it.state != "CONFIRMED_POSITIVE":
            return None, f"CC_STATE:{it.state}"
        return R1EvidenceV2(concept_id=_CC[concept], concept_type="Symptom", mapping_status=MappingStatus.EXACT_MATCH,
                            assertion_status=AssertionStatus.PRESENT, laterality=None, **base), "OK"
    if concept in _HX:
        if it.state != "CONFIRMED_POSITIVE":
            return None, f"HX_STATE:{it.state}"
        b = dict(base, encounter_key=None, temporality="PAST")        # 이전 방문 코드(방문 키는 01A 로더가 넘기지 않음 → None, 임의 생성 금지)
        return R1EvidenceV2(concept_id=_HX[concept], concept_type="MedicalHistory" if concept in ("HX_VTE", "HX_AF", "HX_MALIGNANCY") else "RiskFactor",
                            mapping_status=MappingStatus.EXACT_MATCH, assertion_status=AssertionStatus.HISTORICAL, **b), "OK"
    if concept == "AGE_OVER_65":
        if it.state not in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE"):
            return None, f"AGE_STATE:{it.state}"
        return R1EvidenceV2(concept_id="MM:AGE_OVER_65", concept_type="Demographic", mapping_status=MappingStatus.EXACT_MATCH,
                            assertion_status=_STATE2ASSERT[it.state], **base), "OK"
    if concept in _LAB:
        test, pos, neg = _LAB[concept]
        cat_src = "SOURCE_CATEGORY:LAB_FLAG" if "SOURCE_CATEGORY" in it.reasons else "SOURCE_CATEGORY"
        if it.state == "CONFIRMED_POSITIVE":
            return R1EvidenceV2(concept_id=pos, concept_type="TestResult", mapping_status=MappingStatus.EXACT_MATCH,
                                assertion_status=AssertionStatus.PRESENT, test_concept_id=test, test_status=TestStatus.INTERPRETED,
                                result_interpretation="ABNORMAL", numeric_value=val, measurement_unit=unit, measurement_method=cat_src,
                                reference_range="LAB_SOURCE_REFERENCE_RANGE(01A lab_category)", **base), "OK"
        if it.state == "CONFIRMED_NEGATIVE":
            cid, ast = (neg, AssertionStatus.PRESENT) if neg else (pos, AssertionStatus.ABSENT)
            return R1EvidenceV2(concept_id=cid, concept_type="TestResult", mapping_status=MappingStatus.EXACT_MATCH, assertion_status=ast,
                                test_concept_id=test, test_status=TestStatus.INTERPRETED, result_interpretation="NORMAL", numeric_value=val,
                                measurement_unit=unit, measurement_method=cat_src,
                                reference_range="LAB_SOURCE_REFERENCE_RANGE(01A lab_category)", **base), ("OK" if neg else "OK_NORMAL_AS_ELEVATED_ABSENT")
        ts = {"RESULT_PENDING": TestStatus.RESULT_PENDING, "NOT_PERFORMED": TestStatus.NOT_PERFORMED}.get(it.state) or _indeterminate_status(it.reasons)
        keep_val = ts not in (TestStatus.RESULT_PENDING, TestStatus.NOT_PERFORMED)
        if keep_val and val is not None and not unit:
            ts = TestStatus.UNIT_UNKNOWN
        return R1EvidenceV2(concept_id=test, concept_type="LaboratoryTest", mapping_status=MappingStatus.EXACT_MATCH,
                            assertion_status=AssertionStatus.NOT_EVALUABLE, test_concept_id=test, test_status=ts,
                            numeric_value=val if keep_val else None, measurement_unit=unit if (keep_val and ts is not TestStatus.UNIT_UNKNOWN) else None,
                            **base), "OK_TEST_STATUS_ONLY"
    if concept in _UNMAPPED:
        ctype = _UNMAPPED[concept]
        ast = _STATE2ASSERT.get(it.state, AssertionStatus.NOT_EVALUABLE)
        ts = None
        if ctype in ("PhysiologicalMeasurement", "LaboratoryTest"):
            ts = ({"RESULT_PENDING": TestStatus.RESULT_PENDING, "NOT_PERFORMED": TestStatus.NOT_PERFORMED}.get(it.state)
                  or (_indeterminate_status(it.reasons) if it.state == "INDETERMINATE" else TestStatus.RESULT_AVAILABLE))
            if ctype == "LaboratoryTest":
                ast = AssertionStatus.NOT_EVALUABLE
        keep_val = ts not in (TestStatus.RESULT_PENDING, TestStatus.NOT_PERFORMED)
        v = val if keep_val else None
        u = unit if keep_val else None
        if v is not None and not u:
            ts = TestStatus.UNIT_UNKNOWN
        return R1EvidenceV2(concept_id=f"UNMAPPED:{concept}", concept_type=ctype, mapping_status=MappingStatus.UNMAPPED, assertion_status=ast,
                            test_status=ts, numeric_value=v, measurement_unit=u, **base), "UNMAPPED_PRESERVED"
    return None, f"UNKNOWN_01A_CONCEPT:{concept}"


@dataclass
class Conversion:
    evidences: list = field(default_factory=list)          # R1EvidenceV2
    legacy: list = field(default_factory=list)              # ClinicalEvidence
    measurements: list = field(default_factory=list)
    hypotheses: list = field(default_factory=list)
    report: dict = field(default_factory=dict)              # 사유 → 개수
    copd_projection: list = field(default_factory=list)     # (status, link)
    roundtrip_field_loss: dict = field(default_factory=dict)
    blocked_reference_rows: int = 0
    blocked_other_encounter: int = 0
    contract_errors: list = field(default_factory=list)


def _count(d, k):
    d[k] = d.get(k, 0) + 1


def research_hypothesis(case_key: str, T: datetime) -> R1EvidenceV2:
    """01A·01B 와 같은 '실험적으로 부여한' COPD 악화 가설(환자 사실·의사 판단 아님)."""
    return R1EvidenceV2(patient_key=case_key, evidence_id=f"{case_key}:h_exac", source_record_key=f"EXPERIMENT_DESIGN:01A_HYP:{case_key}", concept_id="MM:COPD_EXACERBATION",
                        concept_type="DiseaseState", mapping_status=MappingStatus.EXACT_MATCH, assertion_status=AssertionStatus.UNCERTAIN,
                        source_type="EXPERIMENT_DESIGN", source_version="01A HYP(EXPERIMENTAL_ASSIGNED)",
                        time_availability=TimeAvailability.AVAILABLE_AS_OF, diagnosis_status=DiagnosisStatus.RESEARCH_HYPOTHESIS,
                        disease_state=DiseaseState.NOT_STATED, decision_time=T)


def link_guard(e: R1EvidenceV2, case_key: str) -> None:
    """환자 혼입·다른 방문 결과의 현재 관측 연결 차단."""
    if e.patient_key != case_key:
        raise PatientMixError("다른 환자 근거")
    if e.kind in ("FINDING", "TEST_PROCEDURE", "TEST_RESULT") and e.encounter_key not in (None, current_encounter(case_key)) \
            and e.temporality != "PAST":
        raise OtherEncounterLink("다른 방문의 소견·검사 결과를 현재 관측으로 연결할 수 없음")


def convert_case(case: StructCase, T: datetime, table: StandardMappingTable, variant: str = "LOCAL_TERM_CONFIRMED", with_hypothesis: bool = True,
                 extra_r1: tuple = ()) -> Conversion:
    import asof_adapter as A
    cv = Conversion()
    model_rows = []
    for r in case.rows:
        if A.CONCEPTS.get(r["concept"], {}).get("reference"):
            cv.blocked_reference_rows += 1                       # 참조 기준 행: 입력 금지(01A 어댑터 규칙)
            continue
        model_rows.append(r)
    ai = A.build_asof(case.case_key, model_rows, T, (), reference_available_at=None, vital_rule="WORST")
    src_of, perf_of = {}, {}
    for r in model_rows:
        lin = f"{case.case_key}:{r['concept']}:{r['row_id']}"
        src_of[lin] = r.get("source")
        perf_of[lin] = r.get("performed_at")
    r1s = []
    for c, it in sorted(ai.items.items()):
        if it.state == "RESULT_PENDING" and it.lineage_id and it.available_at is None and perf_of.get(it.lineage_id):
            # 01A 사전 고정 규칙: 시행 시각부터 결과 이용 가능 전까지 '결과 대기'로 알려져 있다 → 대기 상태의 이용 가능 시각 = 시행 시각
            pf = A._utc(perf_of[it.lineage_id])
            if pf is not None and pf <= T:
                it = A.AsOfItem(it.concept, it.state, None, None, None, it.ordered_at, pf, pf, it.evidence_id, it.lineage_id,
                                tuple(it.reasons) + ("R1_PENDING_KNOWN_FROM_PERFORMED_AT",))
        try:
            e, why = asof_item_to_r1(case.case_key, T, c, it, src_of.get(it.lineage_id))
        except ContractError as ex:
            cv.contract_errors.append((c, str(ex)[:120]))
            _count(cv.report, f"CONTRACT_ERROR:{c}")
            continue
        _count(cv.report, f"{why.split('(')[0]}")
        if e is not None:
            r1s.append(e)
    for i, rec in enumerate(case.copd_records):
        p = project_record(rec, case.case_key, T, table, variant, evidence_id=f"{case.case_key}:dx:{i}")
        cv.copd_projection.append((p.status, p.mapping.link))
        if p.evidence is not None:
            r1s.append(p.evidence)
    if with_hypothesis:
        r1s.append(research_hypothesis(case.case_key, T))
    r1s.extend(extra_r1)
    for e in r1s:
        try:
            link_guard(e, case.case_key)
        except OtherEncounterLink:
            cv.blocked_other_encounter += 1
            continue
        cv.evidences.append(e)
        b = to_legacy(e)
        if b.hypothesis is not None:
            cv.hypotheses.append(b.hypothesis)
            continue
        cv.legacy.append(b.evidence)
        if b.measurement is not None:
            cv.measurements.append(b.measurement)
        for f_ in roundtrip_equal(e):
            _count(cv.roundtrip_field_loss, f_)
    cv.report["asof_audit_n_unknown_future_records"] = ai.audit.get("n_unknown_future_records", 0)
    cv.report["asof_audit_n_results_not_yet_available"] = ai.audit.get("n_results_not_yet_available", 0)
    cv._asof = ai                                               # M0 입력 충실도 비교용(같은 프로세스 안에서만)
    return cv


# ── STEP5~9 ────────────────────────────────────────────────────────────────────────────────
def run_case(store, mis, case: StructCase, tp: str, T: datetime, table: StandardMappingTable, variant: str = "LOCAL_TERM_CONFIRMED") -> dict:
    from md03a.baselines_m0 import m0_pe_visible, run_m0
    from md03a.integration import integrate_m1, integrate_m2, integrate_m3, run_modules
    from ontology.patient_kg import build_patient_kg
    t_all = time.perf_counter()
    t = time.perf_counter()
    cv = convert_case(case, T, table, variant)
    t_conv = time.perf_counter() - t
    t = time.perf_counter()
    kg = build_patient_kg(store, case.case_key, current_encounter(case.case_key), T, cv.legacy, cv.hypotheses, cv.measurements)
    t_kg = time.perf_counter() - t
    t = time.perf_counter()
    assess = run_modules(store, mis, kg)
    t_mod = time.perf_counter() - t
    m1, m2 = integrate_m1(assess), integrate_m2(assess)
    t = time.perf_counter()
    m3 = integrate_m3(store, kg, assess, mis)
    t_m3 = time.perf_counter() - t
    t = time.perf_counter()
    m0 = run_m0(store, kg)
    t_m0 = time.perf_counter() - t
    s = summarize_case(store, mis, case, tp, T, cv, kg, assess, m1, m2, m3, m0, m0_pe_visible)
    s["t0_eq_t1"] = timepoints(case)[0][1] == case.t1          # 봉인 기록(01A 가 군별 T0_equals_T1 을 공개했으므로 공개 안 함)
    s["timing_s"] = {"convert": t_conv, "kg": t_kg, "modules": t_mod, "m3": t_m3, "m0": t_m0, "total": time.perf_counter() - t_all}
    return s


def summarize_case(store, mis, case, tp, T, cv, kg, assess, m1, m2, m3, m0, m0_pe_visible) -> dict:
    """사례·시점 1개 요약(식별정보·원문 없음 — 사례 키는 코호트 층이 붙인 실행별 무작위 새 키). 참조 기준 정보 없음."""
    from md03a.engine import PatientIndex
    from md03a.integration import patient_units
    from md03a.patient_graph import validate_integrated
    from ontology.patient_kg import to_m3_inputs
    from ontology import validators as V
    ik = m3["integrated_kg"]
    probs = validate_integrated(ik, {e.evidence_id for e in cv.legacy}, store)
    pi = PatientIndex(store, kg)
    excl = {}
    for _e, why, _o in kg.excluded:
        excl[why] = excl.get(why, 0) + 1
    srcless = sum(1 for o in kg.observations.values() if not o.derived_from and not any(
        e.src == o.obs_id and e.predicate == "SUPPORTED_BY_SOURCE" for e in kg.edges))
    kg_out = {}
    for o in kg.observations.values():
        if not o.usable:
            k = o.mapping_reason.split(":")[0]
            kg_out[k] = kg_out.get(k, 0) + 1
    # M0 입력 충실도(Q9): 02B to_m3_inputs(KG) 의 01A 개념 상태 vs 01A build_asof 직접 상태
    m3in = to_m3_inputs(store, kg)
    direct = cv._asof
    fidelity = {}
    for c, it in direct.items.items():
        a = m3in.asof.items.get(c)
        st = a.state if a is not None else "ABSENT_FROM_M3_INPUT"
        if st != it.state:
            fidelity[f"{c}:{it.state}->{st}"] = fidelity.get(f"{c}:{it.state}->{st}", 0) + 1
    key_avail = {k: "|".join(pi.state(cid)) for k, cid in KEY_CONCEPTS.items()}
    key_avail["wells_or_geneva_documented"] = "|".join(pi.state(WELLS_GENEVA[0])) + "/" + "|".join(pi.state(WELLS_GENEVA[1]))
    classes = {}
    for v in m3["evidence_classification"].values():
        for c in v["classes"]:
            k = c.split(":", 1)[1]
            classes[k] = classes.get(k, 0) + 1
    unknown = {}
    for mid, a in assess.items():
        for u in a.unknown_evidence:
            k = f"{mid}|{u['concept']}|{str(u['why']).split(':')[0]}"
            unknown[k] = unknown.get(k, 0) + 1
    inactive = {}
    for mid, a in assess.items():
        for r in a.inactive_rules:
            k = f"{mid}|{r.relation_id}|{r.state}|{r.reason.split(':')[0]}"
            inactive[k] = inactive.get(k, 0) + 1
    def alerts(al):
        out = {}
        for x in al:
            k = f"{x['module']}|{x['level']}"
            out[k] = out.get(k, 0) + 1
        return out
    from md03a.alert_management import alerts_raw
    units = patient_units(store, kg, assess)
    attr_obs = {i.obs_id for a in assess.values() for i in a.supporting_evidence + a.contradicting_evidence}
    lost_attr = sorted(o for o, v in m3["evidence_classification"].items() if o not in kg.observations and not o.startswith("obs:"))
    dup_units = len(attr_obs) - len(set(units.get(o, o) for o in attr_obs))
    vr = V.validate_patient_semantics(store, kg, m3in) + V.validate_time(kg, m3in)
    vr_fe = _hist(f"{f.category}:{f.code}" for f in vr if f.severity == "FORMAL_ERROR")
    pe_vis = {}
    for w in ("M0a", "M0b", "M0c"):
        pe_vis[w] = m0_pe_visible(m0, w)
    d2 = m2["dispositions"].get("pe")
    pe_vis["M1"] = "REVIEW" if m1["dispositions"].get("pe") == "SHOWN" else "NOT_SHOWN"
    pe_vis["M2"] = "REVIEW" if d2 == "RETAINED" else ("HOLD" if d2 in ("HELD_UNKNOWN", "HELD_WEAKENED") else "NOT_SHOWN")
    d3 = m3["dispositions"].get("pe")
    pe_vis["M3"] = "REVIEW" if d3 == "RETAINED" else ("HOLD" if d3 in ("HELD_UNKNOWN", "HELD_WEAKENED") else "NOT_SHOWN")
    act_copd = set(assess["copd"].temporal_information.get("active_states", {})) if "copd" in assess else set()
    q4 = {}
    for mid, a in assess.items():
        dp = [p for p in a.decision_path if p.get("role") in ("DISCRIMINATING_CUE", "SUPPORTS_HYPOTHESIS", "WEAKENS_HYPOTHESIS")]
        unk = [p for p in dp if not p["active"] and (p.get("unconfirmed") or p.get("finding_status") == "UNKNOWN")]
        q4[mid] = {"decision_paths": len(dp), "unconfirmed_paths": len(unk), "case_has_unconfirmed": bool(a.unknown_evidence)}
    copd_rec = any(i.role == "DIAGNOSIS_RECORD" for i in assess["copd"].supporting_evidence) if "copd" in assess else False
    return {
        "case_key": case.case_key, "tp": tp,
        "A": {"n_r1_evidence": len(cv.evidences), "n_legacy": len(cv.legacy), "n_measurements": len(cv.measurements),
              "conversion": dict(cv.report), "contract_errors": len(cv.contract_errors), "roundtrip_field_loss": dict(cv.roundtrip_field_loss),
              "copd_projection": [list(x) for x in cv.copd_projection], "copd_record_reached_module": copd_rec,
              "copd_chronic_present_in_m0_input": bool(m3in.chronic.present), "blocked_reference_rows": cv.blocked_reference_rows,
              "blocked_other_encounter": cv.blocked_other_encounter, "m0_input_fidelity_mismatch": fidelity,
              "values_with_unit": sum(1 for e in cv.evidences if e.numeric_value is not None and e.measurement_unit),
              "values_total": sum(1 for e in cv.evidences if e.numeric_value is not None),
              "test_status": _hist(e.test_status.value for e in cv.evidences if e.test_status is not None),
              "disease_category": _hist(_dc(e) for e in cv.evidences if e.diagnosis_status is not None),
              "time_available_at_present": sum(1 for e in cv.evidences if e.available_at is not None),
              "patient_key_mismatch": sum(1 for e in cv.evidences if e.patient_key != case.case_key),
              "copd_records_in": len(case.copd_records),
              "copd_records_lost": len(case.copd_records) - sum(1 for st, _l in cv.copd_projection if st != "REJECTED_MAPPING_CONFLICT"),
              "copd_code_systems": _code_systems(case.copd_records),
              "copd_record_within_7d_before_arrival": any(r.available_at is not None and case.intime - r.available_at < timedelta(days=7)
                                                          for r in case.copd_records)},
        "B": {"kg_built": True, "n_nodes": len(kg.nodes), "n_edges": len(kg.edges), "n_obs": len(kg.observations),
              "n_assessment_nodes": len(ik.nodes), "n_assessment_edges": len(ik.assessment_edges), "excluded_by_reason": excl,
              "source_missing": srcless, "integrated_problems": len(probs), "foreign": sum(1 for p in probs if "FOREIGN" in p),
              "dup_groups": len(kg.dup_groups), "conflicts": len(kg.conflicts), "hierarchy_derived": len(kg.hierarchy_derived),
              "kg_outside_reasons": kg_out, "validator_formal_errors": vr_fe},
        "C": {mid: {"status": a.assessment_status, "reason": (a.uncertainty_reason[0].split(":")[0] if a.uncertainty_reason else ""),
                    "executable": a.executable, "review_required": a.review_required} for mid, a in assess.items()},
        "D": {"M2": dict(m2["dispositions"]), "M3": dict(m3["dispositions"]), "M1": dict(m1["dispositions"]),
              "m2_eq_m3": m2["dispositions"] == m3["dispositions"]},
        "EXAC": {"exac_hypothesis_active_without_copd_present": ("MM:COPD_EXACERBATION" in act_copd and "MM:COPD_PRESENT" not in act_copd)},
        "Q4": q4,
        "E": {"key_concepts": key_avail, "evidence_classes": classes, "unknown_evidence": unknown, "inactive_rules": inactive,
              "kg_outside": sum(kg_out.values())},
        "F": {"RAW_PER_FIRING": alerts(m1["alerts"]), "RAW_PER_RULE": alerts(alerts_raw(assess, "RULE")), "GROUPED": alerts(m3["alerts"]),
              "conflicts": _hist(c["type"] for c in m3["conflicts"]),
              "conflict_rules": _hist(f"{c['type']}|{'|'.join(c.get('assertions', ()))}" for c in m3["conflicts"] if c["type"] != "RECORD_CONFLICT")},
        "M0": {"M0a": m0["M0a"]["decision"], "M0b": m0["M0b"]["decision"], "M0c": m0["M0c"]["decision"]},
        "PE_VISIBLE": pe_vis,
        "Q7": {"attributed_obs": len(attr_obs), "dependent_obs_collapsed": dup_units, "shared_obs_across_modules": len(m3["shared_evidence_obs"]),
               "lost_attribution": len(lost_attr)},
        "residual_01b": (m3["residual_01b"] or {}).get("decision"),
    }


def _code_systems(recs) -> str:
    sy = {r.code_system for r in recs}
    if not sy:
        return "NONE"
    if sy == {"ICD10CM"}:
        return "ICD10_ONLY"
    if sy == {"ICD9CM"}:
        return "ICD9_ONLY"
    return "BOTH" if sy == {"ICD10CM", "ICD9CM"} else "OTHER"


def _hist(it) -> dict:
    out = {}
    for x in it:
        out[str(x)] = out.get(str(x), 0) + 1
    return out


def _dc(e):
    from .contract_r1 import disease_category
    return disease_category(e)

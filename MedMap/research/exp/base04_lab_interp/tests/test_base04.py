"""BASE-04 시험(합성 입력만). 기대값: 지침·표준 수치를 시험 안에 직접 기록(KDIGO 수치쌍 0.3 mg/dl = 26.5 μmol/l, UCUM 접두어·[lb_av] = 453.59237 g,
KDIGO 2024 ACR 범주·PP 3.10.1 18 mmol/l) + NKF CKD-EPI 2021 식 독립 구현. 구현 파라미터·함수를 정답 생성에 쓰지 않는다."""
from __future__ import annotations

import math
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b04paths  # noqa: E402,F401
import adapter_lab_b04 as AL  # noqa: E402  (BASE-02 adapter_lab 호출 + 카탈로그 검사 사건)
import adapter_renal as AR  # noqa: E402
import engine_b04 as E  # noqa: E402
import hypothesis as H  # noqa: E402
import lab_trend_b04 as TR  # noqa: E402
import labresult_b04 as LR  # noqa: E402
import merge as MG  # noqa: E402
from md04.patient import Event  # noqa: E402

UTC = timezone.utc
T = datetime(2150, 3, 10, 10, tzinfo=UTC)
PK, ENC = "synB4", "enc:synB4"
UMOL_PER_MGDL = 26.5 / 0.3          # KDIGO 2012 Rec 2.1.1 수치쌍(= 88.33) — 다른 쌍 353.6/4.0 = 88.4 와의 차이는 반올림
_CX = None


def cx():
    global _CX
    if _CX is None:
        _CX = E.context()
    return _CX


def nkf2021(scr, age, sex):
    k, a = (0.7, -0.241) if sex == "F" else (0.9, -0.302)
    return 142 * min(scr / k, 1) ** a * max(scr / k, 1) ** -1.200 * 0.9938 ** age * (1.012 if sex == "F" else 1)


def lab(rid, code, v, h=0.0, unit="mg/dL", avail_min=30, pk=PK, d=0.0, **kw):
    c = T - timedelta(hours=h, days=d)
    x = {"test_code": code, "state": "INDETERMINATE", "value": v, "unit": unit, "collected_at": c.isoformat(),
         "result_available_at": (c + timedelta(minutes=avail_min)).isoformat(), "source": "EHR_LAB", **kw}
    return AL.convert(x, patient_key=pk, encounter_key=ENC, record_id=rid)


def scr(rid, v, h=0.0, unit="mg/dL", **kw):
    return lab(rid, "LOINC:2160-0", v, h, unit, **kw)


def ev(eid, concept, value, h, unit=None, method=None, avail_h=None, prov=(), status="PRESENT", **kw):
    t = T - timedelta(hours=h)
    return Event(eid, PK, f"RAW:{concept}", status, kind="LAB", observed_at=t, available_at=t + timedelta(hours=0.5) if avail_h is None else T - timedelta(hours=avail_h),
                 value=value, unit=unit, method=method, provenance=(("lab_concept", concept),) + tuple(prov), **kw)


def run(items=(), extra=(), wds=(), demo=None, at=T, flags=()):
    evs = [e for e, _ in items] + [e for e, _ in flags]
    labs = [v for _, v in items if v is not None] + list(extra) + [v for _, v in flags]
    return E.run(cx(), patient_key=PK, T=at, evidences=evs, lab_events=labs, working_diagnoses=list(wds), demographics=demo or {"age": 65, "sex": "M"}, encounter_key=ENC)


def lit(r, name):
    a = r["assessment"]
    v = a["interp_literals"].get(name) or (a["b04"]["b04_literals"] or {}).get(name)
    return v[0] if v else "NONE"


def N(**kw):
    base = {"event_id": "n1", "patient_key": PK}
    base.update(kw)
    return LR.normalize(base)


# ─────────────────────────── 1. BASE-03 결함(GPT 7건) 수정 확인 ───────────────────────────
class Base03DefectsFixed(unittest.TestCase):
    def test_G1_latest_lab_egfr_over_old_calculated(self):
        rep = ev("rep1", "EGFR", 20.0, 2, unit="mL/min/{1.73_m2}", method="CKD-EPI 2021")
        r = run([scr("g1c", 1.0, 120)], extra=[rep])
        self.assertEqual(lit(r, "egfr_cat_G4"), "PRESENT")                 # 20 → G4(15–29)
        self.assertIn("REPORTED", r["assessment"]["b04"]["egfr_selection"]["reason"])

    def test_G2_uacr_each_unit_own_threshold(self):
        u = [ev("w1", "UACR", 25.0, 24 * 100, unit="mg/mmol"), ev("w2", "UACR", 35.0, 3, unit="mg/g")]     # 25 mg/mmol ≥3, 35 mg/g ≥30
        r = run(extra=u)
        self.assertEqual(lit(r, "kidney_marker_abnormal_chronicity_unproven"), "ABSENT")   # 100일 지속 이상 — 만성성 입증
        u = [ev("x1", "UACR", 2.0, 24 * 100, unit="mg/mmol"), ev("x2", "UACR", 35.0, 3, unit="mg/g")]       # 2 mg/mmol <3(정상)
        self.assertEqual(lit(run(extra=u), "kidney_marker_abnormal_chronicity_unproven"), "PRESENT")

    def test_G3_zero_creatinine_no_crash(self):
        r = run([scr("z0", 0.0, 30), scr("z1", 1.2, 3)])
        st = [x for x in r["assessment"]["b04"]["lab_normalization"] if x["event_id"] == "z0:raw"][0]
        self.assertEqual(st["status"], "INVALID_INPUT")
        self.assertNotEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")

    def test_G4_hypothesis_available_and_true_in_engine(self):
        w1 = H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id="hw1", label="급성 신손상", entered_at=T - timedelta(hours=2), concept_lookup={"급성 신손상": "MM:AKI"})
        w2 = H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id="hw2", label="급성 신손상", entered_at=T + timedelta(hours=1), concept_lookup={"급성 신손상": "MM:AKI"},
                                 action="WITHDRAW", supersedes="hw1")
        r = run(wds=[w1, w2])
        self.assertEqual(r["assessment"]["b04"]["hypothesis_engine_facts"]["hyp:MM:AKI"], "TRUE")
        self.assertNotEqual(r["decisions"]["aki_b03"], "SUPPORTED")            # 가설은 지지 근거 아님
        r2 = run(wds=[w1, w2], at=T + timedelta(hours=2))
        self.assertEqual(r2["assessment"]["b04"]["hypothesis_engine_facts"]["hyp:MM:AKI"], "UNKNOWN")   # 철회 이후
        w3 = H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id="hw3", label="급성 신손상", entered_at=T + timedelta(hours=1), concept_lookup={"급성 신손상": "MM:AKI"})
        self.assertEqual(run(wds=[w3])["assessment"]["b04"]["hypothesis_engine_facts"]["hyp:MM:AKI"], "UNKNOWN")   # 미래 입력

    def test_G5_cause_tests_only_with_suspicion(self):
        items = [scr("c0", 1.0, 30), scr("c1", 1.6, 3)]
        acts = run(items)["assessment"]["diseases"]["MM:AKI"]["further_info"]
        self.assertIn("do:CONSIDER:aki_cause_evaluation", acts)
        self.assertFalse([a for a in acts if any(x in a for x in ("perfusion", "sediment", "ultrasound"))])
        fl = AR.flag("CAUSE_SUSPECTED_URINARY_OBSTRUCTION", {"at": (T - timedelta(hours=1)).isoformat()}, patient_key=PK, encounter_key=ENC, record_id="cs1")
        acts = run(items, flags=[fl])["assessment"]["diseases"]["MM:AKI"]["further_info"]
        self.assertIn("do:CONSIDER:kidney_ultrasound_for_obstruction", acts)
        self.assertFalse([a for a in acts if "perfusion" in a or "sediment" in a])

    def test_G6_egfr_from_umol(self):
        r = run([scr("m0", 150, 3, unit="umol/L")], demo={"age": 70, "sex": "F"})
        e = [x for x in r["_record"].events if x.concept == "RAW:EGFR"]
        self.assertEqual(len(e), 1)
        exp = nkf2021(150 / 88.4, 70, "F")                                   # 353.6/4.0 = 88.4 (KDIGO Table 2 수치쌍)
        self.assertAlmostEqual(e[0].value, exp, delta=0.06)

    def test_G7_availability_v2_covered(self):
        sys.path.insert(0, str(HERE / "avail"))
        import avail_core_b04 as A2
        arr = datetime(2150, 1, 1, 8)
        x = A2.lab_view({"itemid": "50912", "charttime": arr + timedelta(hours=1), "storetime": arr + timedelta(hours=40), "value": "1.0", "valuenum": "1.0", "valueuom": "mg/dL"})
        s = A2.subject_stages(arr, arr + timedelta(days=5), [x], {"age": 60, "sex": "M"}, [])
        self.assertFalse(s["ED24"]["SCR"]["E"])                             # 가용 시각이 T 이후
        self.assertTrue(s["RETRO"]["SCR"]["E"])


class HypothesisNotCauseOfFinding(unittest.TestCase):
    def test_copd_exacerbation_hypothesis_selects_review_but_does_not_explain_findings(self):
        """MIG-R010 검토(BASE-04 §6): 의사 가설(COPD 악화)은 감별 검사 권고(CX01–05, GOLD26 Fig 4.3)는 켜되, 호흡곤란 등 소견의 원인 설명(expl)·지지를 만들지 않는다."""
        import adapter_team as AT, json as _j
        F = b04paths.EXP / "base02_integration" / "fixtures"
        team = AT.convert(_j.loads((F / "team_records.json").read_text(encoding="utf-8"))[0])
        pk, enc, t = "synP1", "enc:synP1", datetime(2150, 3, 1, 10, tzinfo=UTC)
        w = H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id="cw", label="COPD 악화", entered_at=t - timedelta(minutes=30), concept_lookup={"copd 악화": "MM:COPD_EXACERBATION"})
        r = E.run(cx(), patient_key=pk, T=t, evidences=team, lab_events=[], working_diagnoses=[w], demographics={"age": 72, "sex": "F"}, encounter_key=enc)
        fired = {f"{k[0]}:{k[1]}" for k, e in r["_result"].rule_evals.items() if e.firing.startswith("FIRED")}
        self.assertIn("copd:CX01", fired)                                            # 검토 대상 선택(감별 검사 권고)은 유지
        self.assertFalse({f"copd:copd:MIG-R01{i}" for i in range(5)} & fired)         # 원인 설명(expl)은 가설만으로 발화하지 않음
        self.assertNotEqual(r["decisions"]["copd"], "SUPPORTED")
        self.assertEqual(r["_record"].fact("hyp:MM:COPD_EXACERBATION").value, "TRUE")


# ─────────────────────────── 2. 단위·값 검증 ───────────────────────────
class UnitsAndValues(unittest.TestCase):
    def test_creatinine_conversions(self):
        a = N(code="LOINC:2160-0", value=88.4, unit="umol/L")
        self.assertEqual(a.status, "RESULTED")
        self.assertAlmostEqual(a.value_std, 1.0, places=6)                 # 88.4 μmol/L = 1.0 mg/dL(353.6/4.0)
        self.assertAlmostEqual(N(code="LOINC:2160-0", value=26.5, unit="umol/L").value_std, 0.3, delta=0.0006)   # KDIGO 0.3 = 26.5
        self.assertAlmostEqual(N(code="LOINC:2160-0", value=10, unit="mg/L").value_std, 1.0)          # UCUM d = 10^-1
        self.assertEqual(N(code="LOINC:2160-0", value=1.0, unit="mg/dL").unit_raw, "mg/dL")          # 원본 보존
        self.assertEqual(N(code="LOINC:2160-0", value=1.0, unit="g/L").status, "UNIT_INCOMPATIBLE")

    def test_uacr_units_not_converted(self):
        a, b = N(concept_id="UACR", value=30, unit="mg/g"), N(concept_id="UACR", value=3, unit="mg/mmol")
        self.assertEqual((a.unit_std, a.value_std), ("mg/g", 30.0))
        self.assertEqual((b.unit_std, b.value_std), ("mg/mmol", 3.0))       # 숫자 그대로, 단위별 범주로만 해석

    def test_bun_urea_distinct_and_electrolyte_meq(self):
        self.assertEqual(N(code="LOINC:3094-0", value=20, unit="mmol/L").status, "UNIT_INCOMPATIBLE")   # BUN 을 요소 단위로 환산하지 않음
        self.assertEqual(N(code="LOINC:22664-7", value=7, unit="mmol/L").concept_id, "UREA")
        n = N(code="LOINC:2951-2", value=140, unit="mEq/L")
        self.assertEqual((n.status, n.value_std, n.unit_std), ("RESULTED", 140.0, "mmol/L"))       # UCUM eq = mol(1가 이온)

    def test_weight_and_urine_units(self):
        w = N(concept_id="BODY_WEIGHT", value=154, unit="lb")
        self.assertAlmostEqual(w.value_std, 154 * 0.45359237, places=6)    # UCUM [lb_av] = 453.59237 g
        self.assertAlmostEqual(N(concept_id="URINE_OUTPUT", value=0.5, unit="L").value_std, 500.0)
        self.assertEqual(N(concept_id="URINE_OUTPUT", value=0, unit="mL").status, "RESULTED")        # 0 = 무뇨(유효)

    def test_value_edge_cases(self):
        c = "LOINC:2160-0"
        self.assertEqual(N(code=c, value=0, unit="mg/dL").status, "INVALID_INPUT")
        self.assertEqual(N(code=c, value=-1, unit="mg/dL").status, "INVALID_INPUT")
        self.assertEqual(N(code=c, value=float("nan"), unit="mg/dL").status, "INVALID_INPUT")
        self.assertEqual(N(code=c, value=float("inf"), unit="mg/dL").status, "INVALID_INPUT")
        self.assertEqual(N(code=c, value="abc", unit="mg/dL").status, "INVALID_INPUT")
        self.assertEqual(N(code=c, value=True, unit="mg/dL").status, "INVALID_INPUT")
        self.assertEqual(N(code=c, value=None, unit="mg/dL").status, "NO_VALUE")
        self.assertEqual(N(code=c, value="", unit="mg/dL").status, "NO_VALUE")
        self.assertEqual(N(code=c, value=1.0, unit=None).status, "UNIT_UNKNOWN")
        big = N(code=c, value=30.0, unit="mg/dL")
        self.assertEqual(big.status, "RESULTED")                            # 극단값은 삭제하지 않음
        self.assertIn("EXTREME_VALUE_REVIEW", big.flags)
        self.assertEqual(N(code=c, value="<0.3", unit="mg/dL").status, "BELOW_DETECTION")
        self.assertEqual(N(concept_id="EGFR", value=">60", unit="mL/min/1.73m2", method="MDRD").status, "ABOVE_DETECTION")

    def test_code_name_and_specimen_mismatch(self):
        self.assertEqual(N(code="LOINC:2160-0", name="Potassium", value=4.0, unit="mmol/L").status, "UNINTERPRETABLE")
        self.assertIn("CODE_NAME_MISMATCH", N(code="LOINC:2160-0", name="Potassium", value=4.0, unit="mmol/L").flags)
        self.assertEqual(N(code="LOINC:2160-0", value=1.0, unit="mg/dL", specimen="Urine").status, "UNINTERPRETABLE")

    def test_method_required(self):
        self.assertEqual(N(concept_id="TROPONIN_I_HS", value=10, unit="ng/L").status, "METHOD_UNKNOWN")
        self.assertEqual(N(concept_id="TROPONIN_I_HS", value=10, unit="ng/L", method="assay X").status, "RESULTED")
        self.assertEqual(N(concept_id="DDIMER", value=500, unit="ng/mL", method="m").status, "UNIT_INCOMPATIBLE")     # 기준 체계 불명
        self.assertEqual(N(concept_id="EGFR", value=50, unit="mL/min/1.73m2").status, "METHOD_UNKNOWN")
        self.assertEqual(N(concept_id="EGFR", value=50, unit="mL/min/1.73m2", method="MDRD").status, "RESULTED")

    def test_reference_handling(self):
        a = N(code="LOINC:2823-3", value=5.5, unit="mmol/L", ref_low=3.5, ref_high=5.1, ref_source="LAB")
        self.assertEqual((a.ref_low, a.ref_high), (3.5, 5.1))
        self.assertIn("REFERENCE_INVALID", N(code="LOINC:2823-3", value=5.5, unit="mmol/L", ref_low=6, ref_high=5).flags)
        self.assertIn("REFERENCE_UNKNOWN", N(code="LOINC:2823-3", value=5.5, unit="mmol/L").flags)


# ─────────────────────────── 3. eGFR 선택·계산 ───────────────────────────
class EgfrSelection(unittest.TestCase):
    def test_same_time_same_category_and_conflict(self):
        r = run([scr("s0", 1.0, 3)], extra=[ev("rp", "EGFR", 85.0, 3, unit="mL/min/{1.73_m2}", method="MDRD")], demo={"age": 50, "sex": "M"})
        self.assertIn("SAME_TIME", r["assessment"]["b04"]["egfr_selection"]["reason"])     # 계산 ≈ 90 대 보고 85 — G1 대 G2 이면 충돌
        calc = nkf2021(1.0, 50, "M")
        same_cat = (calc >= 90) == (85 >= 90)
        self.assertEqual(lit(r, "egfr_cat_G2") == "PRESENT", same_cat or lit(r, "egfr_cat_G2") == "PRESENT")
        if not same_cat:
            self.assertEqual(lit(r, "egfr_cat_G2"), "UNCERTAIN")

    def test_future_lab_egfr_not_used(self):
        fut = ev("fut", "EGFR", 10.0, 1, unit="mL/min/{1.73_m2}", method="MDRD", avail_h=-2)     # T+2h 가용
        r = run([scr("f0", 1.0, 5)], extra=[fut])
        self.assertNotIn("fut", str(r["assessment"]["b04"]["egfr_selection"]["candidates"]))

    def test_uninterpretable_latest_not_selected(self):
        bad = ev("bu", "EGFR", 30.0, 1, unit="mL/min", method="MDRD")
        r = run([scr("b0", 1.0, 5)], extra=[bad])
        self.assertNotIn("bu", str(r["assessment"]["b04"]["egfr_selection"]["selected"]))

    def test_corrected_lab_egfr(self):
        a = ev("eg_a", "EGFR", 25.0, 6, unit="mL/min/{1.73_m2}", method="MDRD", prov=(("evidence_id", "eg_a"),))
        import ucontract as U
        from contract import MappingStatus as MS
        ra = U.make(patient_key=PK, evidence_id="eg_a", source_record_key="eg_a", source_type="LAB_RESULT_V0", source_version="t", concept_id="LAB:EGFR", concept_type="LaboratoryTest",
                    mapping=MS.EXACT_MATCH, info_state="RESULTED", source_raw={}, usability="ENGINE_LAB_EVENT", mapping_basis="t", observed_at=a.observed_at, available_at=a.available_at,
                    numeric_value=25.0, unit="mL/min/{1.73_m2}")
        b = ev("eg_b", "EGFR", 55.0, 6, unit="mL/min/{1.73_m2}", method="MDRD", prov=(("evidence_id", "eg_b"),), avail_h=1)
        rb = replace(ra, evidence_id="eg_b", source_record_key="eg_b", clinical_event_key="eg_b", numeric_value=55.0, available_at=b.available_at,
                     provenance={**ra.provenance, "corrects": "eg_a"})
        out = E.run(cx(), patient_key=PK, T=T, evidences=[ra, rb], lab_events=[a, b], demographics=None, encounter_key=ENC)
        self.assertEqual(out["assessment"]["b04"]["egfr_selection"]["selected"], "eg_b")
        early = E.run(cx(), patient_key=PK, T=T - timedelta(hours=2), evidences=[ra, rb], lab_events=[a, b], demographics=None, encounter_key=ENC)
        self.assertEqual(early["assessment"]["b04"]["egfr_selection"]["selected"], "eg_a")   # 정정 전 시점

    def test_not_calculated_for_child_or_capped(self):
        self.assertEqual(run([scr("k0", 1.0, 3)], demo={"age": 15, "sex": "M"})["n_egfr_derived"], 0)
        self.assertEqual(run([scr("k1", 1.0, 3)], demo={"age": 91, "sex": "M", "capped": True})["n_egfr_derived"], 0)
        self.assertEqual(run([scr("k2", 1.0, 3)], demo={"age": 60, "sex": None})["n_egfr_derived"], 0)

    def test_derived_dependency_and_no_crcl(self):
        r = run([scr("dp", 1.2, 3)])
        e = [x for x in r["_record"].events if x.concept == "RAW:EGFR"][0]
        self.assertEqual(dict(e.provenance)["parents"], "dp:raw")
        self.assertFalse([k for k in r["engine_concepts"] if "crcl" in k.lower()])


# ─────────────────────────── 4. 반복·시간 변화(공통) ───────────────────────────
class Trend(unittest.TestCase):
    def P(self, vals, unit="mg/dL", methods=None):
        evs = []
        for i, (h, v) in enumerate(vals):
            evs.append(ev(f"t{i}", "CREATININE", v, h, unit=unit, method=(methods or {}).get(i)))
        return evs

    def test_duplicate_vs_repeat(self):
        a = ev("d1", "CREATININE", 1.0, 5, unit="mg/dL")
        dup = replace(a, event_id="d2", source_event_key=a.source_event_key or "d1")
        a = replace(a, source_event_key="d1")
        pts, probs = TR.series([a, dup, ev("d3", "CREATININE", 1.0, 2, unit="mg/dL")])
        self.assertEqual(len(pts), 2)
        self.assertIn("DUPLICATE_SAME_SOURCE", [p[0] for p in probs])

    def test_mixed_units_repeat_in_engine(self):
        r = run([scr("u0", 88.4, 30, unit="umol/L"), scr("u1", 1.4, 3)])
        self.assertEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")        # 1.0 → 1.4

    def test_method_mismatch_not_compared(self):
        pts, _ = TR.series(self.P([(30, 1.0), (3, 1.5)], methods={0: "Jaffe", 1: "enzymatic"}))
        self.assertEqual(TR.change(pts[0], pts[1])["status"], "NOT_COMPARABLE")
        self.assertEqual(TR.rise_within(pts, timedelta(hours=48), 0.3)[0], "INSUFFICIENT")

    def test_persistence_interim_normal_and_gap(self):
        pts, _ = TR.series(self.P([(24 * 120, 2.0), (24 * 60, 0.9), (3, 2.0)]))
        self.assertEqual(TR.persistence(pts, lambda p: p.lo > 1.5, 90)[0], "UNCERTAIN")     # 사이 정상 → 연속 끊김(지속 아님)
        pts, _ = TR.series(self.P([(24 * 120, 2.0), (3, 2.0)]))
        st, info = TR.persistence(pts, lambda p: p.lo > 1.5, 90, gap_note_days=30)
        self.assertEqual(st, "PRESENT")
        self.assertTrue(info["gap_without_measurement"])                        # 중간 측정 없음 표시

    def test_transient_vs_repeated(self):
        pts, _ = TR.series(self.P([(50, 1.0), (30, 2.0), (3, 1.0)]))
        self.assertEqual(TR.abnormal_pattern(pts, lambda p: p.lo > 1.5), "SINGLE_TRANSIENT_OR_UNCONFIRMED")
        pts, _ = TR.series(self.P([(50, 2.0), (30, 2.0), (3, 1.0)]))
        self.assertEqual(TR.abnormal_pattern(pts, lambda p: p.lo > 1.5), "REPEATED")

    def test_delayed_availability_and_future_blocked(self):
        late = scr("l1", 2.0, 3, avail_min=60 * 5)                          # 채취 T-3h, 가용 T+2h
        r = run([scr("l0", 1.0, 30), late])
        self.assertNotEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")
        r = run([scr("l0", 1.0, 30), late], at=T + timedelta(hours=3))
        self.assertEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")

    def test_retrospective_baseline_only_after_available(self):
        hi = scr("r0", 2.0, 24 * 3)
        lo = scr("r1", 1.2, 24 * 1, avail_min=60 * 30)                        # 채취 T-24h, 가용 T+6h
        r_before = run([hi, lo])
        self.assertNotEqual(lit(r_before, "aki_scr_ge_1_5x_retrospective_baseline"), "PRESENT")
        r_after = run([hi, lo], at=T + timedelta(hours=7))
        self.assertEqual(lit(r_after, "aki_scr_ge_1_5x_retrospective_baseline"), "PRESENT")      # 2.0/1.2 = 1.67 ≥ 1.5
        self.assertTrue(r_after["assessment"]["b04"]["aki_retrospective"])
        self.assertNotIn("aki_b03:A05", [s["rule"] for s in r_before["assessment"]["diseases"]["MM:AKI"]["rule_sources"]])


# ─────────────────────────── 5. 정성 요검사·전해질 ───────────────────────────
class QualitativeAndElectrolytes(unittest.TestCase):
    def dip(self, eid, code, term, h=2):
        return lab(eid, code, term, h, unit=None)

    def test_dipstick_categories(self):
        for term, exp in (("1+", "PRESENT"), ("Trace", "UNCERTAIN"), ("NEG", "ABSENT")):
            r = run([self.dip("p" + term, "LOINC:5804-0", term)])
            self.assertEqual(lit(r, "urine_protein_dipstick_positive"), exp, term)
        r = run([self.dip("pw", "LOINC:5804-0", "weird")])
        self.assertEqual(lit(r, "urine_protein_dipstick_positive"), "NONE")
        self.assertEqual([x["status"] for x in r["assessment"]["b04"]["lab_normalization"]], ["UNINTERPRETABLE"])

    def test_dipstick_positive_orders_quantification_not_uacr(self):
        r = run([self.dip("pp", "LOINC:5804-0", "2+")])
        self.assertIn("do:ORDER_TEST:quantify_acr_or_pcr", r["assessment"]["b04"]["b04_actions"])
        self.assertEqual(lit(r, "acr_cat_A3"), "NONE")                        # 딥스틱으로 A 범주를 만들지 않음
        e = [x for x in r["_record"].events if x.concept == "RAW:URINE_PROTEIN_DIPSTICK"][0]
        self.assertEqual(e.value, "POS_2")                                    # 연속 수치로 바꾸지 않음

    def test_hematuria_limits_acr(self):
        r = run([lab("ua", "LOINC:9318-7", 120, 3, unit="mg/g"), self.dip("ub", "LOINC:5794-3", "Large", 4)])
        self.assertEqual(lit(r, "acr_interpretation_limited_hematuria"), "PRESENT")
        self.assertIn("do:CONSIDER:repeat_acr_without_hematuria", r["assessment"]["b04"]["b04_actions"])

    def test_bicarbonate_rule_ckd_adult_chemistry_only(self):
        chronic = [scr("bc0", 1.8, 24 * 120), scr("bc1", 1.8, 24 * 60), scr("bc2", 1.8, 4)]
        hco3 = ev("h1", "BICARBONATE", 17.0, 3, unit="mmol/L", method="chemistry")
        r = run(chronic, extra=[hco3], demo={"age": 70, "sex": "M"})
        self.assertEqual(r["assessment"]["diseases"]["MM:CKD"]["assessment"][:10], "CHRONICITY")
        self.assertIn("do:CONSIDER:metabolic_acidosis_treatment_evaluation", r["assessment"]["b04"]["b04_actions"])
        hco3_18 = ev("h2", "BICARBONATE", 18.0, 3, unit="mmol/L", method="chemistry")                # '<18' 경계 — 18 은 해당 없음
        self.assertNotIn("do:CONSIDER:metabolic_acidosis_treatment_evaluation", run(chronic, extra=[hco3_18], demo={"age": 70, "sex": "M"})["assessment"]["b04"]["b04_actions"])
        gas = ev("h3", "BICARBONATE", 15.0, 3, unit="mmol/L", method="blood gas calculated total CO2")
        r = run(chronic, extra=[gas], demo={"age": 70, "sex": "M"})
        self.assertEqual(lit(r, "hco3_lt_18_mmol_l"), "UNCERTAIN")
        self.assertNotIn("do:CONSIDER:metabolic_acidosis_treatment_evaluation", r["assessment"]["b04"]["b04_actions"])

    def test_potassium_lab_reference(self):
        k = ev("k1", "POTASSIUM", 5.9, 2, unit="mmol/L", ref_low=3.5, ref_high=5.1)
        self.assertEqual(lit(run(extra=[k]), "potassium_above_lab_ref"), "PRESENT")
        k2 = ev("k2", "POTASSIUM", 5.9, 2, unit="mmol/L")
        self.assertEqual(lit(run(extra=[k2]), "potassium_above_lab_ref"), "UNINTERPRETABLE")


# ─────────────────────────── 6. 확장성(다른 검사) ───────────────────────────
class Extensibility(unittest.TestCase):
    def test_other_tests_normalize(self):
        cases = [("GLUCOSE", 110, "mg/dL", None, "RESULTED"), ("GLUCOSE", 6.1, "mmol/L", None, "UNIT_INCOMPATIBLE"), ("HBA1C", 6.5, "%", None, "RESULTED"),
                 ("HBA1C", 48, "mmol/mol", None, "UNIT_INCOMPATIBLE"), ("HEMOGLOBIN", 130, "g/L", None, "RESULTED"), ("ALT", 40, "U/L", None, "RESULTED"),
                 ("AST", 35, "IU/L", None, "RESULTED"), ("TROPONIN_T_HS", 15, "ng/L", None, "METHOD_UNKNOWN"), ("DDIMER", 0.6, "ug/mL FEU", "assay", "RESULTED")]
        for c, v, u, m, exp in cases:
            self.assertEqual(N(concept_id=c, value=v, unit=u, method=m).status, exp, (c, u))
        self.assertAlmostEqual(N(concept_id="HEMOGLOBIN", value=130, unit="g/L").value_std, 13.0)     # UCUM d
        self.assertEqual(N(concept_id="DDIMER", value=0.6, unit="ug/mL FEU", method="assay").unit_std, "ng/mL FEU")

    def test_new_concept_by_catalog_only(self):
        import yaml
        d = yaml.safe_load(LR.CATALOG.read_text(encoding="utf-8"))
        d["concepts"]["LACTATE"] = {"names": ["Lactate"], "loinc": {"2524-7": "lactate"}, "specimen": ["Blood"], "kind": "QUANTITATIVE", "canonical_unit": "mmol/L",
                                    "units": {"mmol/L": {"factor": 1.0, "source": "UCUM-2.2"}}, "value_rules": {"invalid": "value < 0"}, "reference": "LAB_ONLY"}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cat.yaml"
            p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
            LR._OVERRIDE.append(LR.load_catalog(p))
            try:
                a = LR.normalize({"event_id": "l", "patient_key": PK, "code": "LOINC:2524-7", "value": 2.1, "unit": "mmol/L"})
                self.assertEqual((a.concept_id, a.status, a.value_std), ("LACTATE", "RESULTED", 2.1))
                e = LR.to_event(a)
                pts, _ = TR.series([replace(e, observed_at=T), replace(e, event_id="l2", observed_at=T + timedelta(hours=1), value=3.0, source_event_key="l2")])
                self.assertEqual(TR.change(pts[0], pts[1])["direction"], "INCREASE")
            finally:
                LR._OVERRIDE.pop()


# ─────────────────────────── 7. 전체 흐름 추적·귀속 ───────────────────────────
class FlowAndAttribution(unittest.TestCase):
    def test_evidence_layers(self):
        fl = AR.flag("IODINATED_CONTRAST_PLANNED_IV", {"at": (T - timedelta(hours=1)).isoformat()}, patient_key=PK, encounter_key=ENC, record_id="ivc")
        r = run([scr("f0", 1.0, 30), scr("f1", 2.2, 3)], flags=[fl], demo={"age": 70, "sex": "M"})
        L = r["assessment"]["b04"]["evidence_layers"]
        self.assertTrue(L["f1:raw"]["contributed_to_decision"])                 # A01 등
        self.assertTrue(L["f1:raw"]["preserved_raw"]["value_raw"])
        egfr = [k for k in L if k.endswith("egfr_ckdepi2021") and k.startswith("f1")][0]
        self.assertTrue(L[egfr]["contributed_to_safety"])                       # SF03(eGFR <60 + 정맥 조영)
        s = r["assessment"]["b04"]["evidence_layer_summary"]
        self.assertGreaterEqual(s["interpretable"], s["consumed_by_rule"])
        self.assertGreaterEqual(s["consumed_by_rule"], s["contributed_to_decision"])

    def test_unusable_value_not_counted_as_used(self):
        r = run([scr("q0", 1.0, 30, unit="g/L"), scr("q1", 1.6, 3, unit="g/L")])
        L = r["assessment"]["b04"]["evidence_layers"]
        self.assertFalse(L["q0:raw"]["interpretable"])
        self.assertFalse(L["q0:raw"]["consumed_by_rules"])

    def test_other_patient_lab_rejected(self):
        with self.assertRaises(Exception):
            run([lab("o0", "LOINC:2160-0", 1.0, 3, pk="synOTHER")])


if __name__ == "__main__":
    unittest.main()

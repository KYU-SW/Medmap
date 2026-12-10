"""BASE-03 시험(합성 입력만, 실데이터 없음). 기대값은 지침 원문 수치를 시험 안에 직접 적거나(expected_from_guideline.yaml) 독립 계산으로 만든다 —
구현 파라미터 파일(renal_modules_v2.yaml parameters)·구현 함수를 정답 생성에 쓰지 않는다."""
from __future__ import annotations

import copy
import math
import os
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b03paths  # noqa: E402,F401
import adapter_lab as AL  # noqa: E402
import adapter_mimic as AM  # noqa: E402
import adapter_renal as AR  # noqa: E402
import bridge as B  # noqa: E402
import cases_b03 as C  # noqa: E402
import engine_b03 as E  # noqa: E402
import hypothesis as H  # noqa: E402
import kmod_v2 as KM  # noqa: E402
import merge as MG  # noqa: E402
from contract import PermittedUse as PU  # noqa: E402

UTC = timezone.utc
T0 = C.T0
PK, ENC = "synB3", "enc:synB3"
EXPECT = yaml.safe_load((HERE / "tests" / "expected_from_guideline.yaml").read_text(encoding="utf-8"))["cases"]
# 지침 원문 수치(시험에 직접 기록 — KDIGO AKI 2012 Rec 2.1.1·Table 2, KDIGO CKD 2024 pdf 11)
G_TABLE = (("G1", 90, None), ("G2", 60, 90), ("G3a", 45, 60), ("G3b", 30, 45), ("G4", 15, 30), ("G5", None, 15))
_CX = None


def cx():
    global _CX
    if _CX is None:
        _CX = E.context()
    return _CX


def egfr_nkf_2021(scr, age, sex):
    """NKF CKD-EPI 2021 식 독립 구현(NKF 페이지 계수: 142, κ 0.7/0.9, α −0.241/−0.302, −1.200, 0.9938^Age, 여성 1.012)."""
    k, a = (0.7, -0.241) if sex == "F" else (0.9, -0.302)
    v = 142 * min(scr / k, 1) ** a * max(scr / k, 1) ** -1.200 * 0.9938 ** age
    return v * (1.012 if sex == "F" else 1)


def g_of(v):
    for g, lo, hi in G_TABLE:
        if (lo is None or v >= lo) and (hi is None or v < hi):
            return g


def scr(rid, v, at, unit="mg/dL", avail=None, pk=PK, **extra):
    d = {"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": v, "unit": unit, "collected_at": at.isoformat(),
         "result_available_at": (avail or at + timedelta(minutes=30)).isoformat(), "source": "EHR_LAB", **extra}
    return AL.convert(d, patient_key=pk, encounter_key=ENC, record_id=rid)


def run(items, T=T0, wds=(), demo=None, flags=(), enc=ENC):
    evs = [e for e, _ in items] + [e for e, _ in flags]
    labs = [v for _, v in items if v is not None] + [v for _, v in flags]
    return E.run(cx(), patient_key=PK, T=T, evidences=evs, lab_events=labs, working_diagnoses=list(wds), demographics=demo or {"age": 65, "sex": "M"},
                 encounter_key=enc)


def lit(r, name):
    return r["assessment"]["interp_literals"].get(name, ("NONE",))[0]


def aki(r):
    return r["assessment"]["diseases"]["MM:AKI"]


def ckd(r):
    return r["assessment"]["diseases"]["MM:CKD"]


def code_aki(a):
    s = a["assessment"]
    return "MET" if s == "CRITERIA_MET" else "NOT_MET_OBSERVED" if s.startswith("CRITERIA_NOT_MET") else "PARTIAL_NOT_MET" if s.startswith("OBSERVED_CRITERIA_NOT_MET") else "INSUFFICIENT"


def code_ckd(c):
    s = c["assessment"]
    return "MET" if s.startswith("CHRONICITY") else "UNPROVEN" if s.startswith("ABNORMAL") else "NOT_MET" if s.startswith("CRITERIA_NOT_MET") else "INSUFFICIENT"


def wdi(iid, at, label="급성 신손상", action="SET", sup=None, pk=PK, enc=ENC):
    return H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id=iid, label=label, entered_at=at, concept_lookup=C.LOOKUP, action=action, supersedes=sup)


# ───────────────────────────── 1. BASE-02 결함 수정 ─────────────────────────────
class Base02Defects(unittest.TestCase):
    def test_D1_future_withdraw_does_not_affect_past(self):
        ws = [wdi("w1", T0 - timedelta(hours=1)), wdi("w2", T0 + timedelta(hours=1), action="WITHDRAW", sup="w1")]
        r = run([], wds=ws)
        self.assertIn("hyp:MM:AKI|PHYSICIAN", r["hypotheses_in_record"])
        r2 = run([], T=T0 + timedelta(hours=2), wds=ws)
        self.assertNotIn("hyp:MM:AKI|PHYSICIAN", r2["hypotheses_in_record"])

    def test_D1b_future_hypothesis_excluded_without_abort(self):
        r = run([], wds=[wdi("w9", T0 + timedelta(hours=1))])
        self.assertEqual(r["hypotheses_in_record"], [])
        self.assertIn(("w9", "ENTERED_AFTER_AS_OF"), r["wd_skipped"])

    def test_D2_correction_unknown_at_T_keeps_old_value(self):
        a = scr("a", 1.0, T0 - timedelta(hours=30))
        b0 = scr("b", 1.5, T0 - timedelta(hours=4))
        bc = scr("bc", 1.1, T0 - timedelta(hours=4), avail=T0 + timedelta(hours=1))
        bc = (replace(bc[0], provenance={**bc[0].provenance, "corrects": "b"}), bc[1])
        r = run([a, b0, bc])
        self.assertEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")          # 1.0→1.5 — 정정은 아직 모름
        r2 = run([a, b0, bc], T=T0 + timedelta(hours=2))
        self.assertEqual(lit(r2, "aki_scr_rise_ge_0_3_48h"), "ABSENT")          # 1.0→1.1
        self.assertIn("b", r2["lab_audit"]["dropped_merged_or_corrected"])
        kept, rep = MG.assemble(PK, [a[0], b0[0], bc[0]], as_of=T0)
        self.assertIn(("b", "bc", "CORRECTION_AFTER_AS_OF_IGNORED"), rep["corrections"])

    def test_D2b_correction_time_unknown_holds_target(self):
        a = scr("a", 1.0, T0 - timedelta(hours=30))
        b0 = scr("b", 1.5, T0 - timedelta(hours=4))
        bc = scr("bc", 1.1, T0 - timedelta(hours=4))
        bc = (replace(bc[0], available_at=None, provenance={**bc[0].provenance, "corrects": "b"}), bc[1])
        kept, rep = MG.assemble(PK, [a[0], b0[0], bc[0]], as_of=T0)
        self.assertIn(("b", "bc", "CORRECTION_TIME_UNKNOWN_TARGET_HELD"), rep["corrections"])
        self.assertNotIn("b", {e.evidence_id for e in MG.active_for_engine(kept)})
        self.assertIn("b", {e.evidence_id for e in kept})                       # 삭제 아님

    def test_D3_duplicate_report_single_lab_event(self):
        a = scr("r1", 1.0, T0 - timedelta(hours=30))
        d1 = scr("r2", 1.5, T0 - timedelta(hours=4))
        d2 = scr("r3", 1.5, T0 - timedelta(hours=4))                          # 같은 검체(같은 채취 시각·검사) 다른 보고
        r = run([a, d1, d2])
        self.assertEqual(r["lab_audit"]["dropped_merged_or_corrected"], ["r3"])
        pts = r["extra_report"].series["scr_points"]
        self.assertEqual(len(pts), 2)

    def test_D4_same_specimen_vs_real_repeat(self):
        k1 = scr("x1", 1.2, T0 - timedelta(hours=5))
        k2 = scr("x2", 1.2, T0 - timedelta(hours=5))
        k3 = scr("x3", 1.2, T0 - timedelta(hours=3))
        self.assertEqual(k1[0].clinical_event_key, k2[0].clinical_event_key)
        self.assertNotEqual(k1[0].clinical_event_key, k3[0].clinical_event_key)
        kept, rep = MG.assemble(PK, [k1[0], k2[0], k3[0]], as_of=T0)
        self.assertEqual(len(kept), 2)
        self.assertEqual(rep["repeated_measurements"], [("LAB:CREATININE", 2)])
        s1 = scr("y1", 1.2, T0 - timedelta(hours=5), specimen_id="ACC-1")
        s2 = scr("y2", 1.2, T0 - timedelta(hours=3), specimen_id="ACC-1")      # 검체 번호가 같으면 시각이 달라도 같은 검체
        self.assertEqual(s1[0].clinical_event_key, s2[0].clinical_event_key)

    def test_D5_hypothesis_patient_and_visit(self):
        with self.assertRaises(MG.PatientMixError):
            run([], wds=[wdi("o1", T0 - timedelta(hours=1), pk="synOTHER")])
        r = run([], wds=[wdi("o2", T0 - timedelta(hours=1), enc="enc:OTHER")])
        self.assertEqual(r["hypotheses_in_record"], [])
        self.assertIn(("o2", "OTHER_ENCOUNTER_NOT_CURRENT_HYPOTHESIS"), r["wd_skipped"])

    def test_D6_mimic_adapter_engine_connection(self):
        from md04.patient import Event
        evs = [Event(f"m{i}", PK, "RAW:CREATININE", "PRESENT", kind="LAB", observed_at=t, available_at=t + timedelta(minutes=50), value=v, unit="mg/dL",
                     source_doc="labevents", source_event_key=f"le{i}", provenance=(("lab_concept", "CREATININE"), ("source_row_key", f"le{i}")))
               for i, (t, v) in enumerate(((T0 - timedelta(hours=30), 1.0), (T0 - timedelta(hours=3), 1.6)))]
        r1 = [AM.event_to_r1(e) for e in evs]
        r = E.run(cx(), patient_key=PK, T=T0, evidences=r1, lab_events=[], demographics={"age": 65, "sex": "M"})
        self.assertEqual(sorted(r["lab_audit"]["derived_from_mimic_evidence"]), ["mimic:m0", "mimic:m1"])
        self.assertEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")
        self.assertEqual(r["decisions"]["aki_b03"], "SUPPORTED")


# ───────────────────────────── 2. 합성 사례 A~J ─────────────────────────────
class CasesAJ(unittest.TestCase):
    def check(self, key):
        case = C.CASES[key]
        evs, labs, ws = C.build(case, PK, ENC)
        for off, exp in EXPECT[key]["T_offsets_h"].items():
            T = T0 - timedelta(hours=float(off))
            r = E.run(cx(), patient_key=PK, T=T, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=case["demo"], encounter_key=ENC)
            a, c = aki(r), ckd(r)
            with self.subTest(case=key, T=off):
                if "aki" in exp:
                    self.assertEqual(code_aki(a), exp["aki"], a)
                if "aki_stage" in exp:
                    self.assertEqual(a["severity"]["stage_at_least"], exp["aki_stage"])
                for k, litn in (("scr_rise_48h", "aki_scr_rise_ge_0_3_48h"), ("scr_ratio_7d", "aki_scr_ge_1_5x_baseline_7d"), ("uo_6h", "aki_uo_lt_0_5_6h"),
                                ("scr_stage_ge_2", "aki_scr_stage_ge_2"), ("uo_24h_lt_0_3", "aki_uo_lt_0_3_24h"), ("steady", "scr_not_steady_state")):
                    if k in exp:
                        self.assertEqual(lit(r, litn), exp[k], k)
                if "ckd" in exp:
                    self.assertEqual(code_ckd(c), exp["ckd"], c)
                if "ckd_g" in exp:
                    self.assertEqual(c["gfr_category"], exp["ckd_g"])
                if exp.get("ckd_g_from_independent_egfr"):
                    last = max((it for it in case["items"] if it["kind"] == "LAB" and it["obs"]["test_code"] == "LOINC:2160-0"), key=lambda x: x["obs"]["collected_at"])
                    g = g_of(egfr_nkf_2021(last["obs"]["value"], case["demo"]["age"], case["demo"]["sex"]))
                    self.assertEqual(c["gfr_category"], [g])
                if "ckd_a" in exp:
                    self.assertEqual(c["albuminuria_category"], [exp["ckd_a"]])
                if "recent_aki_review" in exp:
                    self.assertTrue(c["other_conditions_to_review"])
                if exp.get("uacr_order"):
                    self.assertIn("do:ORDER_TEST:urine_albumin_creatinine_ratio", c["further_info"])
                if exp.get("unit_issue"):
                    self.assertTrue(any(x[0] == "SCR_UNIT_UNUSABLE" for x in r["assessment"]["interp_issues"]))
                if "hyp_in_engine" in exp:
                    self.assertEqual("hyp:MM:AKI|PHYSICIAN" in r["hypotheses_in_record"], exp["hyp_in_engine"])
                # 출력 항목 존재(요구 §7)
                for f in ("criteria_applied", "supporting", "not_met_observed", "unknown", "severity", "other_conditions_to_review", "further_info", "rule_sources"):
                    self.assertIn(f, a)

    def test_A(self): self.check("A")
    def test_B(self): self.check("B")
    def test_C(self): self.check("C")
    def test_D(self): self.check("D")
    def test_E(self): self.check("E")
    def test_F(self): self.check("F")
    def test_G(self): self.check("G")
    def test_H(self): self.check("H")
    def test_I(self): self.check("I")
    def test_J(self): self.check("J")


# ───────────────────────────── 3. 경계값·시간 ─────────────────────────────
class Boundaries(unittest.TestCase):
    def pair(self, v0, v1, dt, unit="mg/dL"):
        return run([scr("b0", v0, T0 - dt - timedelta(hours=1)), scr("b1", v1, T0 - timedelta(hours=1), unit=unit)])

    def test_abs_rise_0_3(self):
        for v1, exp in ((1.29, "ABSENT"), (1.3, "PRESENT"), (1.31, "PRESENT")):          # Rec 2.1.1 '≥0.3'
            self.assertEqual(lit(self.pair(1.0, v1, timedelta(hours=24)), "aki_scr_rise_ge_0_3_48h"), exp, v1)
        self.assertEqual(lit(self.pair(0.4, 0.7, timedelta(hours=24)), "aki_scr_rise_ge_0_3_48h"), "PRESENT")   # 부동소수 0.7−0.4

    def test_48h_window(self):
        for dt, exp in ((timedelta(hours=47, minutes=59), "PRESENT"), (timedelta(hours=48), "PRESENT"), (timedelta(hours=48, minutes=1), "UNCERTAIN")):
            self.assertEqual(lit(self.pair(1.0, 1.4, dt), "aki_scr_rise_ge_0_3_48h"), exp, dt)

    def test_ratio_1_5_and_7d(self):
        for v1, exp in ((1.49, "ABSENT"), (1.5, "PRESENT")):                            # '≥1.5 times baseline'
            self.assertEqual(lit(self.pair(1.0, v1, timedelta(days=3)), "aki_scr_ge_1_5x_baseline_7d"), exp, v1)
        self.assertEqual(lit(self.pair(0.8, 1.2, timedelta(days=3)), "aki_scr_ge_1_5x_baseline_7d"), "PRESENT")   # 1.2/0.8 부동소수
        self.assertEqual(lit(self.pair(1.0, 1.6, timedelta(days=7)), "aki_scr_ge_1_5x_baseline_7d"), "PRESENT")
        r = self.pair(1.0, 1.6, timedelta(days=7, minutes=1))
        self.assertEqual(lit(r, "aki_scr_ge_1_5x_baseline_7d"), "UNCERTAIN")              # 7일보다 오래된 기저치 — 발생 시점 추정 필요
        self.assertIn("BASELINE_OLDER_THAN_7D", r["assessment"]["interp_literals"]["aki_scr_ge_1_5x_baseline_7d"][1])

    def test_scr_stage_ratio(self):
        for v1, s2, s3 in ((1.99, "ABSENT", "ABSENT"), (2.0, "PRESENT", "ABSENT"), (2.99, "PRESENT", "ABSENT"), (3.0, "PRESENT", "PRESENT")):   # Table 2
            r = self.pair(1.0, v1, timedelta(days=3))
            self.assertEqual((lit(r, "aki_scr_stage_ge_2"), lit(r, "aki_scr_stage_ge_3")), (s2, s3), v1)
            self.assertEqual(aki(r)["severity"]["stage_at_least"], 3 if s3 == "PRESENT" else 2 if s2 == "PRESENT" else 1)

    def test_scr_4_0_requires_definition(self):
        r = self.pair(3.6, 4.0, timedelta(hours=20))            # 0.4 상승 + 4.0 → 3단계(pdf 24)
        self.assertEqual(aki(r)["severity"]["stage_at_least"], 3)
        r = self.pair(4.0, 4.1, timedelta(hours=20))            # 4.1 이지만 0.1 상승·1.03배 — 정의 미충족 → AKI 아님
        self.assertIsNone(aki(r)["severity"]["stage_at_least"])
        self.assertNotEqual(code_aki(aki(r)), "MET")

    def test_uo_boundaries(self):
        def uo(hours, ml_h, kg=70.0):
            items = [scr("u_c", 1.0, T0 - timedelta(days=1))]
            items.append(AR.weight({"measured_at": (T0 - timedelta(days=1)).isoformat(), "value": kg, "unit": "kg"}, patient_key=PK, encounter_key=ENC, record_id="u_w"))
            for i in range(int(hours * 2)):
                s = T0 - timedelta(hours=hours) + timedelta(minutes=30 * i)
                items.append(AR.urine_output({"interval_start": s.isoformat(), "interval_end": (s + timedelta(minutes=30)).isoformat(), "volume_ml": ml_h / 2},
                                             patient_key=PK, encounter_key=ENC, record_id=f"u{i}"))
            return run(items)
        self.assertEqual(lit(uo(6, 34.9), "aki_uo_lt_0_5_6h"), "PRESENT")      # 34.9/70 = 0.4986 < 0.5, 6시간
        self.assertEqual(lit(uo(6, 35.0), "aki_uo_lt_0_5_6h"), "ABSENT")       # 0.5 는 '<0.5' 아님
        self.assertEqual(lit(uo(5.5, 20), "aki_uo_lt_0_5_6h"), "UNCERTAIN")    # 기록 5.5시간 — 미충족 아님
        r = uo(12, 20)
        self.assertEqual((lit(r, "aki_uo_lt_0_5_12h"), lit(r, "aki_uo_lt_0_3_24h")), ("PRESENT", "UNCERTAIN"))
        self.assertEqual(lit(uo(12, 0), "aki_uo_anuria_12h"), "PRESENT")

    def test_uo_gap_breaks_contiguity(self):
        items = [scr("g_c", 1.0, T0 - timedelta(days=1)),
                 AR.weight({"measured_at": (T0 - timedelta(days=1)).isoformat(), "value": 70, "unit": "kg"}, patient_key=PK, encounter_key=ENC, record_id="g_w")]
        for i, h in enumerate((8, 7, 6, 4, 3, 2)):                              # 5~4 시간 전 기록 없음
            s = T0 - timedelta(hours=h)
            items.append(AR.urine_output({"interval_start": s.isoformat(), "interval_end": (s + timedelta(hours=1)).isoformat(), "volume_ml": 10},
                                         patient_key=PK, encounter_key=ENC, record_id=f"g{i}"))
        self.assertEqual(lit(run(items), "aki_uo_lt_0_5_6h"), "UNCERTAIN")

    def test_gfr_and_acr_categories(self):
        import renal_interp as RI
        p = RI.params()
        for v, g in ((90, "G1"), (89.9, "G2"), (60, "G2"), (59.9, "G3a"), (45, "G3a"), (44.9, "G3b"), (30, "G3b"), (29.9, "G4"), (15, "G4"), (14.9, "G5")):
            self.assertEqual(RI._cat(v, p["gfr_categories"]), g, v)
            self.assertEqual(g_of(v), g)
        for v, a in ((29.9, "A1"), (30, "A2"), (300, "A2"), (300.1, "A3")):
            self.assertEqual(RI._cat_acr(v, p["acr_categories_mg_g"]), a, v)
        for v, a in ((2.9, "A1"), (3, "A2"), (30, "A2"), (30.1, "A3")):
            self.assertEqual(RI._cat_acr(v, p["acr_categories_mg_mmol"]), a, v)

    def test_chronicity_90_days(self):
        for days, exp in ((89, "UNPROVEN"), (90, "MET")):
            r = run([scr("p0", 1.8, T0 - timedelta(days=days, hours=1)), scr("p1", 1.8, T0 - timedelta(hours=1))], demo={"age": 70, "sex": "M"})
            self.assertEqual(code_ckd(ckd(r)), exp, days)


# ───────────────────────────── 4. 누락·단위·반복·충돌·혼입 ─────────────────────────────
class DataQuality(unittest.TestCase):
    def test_missing_uo_not_normal(self):
        r = run([scr("m0", 1.0, T0 - timedelta(hours=30)), scr("m1", 1.1, T0 - timedelta(hours=3))])
        self.assertEqual(lit(r, "aki_uo_lt_0_5_6h"), "NONE")
        self.assertNotEqual(code_aki(aki(r)), "NOT_MET_OBSERVED")             # 소변량 미확인 → 전체 미충족 판정 금지
        self.assertTrue(any("소변량" in u for u in aki(r)["unknown"]))

    def test_weight_missing(self):
        items = [scr("wm_c", 1.0, T0 - timedelta(days=1))]
        for i in range(8):
            s = T0 - timedelta(hours=8 - i)
            items.append(AR.urine_output({"interval_start": s.isoformat(), "interval_end": (s + timedelta(hours=1)).isoformat(), "volume_ml": 5},
                                         patient_key=PK, encounter_key=ENC, record_id=f"w{i}"))
        r = run(items)
        self.assertEqual(lit(r, "aki_uo_lt_0_5_6h"), "UNCERTAIN")

    def test_wrong_unit_not_used_and_not_negative(self):
        r = run([scr("u0", 1.0, T0 - timedelta(hours=30)), scr("u1", 1.2, T0 - timedelta(hours=3), unit="g/L")])
        self.assertNotEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "ABSENT")
        r = run([scr("u0", 1.0, T0 - timedelta(hours=30)), scr("u1", 1.2, T0 - timedelta(hours=3), unit=None)])
        self.assertNotEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")

    def test_same_time_conflict(self):
        a = scr("s0", 1.0, T0 - timedelta(hours=30))
        b1 = scr("s1", 1.2, T0 - timedelta(hours=3))
        b2 = scr("s2", 1.5, T0 - timedelta(hours=3))                           # 같은 검체 키, 다른 값
        r = run([a, b1, b2])
        self.assertEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "UNCERTAIN")
        self.assertTrue(any(x[0] == "SCR_SAME_TIME_CONFLICT" for x in r["assessment"]["interp_issues"]))
        self.assertTrue(r["merge_report"]["same_event_divergent"])

    def test_repeat_measurements_all_used(self):
        r = run([scr(f"rp{i}", v, T0 - timedelta(hours=h)) for i, (v, h) in enumerate(((1.0, 40), (1.1, 30), (1.2, 20), (1.35, 5)))])
        self.assertEqual(len(r["extra_report"].series["scr_points"]), 4)
        self.assertEqual(lit(r, "aki_scr_rise_ge_0_3_48h"), "PRESENT")         # 1.0(40h) → 1.35(5h): 35시간 0.35

    def test_future_result_not_used(self):
        r = run([scr("f0", 1.0, T0 - timedelta(hours=30)), scr("f1", 2.0, T0 - timedelta(hours=1), avail=T0 + timedelta(minutes=1))])
        self.assertEqual(len(r["extra_report"].series["scr_points"]), 1)
        self.assertNotEqual(code_aki(aki(r)), "MET")

    def test_other_patient_lab_rejected(self):
        other = scr("x0", 1.0, T0 - timedelta(hours=3), pk="synOTHER")
        with self.assertRaises(Exception):
            run([other])

    def test_reported_vs_calculated_egfr(self):
        from md04.patient import Event
        e, ev = scr("e0", 1.0, T0 - timedelta(hours=3))
        rep = Event("rep_egfr", PK, "RAW:EGFR", "PRESENT", kind="LAB", observed_at=T0 - timedelta(hours=3), available_at=T0 - timedelta(hours=2), value=55.0,
                    unit="mL/min/{1.73_m2}", provenance=(("lab_concept", "EGFR"), ("method", "MDRD_reported")))
        r = E.run(cx(), patient_key=PK, T=T0, evidences=[e], lab_events=[ev, rep], demographics={"age": 65, "sex": "M"})
        src = r["assessment"]["diseases"]["MM:CKD"]["egfr_source"]
        self.assertIsNotNone(src)
        self.assertEqual(src["reported"][1], "G3a")
        self.assertEqual(src["calculated"][1], g_of(egfr_nkf_2021(1.0, 65, "M")))


# ───────────────────────────── 5. 가설 자기 지지·불변성·공존 ─────────────────────────────
class HypothesisAndCoexistence(unittest.TestCase):
    def test_hypothesis_alone_no_support(self):
        r = run([], wds=[wdi("h1", T0 - timedelta(hours=1))])
        self.assertIn("hyp:MM:AKI|PHYSICIAN", r["hypotheses_in_record"])
        self.assertNotEqual(r["decisions"]["aki_b03"], "SUPPORTED")
        self.assertEqual(r["wd_fact_events_dropped"], 1)                       # 의사 입력에서 생긴 환자 사실 사건 제거

    def test_hypothesis_true_in_record_still_no_support(self):
        """가설 사건을 가용 시각 있는 TRUE 로 직접 넣어도(엔진 안 가설 값 TRUE) AKI 지지·기준 충족이 생기지 않아야 한다(R2 가 가설을 UNKNOWN 으로 두는 동작과 무관하게 확인)."""
        from md04.patient import Event
        h = Event("hypT", PK, "hyp:MM:AKI", "PRESENT", kind="HYPOTHESIS", hyp_origin="PHYSICIAN", observed_at=T0 - timedelta(hours=1), available_at=T0 - timedelta(hours=1))
        r = E.run(cx(), patient_key=PK, T=T0, evidences=[], lab_events=[h], demographics={"age": 65, "sex": "M"})
        self.assertEqual(r["_record"].fact("hyp:MM:AKI").value, "TRUE")
        self.assertNotEqual(r["decisions"]["aki_b03"], "SUPPORTED")
        self.assertFalse([k for k, e in r["_result"].rule_evals.items() if e.firing == "FIRED" and k[0] == "aki_b03"])

    def test_stage3_by_4_0_rule_requires_definition_engine_level(self):
        """해석 확장과 별개로 규칙 A14 가 정의 선충족을 요구하는지(literal 직접 주입)."""
        from md04.patient import Event
        x = Event("lit40", PK, "aki_scr_ge_4_0", "PRESENT", kind="LAB", available_at=T0 - timedelta(hours=1))
        r = E.run(cx(), patient_key=PK, T=T0, evidences=[], lab_events=[x], demographics={"age": 65, "sex": "M"})
        self.assertIsNone(aki(r)["severity"]["stage_at_least"])
        self.assertNotIn(("aki_b03", "A14"), {k for k, e in r["_result"].rule_evals.items() if e.firing == "FIRED"})

    def test_validator_rejects_hypothesis_premise(self):
        d = copy.deepcopy(KM.doc())
        d["modules"][0]["rules"].append({"id": "BAD", "kind": "STRICT", "premises": ["hyp:MM:AKI"], "conclusion": "sup:MM:AKI", "review_status": "ACTIVE_RESEARCH",
                                         "source": {"id": "KDIGO-AKI-2012", "location": "x"}, "k": {}})
        with self.assertRaises(KM.ModuleV2Error):
            KM.validate(d)

    def test_hypothesis_change_does_not_change_patient_data(self):
        evs, labs, ws = C.build(C.CASES["J"], PK, ENC)
        before = [repr(e) for e in evs] + [repr(x) for x in labs]
        for T in (T0, T0 + timedelta(hours=2)):
            E.run(cx(), patient_key=PK, T=T, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics={"age": 65, "sex": "M"})
        self.assertEqual(before, [repr(e) for e in evs] + [repr(x) for x in labs])
        r1 = E.run(cx(), patient_key=PK, T=T0, evidences=evs, lab_events=labs, working_diagnoses=ws[:1], demographics={"age": 65, "sex": "M"})
        r2 = E.run(cx(), patient_key=PK, T=T0, evidences=evs, lab_events=labs, working_diagnoses=[], demographics={"age": 65, "sex": "M"})
        self.assertEqual(r1["assessment"]["interp_literals"], r2["assessment"]["interp_literals"])   # 가설 유무가 환자 검사 해석을 바꾸지 않음
        self.assertEqual(r1["decisions"]["aki_b03"], r2["decisions"]["aki_b03"])

    def test_aki_ckd_coexist_no_mutex(self):
        evs, labs, ws = C.build(C.CASES["G"], PK, ENC)
        r = E.run(cx(), patient_key=PK, T=T0, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics={"age": 70, "sex": "M"})
        self.assertEqual((code_aki(aki(r)), code_ckd(ckd(r))), ("MET", "MET"))
        self.assertIn("aki_b03:A31", aki(r)["risk_context"])                    # CKD = AKI 감수성(위험 맥락, 지지 아님)
        self.assertNotIn("A31", [s["rule"].split(":")[1] for s in aki(r)["rule_sources"] if s["rule"].endswith("A04")])

    def test_risk_factor_not_support(self):
        fl = AR.flag("IODINATED_CONTRAST_ADMINISTERED", {"at": (T0 - timedelta(hours=20)).isoformat()}, patient_key=PK, encounter_key=ENC, record_id="ctx1")
        r = run([scr("rf0", 1.0, T0 - timedelta(hours=3))], flags=[fl])
        self.assertIn("aki_b03:A30", aki(r)["risk_context"])
        self.assertNotEqual(r["decisions"]["aki_b03"], "SUPPORTED")


# ───────────────────────────── 6. 안전성·출처 ─────────────────────────────
class SafetyAndSources(unittest.TestCase):
    def test_contrast_rules(self):
        fl = AR.flag("IODINATED_CONTRAST_PLANNED", {"at": (T0 - timedelta(hours=1)).isoformat()}, patient_key=PK, encounter_key=ENC, record_id="cp1")
        r = run([], flags=[fl])
        acts = r["assessment"]["safety"]["actions"]
        self.assertIn("do:REVIEW:ci_aki_risk_and_preexisting_kidney_function", acts)
        self.assertIn("do:ORDER_TEST:serum_creatinine_before_contrast", acts)
        r = run([scr("cp_c", 1.0, T0 - timedelta(hours=3))], flags=[fl])
        self.assertNotIn("do:ORDER_TEST:serum_creatinine_before_contrast", r["assessment"]["safety"]["actions"])
        fiv = AR.flag("IODINATED_CONTRAST_PLANNED_IV", {"at": (T0 - timedelta(hours=1)).isoformat()}, patient_key=PK, encounter_key=ENC, record_id="cp2")
        r = run([scr("cp_d", 2.0, T0 - timedelta(hours=3))], flags=[fiv], demo={"age": 70, "sex": "M"})
        self.assertIn("do:REVIEW:iv_contrast_per_radiology_consensus", r["assessment"]["safety"]["actions"])
        r = run([scr("cp_e", 0.8, T0 - timedelta(hours=3))], flags=[fiv], demo={"age": 40, "sex": "M"})
        self.assertNotIn("do:REVIEW:iv_contrast_per_radiology_consensus", r["assessment"]["safety"]["actions"])

    def test_gadolinium_egfr_lt_30(self):
        fg = AR.flag("GADOLINIUM_CONTRAST_PLANNED", {"at": (T0 - timedelta(hours=1)).isoformat()}, patient_key=PK, encounter_key=ENC, record_id="gd1")
        r = run([scr("gd_c", 3.0, T0 - timedelta(hours=3))], flags=[fg], demo={"age": 70, "sex": "M"})
        self.assertIn("do:REVIEW:prefer_acr_group_ii_iii_gbca", r["assessment"]["safety"]["actions"])

    def test_crcl_not_substituted_by_egfr(self):
        r = run([scr("cc0", 1.0, T0 - timedelta(hours=3))])
        self.assertFalse([k for k in r["engine_concepts"] if "crcl" in k.lower()])
        self.assertFalse([k for k in r["assessment"]["interp_literals"] if "crcl" in k.lower()])

    def test_no_automatic_drug_stop_from_new_rules(self):
        for m in cx().b03_modules:
            if m.module_id in ("aki_b03", "renal_safety_b03"):
                for rr in m.rules:
                    self.assertFalse(rr.conclusion.lstrip("-").startswith(("do:DISCONTINUE", "do:DECREASE_DOSE", "do:TEMPORARILY_HOLD", "do:INITIATE")), rr.rule_id)

    def test_fired_rule_sources_final(self):
        src = KM.sources()
        evs, labs, ws = C.build(C.CASES["G"], PK, ENC)
        r = E.run(cx(), patient_key=PK, T=T0, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics={"age": 70, "sex": "M"})
        rs = r["assessment"]["diseases"]["MM:AKI"]["rule_sources"] + r["assessment"]["diseases"]["MM:CKD"]["rule_sources"]
        self.assertTrue(rs)
        for s in rs:
            self.assertIn(s["source_id"], src)
            self.assertNotIn(src[s["source_id"]].get("publication_status"), ("PUBLIC_REVIEW_DRAFT", "RESEARCHER_OPERATIONAL_DEFINITION"), s)

    def test_validator_rejects_draft_source_and_bad_relations(self):
        for mut in ("draft", "risk_sup", "stage_sup", "no_reason"):
            d = copy.deepcopy(KM.doc())
            m = d["modules"][0]
            if mut == "draft":
                m["rules"][0]["source"]["id"] = "KDIGO-AKI-AKD-2027-DRAFT"
            elif mut == "risk_sup":
                next(r for r in m["rules"] if r["id"] == "A30")["conclusion"] = "sup:MM:AKI"
            elif mut == "stage_sup":
                next(r for r in m["rules"] if r["id"] == "A11")["conclusion"] = "sup:MM:AKI"
            else:
                next(k for k in m["knowledge"] if k["execution"]["status"] == "REGISTERED_ONLY")["execution"].pop("reason")
            with self.subTest(mut=mut), self.assertRaises(KM.ModuleV2Error):
                KM.validate(d)

    def test_quotes_match_original_text(self):
        import verify_quotes as VQ
        rep = VQ.verify()
        if rep["status"] == "TEXT_NOT_AVAILABLE":
            self.skipTest("원문 텍스트(로컬 전용) 없음")
        self.assertEqual(rep["not_found"], [], rep["not_found"])


if __name__ == "__main__":
    unittest.main()

"""BASE-07B 결함 수정 시험(합성). 실행: ~/ai_env/bin/python -I -W ignore -m unittest discover -s tests -p test_fixes_b07b.py"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixes"))
import b07bpaths  # noqa: E402,F401
import cause_b07b as CA  # noqa: E402
import egfr_breakdown_b07b as EB  # noqa: E402

UTC = timezone.utc
T = datetime(2150, 1, 10, tzinfo=UTC)
ARR = T - timedelta(hours=20)
M70 = {"age": 70, "sex": "M"}


def r(h, v, unit="mg/dL", st_h=None):
    t = T - timedelta(hours=h)
    return (t, t + timedelta(minutes=40) if st_h is None else T + timedelta(hours=st_h), v, unit)


class CKD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import repro_ckd_b07b as R
        cls.res = R.run()

    def test_k1_k3_observed_not_met_not_excluded(self):
        self.assertEqual(self.res["K1_egfr_ge60_single_no_uacr"]["D_overall"], "OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN")
        self.assertEqual(self.res["K3_egfr_ge60_uacr_a1"]["D_overall"], "OBSERVED_NOT_MET_OTHER_MARKERS_NOT_ASSESSED")

    def test_k8_reported_egfr_does_not_block_gfr_criterion(self):
        for k in ("K8_blank_reported_egfr_same_time", "K8b_reported_egfr_gt60_no_unit", "K8c_reported_egfr_gt60_with_unit"):
            self.assertEqual(self.res[k]["C_engine"], "INSUFFICIENT_DATA")            # 기존 결과 보존(재현)
            self.assertEqual(self.res[k]["D_criteria"]["gfr_lt_60_ge_3mo"], "OBSERVED_NOT_MET")

    def test_d_matches_independent_v2_all(self):
        for k, v in self.res.items():
            self.assertEqual(v["D_overall"], v["A2_overall"], k)
            self.assertEqual(v["D_criteria"]["gfr_lt_60_ge_3mo"], v["A2_criteria"]["gfr_lt_60_ge_3mo"], k)

    def test_unitless_and_straddle_stay_undetermined(self):
        self.assertEqual(self.res["K12_blank_unit_space"]["D_overall"], "UNDETERMINED")
        self.assertEqual(self.res["K10b_same_time_straddles_60"]["D_overall"], "UNDETERMINED")

    def test_never_called_excluded(self):
        for v in self.res.values():
            self.assertNotIn("EXCLUDED", v["D_overall"])


class Cause(unittest.TestCase):
    def f(self, rows, demo=M70, eg=()):
        return CA.features_v2(rows, T, ARR, demo, eg)

    def test_each_cause_isolated(self):
        self.assertEqual(CA.cause_v2(self.f([r(30, 1.0), r(2, 1.5, st_h=1)])), "RESULT_PENDING_AT_T")
        self.assertEqual(CA.cause_v2(self.f([r(30, 1.0), r(2, 133, "umol/L")])), "UMOL_CONVERSION")
        self.assertEqual(CA.cause_v2(self.f([r(30, 1.0), r(2, 1.5, " ")])), "UNIT_UNKNOWN_OR_UNINTERPRETABLE")
        self.assertEqual(CA.cause_v2(self.f([r(2, 1.0), r(2, 1.5)])), "SAME_TIME_CONFLICT")
        self.assertEqual(CA.cause_v2(self.f([r(24 * 30, 1.0), r(2, 1.5)])), "OLDER_BASELINE_ONLY")
        ok = self.f([r(30, 1.0), r(2, 1.5)])
        self.assertEqual(CA.cause_v2(ok, a_baseline=1.0, other_baseline=1.1), "BASELINE_METHOD_DIFFERENCE")
        self.assertEqual(CA.cause_v2(ok, a_index=1.5, other_index=1.3), "INDEX_MEASUREMENT_DIFFERENCE")
        self.assertEqual(CA.cause_v2(self.f([r(30, 1.0)], demo={"age": 91, "sex": "M", "capped": True}), outcome="CKD"), "EGFR_NOT_CALCULABLE")
        self.assertEqual(CA.cause_v2(self.f([r(30, 1.0)], eg=[(T - timedelta(hours=30), None, "", "")]), outcome="CKD"), "REPORTED_EGFR_USED")
        self.assertEqual(CA.cause_v2(ok, other_status="ERROR"), "ENGINE_EXCEPTION")
        self.assertEqual(CA.cause_v2(ok), "UNEXPLAINED")

    def test_order_pending_before_umol(self):
        self.assertEqual(CA.cause_v2(self.f([r(30, 1.0, "umol/L"), r(2, 1.5, st_h=1)])), "RESULT_PENDING_AT_T")

    def test_umol_reachable_unlike_b07a(self):
        import subject_b07a as S
        feat = S.features([(T - timedelta(hours=2), T - timedelta(hours=1), 1.5, "50912", 133.0)], T, ARR)
        self.assertFalse(feat["umol_present"])                                        # BASE-07A 결함 재현(항상 False)
        self.assertTrue(self.f([r(2, 133, "umol/L")])["umol_present"])


class EGFR(unittest.TestCase):
    def test_exhaustive_sum(self):
        recs = [{"status": "RESULTED", "D": True}, {"status": "ABOVE_DETECTION", "unit_std": "mL/min/1.73m2"}, {"status": "ABOVE_DETECTION"},
                {"status": "UNIT_UNKNOWN"}, {"status": "NO_VALUE"}, {"status": "WEIRD", "value": "x"}, {"status": None, "value": ""}]
        b = EB.breakdown(recs)
        self.assertEqual(sum(b[c] for c in EB.CATS), len(recs))
        self.assertEqual(b["NO_VALUE"], 2)
        self.assertEqual(b["OTHER_STATUS"], 1)

    def test_b07a_classifier_misses_blank(self):
        """BASE-07A v3 식(RESULTED·ABOVE_DETECTION+단위·UNIT_UNKNOWN 만 셈)으로는 값 공란 기록이 어느 칸에도 안 들어감."""
        recs = [{"status": "NO_VALUE"}] * 5
        v3 = {"NUMERIC": sum(1 for x in recs if x["status"] == "RESULTED"), "LB": sum(1 for x in recs if x["status"] == "ABOVE_DETECTION"),
              "UNIT_MISSING": sum(1 for x in recs if x["status"] == "UNIT_UNKNOWN")}
        self.assertEqual(sum(v3.values()), 0)
        self.assertEqual(EB.breakdown(recs)["NO_VALUE"], 5)


class UO(unittest.TestCase):
    def test_diagnosis_uo_dropped_when_aki_met_staging_kept(self):
        import uo_select_fix_b07b as U
        v = {"reviews": [{"hypothesis_id": "w1", "concept": "MM:AKI", "existence": {"status": "CRITERIA_MET"}}]}
        c = {"URINE_OUTPUT": {"item": "URINE_OUTPUT", "needs": [{"wd": "w1", "purpose": "DIAGNOSIS", "why": "", "rule": "A03"},
                                                              {"wd": "w1", "purpose": "STAGING", "why": "", "rule": "A24"}]}}
        o = U.apply(c, v, setting_has_uo_source=False)
        self.assertEqual([n["purpose"] for n in o["URINE_OUTPUT"]["needs"]], ["STAGING"])
        self.assertIn("data_source_note", o["URINE_OUTPUT"])
        self.assertEqual(len(c["URINE_OUTPUT"]["needs"]), 2)                         # 입력 무변경

    def test_kept_when_aki_not_met(self):
        import uo_select_fix_b07b as U
        v = {"reviews": [{"hypothesis_id": "w1", "concept": "MM:AKI", "existence": {"status": "INSUFFICIENT_DATA"}}]}
        c = {"URINE_OUTPUT": {"item": "URINE_OUTPUT", "needs": [{"wd": "w1", "purpose": "DIAGNOSIS", "why": "", "rule": "A03"}]}}
        self.assertIn("URINE_OUTPUT", U.apply(c, v))


if __name__ == "__main__":
    unittest.main()

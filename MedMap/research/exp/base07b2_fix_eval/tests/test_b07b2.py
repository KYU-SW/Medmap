"""BASE-07B-2 실행기 합성 시험(실데이터 접근 없음 — MEDMAP_UNITTEST_NEVER_REALDATA). 실행: ~/ai_env/bin/python -I -W ignore -m unittest discover -s tests -p test_b07b2.py"""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07b2paths  # noqa: E402,F401
import run_b07b2 as R  # noqa: E402

UTC = timezone.utc
ARR = datetime(2150, 5, 1, 10, tzinfo=UTC)


def lab(itemid, h, value, uom="mg/dL", st_min=40):
    t = ARR + timedelta(hours=h)
    return {"itemid": itemid, "charttime": t, "storetime": t + timedelta(minutes=st_min), "value": str(value) if value is not None else "",
            "valuenum": str(value) if isinstance(value, (int, float)) else "", "valueuom": uom, "ref_range_lower": "", "ref_range_upper": "", "fluid": "Blood"}


def egfr_itemid(cat):
    return next(k for k, v in cat["mimic_itemids"].items() if v["concept"] == "EGFR")


class Subject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import info_select_b06 as IS
        import labresult_b04 as LR
        import runner_b06 as RN
        cls.cat, cls.RN, cls.IS = LR.catalog(), RN, IS
        e = egfr_itemid(cls.cat)
        cls.d = {"arrival": ARR, "ed_out": ARR + timedelta(hours=6), "end": ARR + timedelta(hours=60), "demo": {"age": 70, "sex": "M", "capped": False}}
        cls.rows_k8 = [lab("50912", -24 * 30, 0.9), lab(e, -24 * 30, None, None), lab("50912", 2, 0.95), lab(e, 2, None, None)]

    def test_k8_like_real_rows_c_vs_d(self):
        o = R.compute_subject("S1", self.d, self.rows_k8, 0, self.cat, self.RN, self.IS)
        self.assertNotIn("error", o["C"])
        self.assertEqual(o["A_CKD"], "NOT_MET")
        self.assertEqual(o["C"]["F_CKD"], "UNDETERMINED")                    # BASE-07A 1,124 유형 재현(실데이터 행 형식)
        self.assertEqual(o["D_CKD"]["criteria"]["gfr_lt_60_ge_3mo"], "OBSERVED_NOT_MET")
        self.assertEqual(o["A2_CKD"]["overall"], o["D_CKD"]["overall"])
        self.assertTrue(all(x["with_scr_same_time"] for x in o["egfr_records"]))
        self.assertEqual(o["cause_v2_CKD"], "REPORTED_EGFR_USED")

    def test_trace_and_safety_not_evaluable(self):
        o = R.compute_subject("S1", self.d, self.rows_k8, 0, self.cat, self.RN, self.IS)
        self.assertEqual(o["findings"]["trace_problems"], {})
        self.assertFalse(o["safety"]["safety_inputs_known"])              # labevents 만 — 안전성 '평가 불가'(문제 없음 아님)
        self.assertEqual(o["safety"]["safety_items"], 0)

    def test_info_candidates_before_after(self):
        rows = [lab("50912", -30, 1.0), lab("50912", 3, 1.6)]
        o = R.compute_subject("S2", self.d, rows, 0, self.cat, self.RN, self.IS)
        h = o["H_cands"]
        self.assertGreaterEqual(h["before_n"], h["after_n"])
        self.assertEqual(h["uo_diag_needs_after"], 0)                      # AKI 충족 → 진단 목적 소변량 중복 제거
        self.assertIn("H_C", o)

    def test_refuses_without_approval_args(self):
        self.assertEqual(R.main(["--real", "X"]), 2)


if __name__ == "__main__":
    unittest.main()


class Public(unittest.TestCase):
    def test_masking_and_relations(self):
        import random
        import eval_b07b2 as EV
        import public_08 as P8
        rnd = random.Random(1)
        res = {}
        for i in range(300):
            a = rnd.choice(["NOT_MET", "MET", "UNDETERMINED", "ABNORMAL_UNPROVEN"])
            res[f"s{i}"] = {"A_AKI": rnd.choice(["MET", "NOT_MET"]), "A_CKD": a, "A2_CKD": {"overall": "UNDETERMINED", "criteria": {"gfr_lt_60_ge_3mo": "INSUFFICIENT"}},
                            "C": {"F_AKI": rnd.choice(["MET", "NOT_MET"]), "F_CKD": rnd.choice(["NOT_MET", "UNDETERMINED"])},
                            "D_CKD": {"overall": rnd.choice(["UNDETERMINED", "OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN"]), "criteria": {"gfr_lt_60_ge_3mo": "OBSERVED_NOT_MET"}},
                            "cause_v1_AKI": "UNEXPLAINED", "cause_v2_AKI": rnd.choice(["UNEXPLAINED", "UMOL_CONVERSION"]), "cause_v2_CKD": "REPORTED_EGFR_USED",
                            "egfr_records": [{"status": "NO_VALUE", "value": "", "with_scr_same_time": True}] * rnd.randint(0, 3),
                            "findings": {"n_findings": 10, "G_by_concept_status": {"RAW:EGFR|NO_VALUE": 3}, "trace_problems": {}},
                            "safety": {"safety_inputs_known": False, "safety_items": 0}}
        agg = EV.aggregate({"_patient_level_sealed": res, "n_sample_F": 300, "n_sample_H": 0})
        pub = EV.public(agg)
        self.assertEqual(EV.check(pub), [])
        self.assertTrue(all(not (isinstance(v, int) and 0 < v < P8.MIN) for v in pub["counts"].values()))

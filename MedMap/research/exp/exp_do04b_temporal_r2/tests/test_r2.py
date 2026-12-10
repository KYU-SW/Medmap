"""04B-TEMPORAL-R2 테스트(합성 전용). 실행: cd exp_do04b_temporal_r2 && ~/ai_env/bin/python -I -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import _paths  # noqa: E402,F401
import phase_a_r2 as PA  # noqa: E402
from repro.repro_corr import run as corr_run  # noqa: E402
from mdtemp import record_t as RT  # noqa: E402
from mdr2 import record_r2 as R2  # noqa: E402


class Corrections(unittest.TestCase):
    def test_r2_passes_all_fixed_expectations(self):
        self.assertEqual([x["id"] for x in corr_run(R2.R2Record) if not x["ok"]], [])

    def test_temp_b3_failures_preserved(self):
        self.assertEqual(sorted(x["id"] for x in corr_run(RT.TemporalRecord) if not x["ok"]), ["K04e", "K05", "K08"])

    def test_f3_redundant_alone_detected_with_future_block(self):
        with mock.patch.object(RT, "correction_known", lambda t, a: t != "INVALID" and t is not None):
            self.assertEqual([x["id"] for x in corr_run(R2.R2Record) if not x["ok"]], [])
        with mock.patch.object(RT, "is_future", lambda t, a: False):
            self.assertTrue([x for x in corr_run(R2.R2Record) if not x["ok"]])


class ScenariosR2(unittest.TestCase):
    def test_no_diff_no_stale_no_fallback(self):
        rows = PA.scenarios_r2()
        for r in rows:
            self.assertEqual(r["expect_fail"], [])
            for m in PA.MODES:
                self.assertEqual(r[m]["diff"], [], (r["case"], r["step"], m))
                self.assertNotIn("FALLBACK", r[m]["fallback"] or "")
                if r[m]["audit"]:
                    self.assertEqual(r[m]["audit"]["stale"], 0)


class Mixing(unittest.TestCase):
    def test_no_semantic_mixing_even_with_scope_and_patient_signature_removed(self):
        res = PA.mixing()
        for mode, cases in res.items():
            for name, seq in cases.items():
                for s in seq:
                    self.assertEqual(s["diff"], [], (mode, name))
                    self.assertEqual(s["foreign_evidence"], 0, (mode, name))
        self.assertTrue(all(s["reused"] == 0 for seq in res["normal"].values() for s in seq[1:]))   # 정상: 범위가 다르면 재사용 0


if __name__ == "__main__":
    unittest.main()

"""v4 실행기(합성 전용) — 관문·비교·중단."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.EXP / "exp_do04b_fix"))
import _common  # noqa: E402,F401
import run_04r1_v4 as V4  # noqa: E402

_CX = V4.CtxV4()


class V4Tests(unittest.TestCase):
    def test_gate_refused_in_test_process(self):
        with self.assertRaisesRegex(Exception, "테스트"):
            V4.V2.gate_v2("RUN_000001", True)

    def test_dry_run_equal(self):
        res = V4.run(_CX, V4.synthetic_cases(_CX)[:3], "synthetic")
        self.assertEqual(set(res["F6"]), {"B4:EQUAL"})
        self.assertEqual(set(res["F7"]), {"B5:EQUAL"})
        self.assertIsNone(res["stopped"])

    def test_severe_stop(self):
        with mock.patch.object(_CX.CF, "classify", return_value="E"), self.assertRaises(V4.V2.SevereMismatch):
            V4.run(_CX, V4.synthetic_cases(_CX)[:1], "synthetic")


if __name__ == "__main__":
    unittest.main()

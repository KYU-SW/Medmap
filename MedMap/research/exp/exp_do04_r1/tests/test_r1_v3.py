"""04-R1 v3(합성 전용). 실데이터 경로를 열지 않는다 — 관문은 v2 그대로 쓰는지만 확인."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "exp_do04b_fix"))
import _paths  # noqa: E402,F401
import _common  # noqa: E402,F401
import run_04r1 as V1  # noqa: E402
import run_04r1_v3 as V3  # noqa: E402


class V3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cx = V3.CtxR2()
        cls.cases = V1.synthetic_cases(cls.cx)

    def test_gate_refused_in_test_process(self):
        with self.assertRaisesRegex(Exception, "테스트"):
            V3.V2.gate_v2("RUN_000001", True)

    def test_dry_run_equal_levels_l5(self):
        out = V3.run_cases(self.cx, self.cases, maps=("MAP-04A",), hyps=("H0",))
        self.assertEqual(set(out["compare"]), {"B4_B6s:EQUAL", "B5_adopted_inc:EQUAL"})
        self.assertGreater(out["levels"]["HR:L4"], 0)
        self.assertTrue(any(k.endswith("L5d_changed") or k.endswith("L5e_kept") or k.endswith("unused_no_change") for k in out["l5"]))
        self.assertGreater(out["reuse"]["T1:reused"], 0)

    def test_severe_stop(self):
        from unittest import mock
        with mock.patch.object(self.cx.CF, "classify", return_value="D"), self.assertRaises(V3.V2.SevereMismatch):
            V3.run_cases(self.cx, self.cases[:1], maps=("MAP-R1",), hyps=("H0",))


if __name__ == "__main__":
    unittest.main()

"""04-R1 v2 실행 보호(합성 전용). 실데이터 경로를 열지 않는다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "exp_do04b_fix"))
import _paths  # noqa: E402,F401
import _common  # noqa: E402,F401
import run_04r1 as V1  # noqa: E402
import run_04r1_v2 as V2  # noqa: E402


def good():
    return {"experiment": "EXP-DO-04-R1", "approved_by": "user", "user_confirmed_at": "2026-11-26T00:00:00+09:00",
            "allowed": list(V2.SCOPE_REQUIRED), "not_allowed": list(V2.FORBIDDEN_REQUIRED),
            "prereg_sha256": V2.sha(V2.PREREG), "freeze_sha256": V2.sha(V1.FREEZE), "runner_sha256": V2.sha(Path(V2.__file__))}


class Approval(unittest.TestCase):
    def _chk(self, d):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.json"
            p.write_text(d if isinstance(d, str) else json.dumps(d))
            return V2.check_approval(p)

    def test_string_only_file_refused(self):
        with self.assertRaisesRegex(V1.Refused, "JSON"):
            self._chk("EXP-DO-04-R1")

    def test_complete_record_passes_structure(self):
        self.assertEqual(self._chk(good())["experiment"], "EXP-DO-04-R1")

    def test_each_missing_part_refused(self):
        for k, v in (("approved_by", "agent"), ("allowed", ["Ext-PE DEV"]), ("not_allowed", []), ("prereg_sha256", "x"),
                     ("freeze_sha256", "x"), ("runner_sha256", "x"), ("experiment", "EXP-DO-03A-R1")):
            with self.subTest(k=k), self.assertRaises(V1.Refused):
                self._chk({**good(), k: v})

    def test_gate_refused_in_test_process(self):
        with self.assertRaisesRegex(Exception, "테스트"):
            V2.gate_v2("RUN_000001", True)


class DryRun(unittest.TestCase):
    def test_severe_mismatch_stops(self):
        cx = V2.CtxT()
        from unittest import mock
        with mock.patch.object(cx.CF, "classify", return_value="C"), self.assertRaises(V2.SevereMismatch):
            V2.run_cases(cx, V1.synthetic_cases(cx)[:1], maps=("MAP-R1",), hyps=("H0",))

    def test_dry_run_equal_and_reuse(self):
        cx = V2.CtxT()
        out = V2.run_cases(cx, V1.synthetic_cases(cx), maps=("MAP-04A",), hyps=("H0", "H1"))
        self.assertEqual(set(out["compare"]), {"B4:EQUAL", "B5:EQUAL"})
        self.assertGreater(out["reuse"]["T1:reused_rules"], 0)


if __name__ == "__main__":
    unittest.main()

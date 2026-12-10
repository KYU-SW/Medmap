"""run_dev_pilot 합성 dry-run 경로 테스트(실데이터 미사용, 파일 미생성)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import run_dev_pilot as P  # noqa: E402


class DryRun(unittest.TestCase):
    def setUp(self):
        self.cases = P.synthetic_cases()
        self.evals = [P.evaluate_case(c) for c in self.cases]

    def test_reference_never_in_input_and_no_future_use(self):
        for e in self.evals:
            for tp in ("T0", "T1"):
                x = e["timepoints"][tp]
                self.assertNotIn("CTPA", x["concept_states"])
                self.assertGreaterEqual(x["audit"]["n_reference_rows_blocked"], 1)
                self.assertNotIn("F6", {t[0] for r in x["results"] for t in r["tags"]})

    def test_pending_at_T0_available_at_T1(self):
        e = self.evals[1]                                       # syn2: D-dimer 30분 시행, 120분 이용 가능
        self.assertEqual(e["timepoints"]["T0"]["concept_states"]["DDIMER"], "RESULT_PENDING")
        self.assertEqual(e["timepoints"]["T1"]["concept_states"]["DDIMER"], "CONFIRMED_POSITIVE")

    def test_c1_hold_at_T0_by_applicability(self):
        for e in self.evals:
            c1 = next(r for r in e["timepoints"]["T0"]["results"] if r["baseline"].startswith("C1"))
            self.assertEqual(c1["decision"], "HOLD")

    def test_masking(self):
        agg = P.aggregate(self.evals, mask=True)
        self.assertEqual(agg["n_cases"]["PE_POS"], P.MASK)
        self.assertEqual(P.sup(0), 0)
        self.assertEqual(P.sup(10), 10)

    def test_dev_rule_matches_exp02(self):
        import hashlib
        for s in ("10000032", "12345678", "19999999"):
            self.assertEqual(P.is_dev(s), hashlib.sha256(("EXTPE|" + s).encode()).hexdigest()[0] in "0123")

    def test_real_mode_blocked_without_approval(self):
        env = {k: v for k, v in os.environ.items() if k != "DO01_APPROVED"}
        r = subprocess.run([sys.executable, "-B", str(HERE / "run_dev_pilot.py"), "--real", "UNITTEST_NEVER"], env=env,
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BLOCKED", r.stderr)
        self.assertFalse((HERE / "outputs" / "UNITTEST_NEVER").exists())

    def test_real_mode_blocked_without_rg_run(self):
        env = {**os.environ, "DO01_APPROVED": "1"}
        if P._manifest_status() == "RUN":
            self.skipTest("manifest 가 이미 RUN — 이 테스트는 RUN 이전 상태 확인용")
        r = subprocess.run([sys.executable, "-B", str(HERE / "run_dev_pilot.py"), "--real", "UNITTEST_NEVER"], env=env,
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("RG review_status", r.stderr)


if __name__ == "__main__":
    unittest.main()

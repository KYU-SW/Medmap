"""Exercise actual comparison wiring with deterministic fake core failures."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H / "tools"))


class PolicyWiringTests(unittest.TestCase):
    def test_hard_error_and_skipped_policies_keep_denominator(self):
        raw = {"states": ["SUPPORTED"], "alternatives": [], "comorbidity": [], "_ledger": {}, "_alts_full": []}

        def run(case):
            if case["case_id"] == "error":
                raise ValueError("synthetic")
            return raw

        def plan(case, output, policy, **kwargs):
            if policy == "T1":
                raise ValueError("synthetic")
            return {"policy": policy, "questions": [], "tests": [], "problems": []}

        fake_jv = types.ModuleType("jv")
        fake_jv.pipeline = types.SimpleNamespace(run2=run)
        fake_jv.acquire = types.SimpleNamespace(plan=plan)
        fake_jv.bidir = types.SimpleNamespace()
        fake_jv.contract85 = types.SimpleNamespace(check_all=lambda *args: [("CONTRACT",)], check_plan=lambda *args: [])
        fake_jv.explain85 = types.SimpleNamespace(claims=lambda *args: [], check_claims=lambda *args: [])
        fixtures = [{"type": 1, "name": key, "case": {"case_id": key}, "gold": {"states_req": ["SUPPORTED"]}}
                    for key in ("normal", "error")]
        fake_cases = types.SimpleNamespace(full_cases=lambda: fixtures)
        fake_old = types.SimpleNamespace(score_case=lambda *args: {"STATE": True})
        spec = importlib.util.spec_from_file_location("policy_runner86", H / "eval85/eval_policies85.py")
        module = importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {"jv": fake_jv, "cases84": fake_cases, "eval84": fake_old}), patch.object(sys, "path", list(sys.path)):
            spec.loader.exec_module(module)
            module.H = Path(temp)
            (module.H / "outputs").mkdir()
            (module.H / "docs").mkdir()
            with patch.object(sys, "argv", ["eval_policies85.py", "test"]), patch("builtins.print"):
                module.main()
            result = json.loads((module.H / "outputs/test.json").read_text())
        counts = result["strict_case_counts"]
        self.assertEqual(counts["T0"]["n_expected"], 2)
        self.assertEqual(counts["T0"]["verdicts"], {"FAIL": 1})
        self.assertEqual(counts["T1"]["n_error"], 1)
        self.assertEqual(counts["T2"]["n_not_run"], 2)
        for policy in counts.values():
            self.assertEqual(policy["n_expected"], policy["n_scored"] + policy["n_error"] + policy["n_not_run"])


if __name__ == "__main__":
    unittest.main()

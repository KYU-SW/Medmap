"""Synthetic-only tests of gold-derived denominators."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from input_summary86 import expected_checks, summarize


class InputSummaryTests(unittest.TestCase):
    def test_all_errors_keep_relevant_checks(self):
        cases = [{"name": "a", "gold": {"states_req": ["S"]}},
                 {"name": "b", "gold": {"q_req": ["x"]}}]
        rows = [{"index": i, "name": c["name"], "A": {"status": "error", "checks": {}}} for i, c in enumerate(cases)]
        result = summarize(rows, cases, "A")["checks"]
        self.assertEqual(result["STATE"]["n_error"], 1)
        self.assertEqual(result["Q_REQ"]["n_error"], 1)
        self.assertEqual(result["STATE"]["n_expected"], 1)

    def test_mismatch_separate_from_errors(self):
        cases = [{"name": "a", "gold": {"states_req": ["S"], "q_req": ["x"]}}]
        rows = [{"index": 0, "name": "a", "B": {"status": "ok", "checks": {"STATE": True, "EXTRA": False}}}]
        result = summarize(rows, cases, "B")
        self.assertEqual(result["checks"]["Q_REQ"]["n_not_evaluated"], 1)
        self.assertEqual(result["mismatches"][0]["unexpected"], ["EXTRA"])
        self.assertEqual(result["mismatches"][0]["missing"], ["Q_REQ"])

    def test_applicability(self):
        self.assertEqual(expected_checks({"states_req": [], "q_none_new": False, "problems_req": []}), {"STATE", "PROB_REQ"})
        self.assertEqual(expected_checks({"problems_req": [], "problems_forb": []}, policy="T0"), set())
        self.assertEqual(expected_checks({"problems_req": []}, problems_available=False), set())

    def test_identity_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            summarize([{"index": 1, "name": "a"}], [{"name": "a", "gold": {}}], "A")


if __name__ == "__main__":
    unittest.main()

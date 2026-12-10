"""Synthetic unit tests; no patient data or generated artifacts."""
import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jv.pe_probability86 import assess

KEYS = ("dvt_signs", "pe_most_likely", "heart_rate_over_100", "immobilisation_or_surgery", "previous_dvt_or_pe", "haemoptysis", "active_malignancy")
WEIGHTS = (3, 3, 1.5, 1.5, 1.5, 1, 1)
CONTEXT = {key: {"value": True, "provenance": "synthetic"} for key in ("adult", "nonpregnant", "community_presentation", "initial_suspected_assessment", "stable")}


def entries(values):
    return {key: {"value": value, "provenance": "synthetic"} for key, value in zip(KEYS, values)}


class TestPEProbability(unittest.TestCase):
    def test_all_complete_combinations(self):
        for values in itertools.product((False, True), repeat=7):
            result = assess(entries(values), CONTEXT)
            expected = sum(w for v, w in zip(values, WEIGHTS) if v)
            self.assertEqual(result["score"], expected)
            self.assertEqual(result["category"], "PE_LIKELY" if expected > 4 else "PE_UNLIKELY")
            self.assertEqual(result["possible_score_min"], result["possible_score_max"])

    def test_missing_and_unknown(self):
        result = assess(entries([True, None, False, False, False, False, False]), CONTEXT)
        self.assertEqual((result["score"], result["possible_score_min"], result["possible_score_max"], result["category"]), (None, 3, 6, None))
        self.assertEqual(result["questions"][0]["component"], "pe_most_likely")
        self.assertTrue(result["questions"][0]["source"])
        self.assertEqual(len(assess({}, CONTEXT)["questions"]), 7)

    def test_context_and_threshold(self):
        result = assess(entries([True, False, False, False, False, True, False]), CONTEXT)
        self.assertEqual((result["score"], result["category"]), (4, "PE_UNLIKELY"))
        self.assertEqual(assess(entries([False] * 7), {})["applicability"], "UNVERIFIED")
        self.assertIsNone(assess(entries([False] * 7), {})["category"])
        c = dict(CONTEXT, stable={"value": False, "provenance": "synthetic"})
        urgent = assess(entries([False] * 7), c)
        self.assertEqual(urgent["applicability"], "APPLICABLE")
        self.assertEqual(urgent["safety_status"], "URGENT_CLINICIAN_REVIEW")
        self.assertIn("즉시 의료진 평가", urgent["safety_message"])
        self.assertIsNone(urgent["category"])
        unknown = assess(entries([False] * 7), {k: v for k, v in CONTEXT.items() if k != "stable"})
        self.assertEqual(unknown["safety_status"], "UNVERIFIED")
        self.assertIsNone(unknown["category"])
        followup = dict(CONTEXT, initial_suspected_assessment={"value": False, "provenance": "synthetic"})
        self.assertEqual(assess(entries([False] * 7), followup)["applicability"], "NOT_APPLICABLE")
        self.assertIsNone(assess(entries([False] * 7), followup)["category"])
        missing_initial = {k: v for k, v in CONTEXT.items() if k != "initial_suspected_assessment"}
        self.assertEqual(assess(entries([False] * 7), missing_initial)["applicability"], "UNVERIFIED")
        self.assertIsNone(assess(entries([False] * 7), missing_initial)["category"])
        self.assertEqual(result["input_provenance"]["components"]["dvt_signs"], "synthetic")
        self.assertEqual(result["input_provenance"]["context"]["adult"], "synthetic")
        self.assertEqual(result["input_accuracy"], "UNVERIFIED")

    def test_invalid_inputs(self):
        for value in (0, 1, "yes", 100, 101):
            with self.subTest(value=value), self.assertRaises(ValueError):
                assess({"heart_rate_over_100": {"value": value, "provenance": "synthetic"}}, CONTEXT)
        for bad in ({"value": True}, {"value": True, "provenance": " "}, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                assess({"dvt_signs": bad}, CONTEXT)
        with self.assertRaises(ValueError):
            assess({}, {"unknown": {"value": True, "provenance": "synthetic"}})


if __name__ == "__main__":
    unittest.main()

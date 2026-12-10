"""Source-schema regression, not clinical validation."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/real"))
from ctpa_labels86 import interpret_label


class LabelsTests(unittest.TestCase):
    def test_acute_does_not_invent_anatomy(self):
        value = interpret_label("Acute")
        self.assertTrue(value["acute_pe_label"])
        self.assertIsNone(value["criteria_value"])
        self.assertEqual(value["anatomical_extent"], "UNVERIFIED")

    def test_negative_is_not_normal_diagnostic_scan(self):
        value = interpret_label(" Negative ")
        self.assertIsNone(value["criteria_value"])
        self.assertIsNone(value["normal_diagnostic_ctpa"])
        self.assertTrue(value["requires_report_review"])

    def test_supported_and_unknown_categories(self):
        self.assertEqual(interpret_label("Subsegmental")["criteria_value"], "ISOLATED_SUBSEGMENTAL_DEFECT")
        self.assertEqual(interpret_label("Equivocal")["criteria_value"], "NON_DIAGNOSTIC")
        for label in ("Chronic", "not-a-label", None):
            self.assertIsNone(interpret_label(label)["criteria_value"])
            self.assertTrue(interpret_label(label)["requires_report_review"])


if __name__ == "__main__":
    unittest.main()

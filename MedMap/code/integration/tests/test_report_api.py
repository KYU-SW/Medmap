"""88회차: CT 판독문 → 급성 PE·CTPA 범주 제안 API(EXP-02 v3b 연결). 합성 영문 문장만."""
from __future__ import annotations

import unittest
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration.app import app  # noqa: E402


class ReportApiTest(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(app)

    def post(self, text):
        r = self.c.post("/v1/integration/report/ctpa", json={"text": text})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_segmental_positive(self):
        r = self.post("Acute segmental pulmonary embolism in the right lower lobe.")
        self.assertTrue(r["acute_pe"])
        self.assertEqual(r["proposed"]["value"], "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT")

    def test_subsegmental_only(self):
        self.assertEqual(self.post("Small subsegmental pulmonary embolus in the left upper lobe.")["proposed"]["value"], "ISOLATED_SUBSEGMENTAL_DEFECT")

    def test_negation_inherited(self):
        r = self.post("No CT findings to suggest pulmonary embolism.")
        self.assertFalse(r["acute_pe"])
        self.assertEqual(r["proposed"]["value"], "NORMAL")

    def test_chronic_only_is_not_decided(self):
        r = self.post("Chronic pulmonary emboli, unchanged from prior.")
        self.assertIsNone(r["acute_pe"])
        self.assertIsNone(r["proposed"])

    def test_positive_without_location_needs_doctor(self):
        r = self.post("Acute pulmonary embolism is present.")
        self.assertTrue(r["acute_pe"])
        self.assertIsNone(r["proposed"])

    def test_nondiagnostic(self):
        self.assertEqual(self.post("Limited study due to motion artifact. No evidence of pulmonary embolism.")["proposed"]["value"], "NON_DIAGNOSTIC")


if __name__ == "__main__":
    unittest.main()

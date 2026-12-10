"""Synthetic temporal and record membership checks for explanation claims."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jv.explain85 import check_claims


class TemporalClaimsTests(unittest.TestCase):
    def check(self, oid, usable=(), future=(), legacy=()):
        ledger = {"V_validated": {"usable": [{"oid": x} for x in usable]},
                  "C_kept_separately": {"after_judgment": [{"oid": x} for x in future]},
                  "E_trace": {"after_judgment": [{"oid": x} for x in legacy]}}
        return check_claims([{"type": "CITED_FACT", "obs_ids": [oid]}], {"_ledger": ledger})

    def test_future_also_usable(self):
        self.assertEqual(self.check("f", usable=["f"], future=["f"]),
                         [("FUTURE_INFO_AS_EVIDENCE", 0, "f")])

    def test_future_empty_usable(self):
        self.assertEqual(self.check("f", future=["f"]), [("FUTURE_INFO_AS_EVIDENCE", 0, "f")])

    def test_missing_fact_empty_usable(self):
        self.assertEqual(self.check("unknown"), [("FACT_NOT_IN_RECORD", 0, "unknown")])

    def test_past_fact(self):
        self.assertEqual(self.check("past", usable=["past"]), [])

    def test_legacy_future(self):
        self.assertEqual(self.check("f", legacy=["f"]), [("FUTURE_INFO_AS_EVIDENCE", 0, "f")])

    def test_cited_fact_without_observations(self):
        self.assertEqual(check_claims([{"type": "CITED_FACT", "obs_ids": []}], {}), [])


if __name__ == "__main__":
    unittest.main()

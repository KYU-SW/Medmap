"""Actual package dispatch tests, without a patient or complete engine run."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vcore import criteria_logic, mds


class BackendTests(unittest.TestCase):
    def test_both_backends(self):
        logic = mds.Logic(("LEAF", "x"), {"x": {"kind": "CODE"}}, {})
        for want in ("T", "F"):
            expected = mds.brute_force(logic, want)
            for backend in ("reference", "bitmask"):
                with patch.dict(os.environ, {"MEDMAP_EXHAUSTIVE_BACKEND": backend}):
                    self.assertEqual(criteria_logic._exhaustive(logic, want), expected)

    def test_sufficiency_dispatch_and_fallback(self):
        logic = mds.Logic(("LEAF", "x"), {"x": {"kind": "CODE"}}, {})
        for backend in ("reference", "worldmask"):
            with patch.dict(os.environ, {"MEDMAP_SUFFICIENT_BACKEND": backend}):
                for want in ("T", "F"):
                    self.assertEqual(logic.sufficient({"x": "T"}, want),
                                     logic._sufficient_reference({"x": "T"}, want))
                self.assertEqual(logic.sufficient({"outside": "T"}, "T"),
                                 logic._sufficient_reference({"outside": "T"}, "T"))
        with patch.dict(os.environ, {"MEDMAP_SUFFICIENT_BACKEND": "invalid"}):
            with self.assertRaises(ValueError):
                logic.sufficient({}, "T")

    def test_invalid_backend_fails(self):
        with patch.dict(os.environ, {"MEDMAP_EXHAUSTIVE_BACKEND": "invalid"}):
            with self.assertRaises(ValueError):
                criteria_logic._exhaustive(None, "T")


if __name__ == "__main__":
    unittest.main()

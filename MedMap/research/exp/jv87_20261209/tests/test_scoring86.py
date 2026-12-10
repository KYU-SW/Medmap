"""Synthetic regression tests for strict scoring; no evaluation artifacts."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import score85
import score86


class StrictScoringTests(unittest.TestCase):
    def setUp(self):
        self.gold = {"field": {"must": ["x"], "complete": True,
                               "reasons": {"x": ["why"]}, "sources": {"x": "source"}}}
        self.output = {"field": {"x": {"reason": "why", "source": "source"}}}

    def score(self, outputs=None, golds=None, **kwargs):
        return score86.score_case(self.output if outputs is None else outputs,
                                  self.gold if golds is None else golds, ["field"], **kwargs)

    def test_correct(self):
        self.assertEqual(self.score()["case"], "FULL_PASS")

    def test_missing_or_wrong_source(self):
        for source in (None, "wrong"):
            with self.subTest(source=source):
                metadata = {"reason": "why"}
                if source is not None:
                    metadata["source"] = source
                output = {"field": {"x": metadata}}
                self.assertEqual(self.score(output)["case"], "FAIL")
                self.assertEqual(score85.score_case(output, self.gold)["case"], "FAIL")

    def test_missing_or_wrong_reason(self):
        for reason in (None, "wrong"):
            output = {"field": {"x": {"source": "source", "reason": reason}}}
            self.assertEqual(self.score(output)["case"], "FAIL")

    def test_schema_required(self):
        with self.assertRaises(TypeError):
            score86.score_case(self.output, self.gold)
        for schema in ([], None, "field"):
            with self.assertRaises(ValueError):
                score86.score_case(self.output, self.gold, schema)

    def test_missing_output_and_gold(self):
        self.assertEqual(self.score(outputs={})["case"], "FAIL")
        self.assertEqual(self.score(golds={})["case"], "FAIL")
        self.assertEqual(self.score(golds={"field": None})["case"], "FAIL")

    def test_not_evaluable(self):
        self.assertNotEqual(self.score(golds={"field": {"not_evaluable": "unknown"}})["case"], "FULL_PASS")

    def test_unverified_extra(self):
        gold = {"field": {"must": ["x"], "complete": False}}
        result = self.score(outputs={"field": ["x", "extra"]}, golds=gold)
        self.assertEqual(result["case"], "EVALUATED_PASS")
        self.assertEqual(result["fields"]["field"]["unverified_extra"], ["extra"])
        self.assertEqual(score85.score_case({"field": ["x", "extra"]}, gold)["case"], "FULL_PASS")

    def test_incomplete_or_empty_constraints_cannot_full_pass(self):
        for gold in ({"complete": False}, {"must": []}, {"complete": True},
                     {"complete": False, "must": ["x"]}):
            outputs = {"field": ["x"] if gold.get("must") else []}
            with self.subTest(gold=gold):
                self.assertNotEqual(self.score(outputs=outputs, golds={"field": gold})["case"],
                                    "FULL_PASS")

    def test_explicit_empty_gold_and_unanchored_metadata(self):
        self.assertEqual(self.score(outputs={"field": []},
                                    golds={"field": {"complete": True, "must": []}})["case"],
                         "FULL_PASS")
        for key, value in (("sources", "source"), ("reasons", ["why"])):
            with self.assertRaises(ValueError):
                self.score(outputs={"field": []}, golds={"field": {"complete": True, key: {"x": value}}})

    def test_mapping_output(self):
        from collections import UserDict
        output = UserDict({"field": UserDict({"x": UserDict({"reason": "why", "source": "source"})})})
        self.assertEqual(self.score(outputs=output)["case"], "FULL_PASS")

    def test_extra_gold_incomplete_cannot_full_pass(self):
        gold = dict(self.gold, extra={"must": ["y"], "complete": False})
        output = dict(self.output, extra=["y"])
        result = self.score(outputs=output, golds=gold)
        self.assertEqual(result["case"], "EVALUATED_PASS")
        self.assertIn("extra", result["fields"])

    def test_hard_errors(self):
        for kwargs in ({"future_info_used": True}, {"claim_errors": [("error",)]},
                       {"contract_violations": [("error",)]}):
            self.assertEqual(self.score(**kwargs)["case"], "FAIL")

    def test_malformed(self):
        for outputs, gold in (({"field": "x"}, self.gold),
                              ({"field": {"x": None}}, self.gold),
                              (self.output, {"field": {"must": "x"}}),
                              (self.output, {"field": {}}),
                              (self.output, {"field": {"not_evaluable": ""}}),
                              (self.output, {"field": {"complete": "yes"}}),
                              (self.output, {"field": {"sources": {"x": None}}})):
            with self.subTest(outputs=outputs, gold=gold):
                with self.assertRaises(ValueError):
                    self.score(outputs, gold)


if __name__ == "__main__":
    unittest.main()

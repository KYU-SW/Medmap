"""Tiny synthetic checks: no pipeline imports or evaluation artifacts."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import policy_score86 as S


class PolicyScoringTests(unittest.TestCase):
    def setUp(self):
        self.raw = {"states": ["SUPPORTED"], "alternatives": [{"disease": "X", "role": "A_ALTERNATIVE"}], "comorbidity": []}
        self.plan = {"policy": "T2", "questions": [{"key": "RECORD:glucose", "method_q": "Q2"}],
                     "tests": [{"name": "CTPA", "test_status": "CURRENT_REVIEW"}], "problems": []}
        self.gold = {"states_req": ["SUPPORTED"], "alt_req": ["X"], "q_req": ["glucose"],
                     "q_method": {"glucose": "Q2"}, "t_status": {"CTPA": ["CURRENT_REVIEW"]}}

    def test_partial_not_full(self):
        result = S.score_policy(self.raw, self.plan, self.gold)
        self.assertEqual(result["case"], "EVALUATED_PASS")
        self.assertEqual(set(result["fields"]), set(S.REQUIRED_FIELDS))
        self.assertEqual(result["fields"]["sources"]["result"], "NOT_EVALUATED")
        self.assertEqual(result["fields"]["sufficiency"]["result"], "NOT_EVALUATED")
        self.assertEqual(result["fields"]["medical_direction"]["result"], "NOT_EVALUATED")
        self.assertEqual(result["fields"]["legacy_states"]["result"], "PASS")
        self.assertEqual(result["fields"]["question_reasons"]["result"], "NOT_EVALUATED")

    def test_wrong_and_forbidden(self):
        for gold in ({"states_forb": ["SUPPORTED"]}, {"alt_forb": ["X"]},
                     {"q_method": {"glucose": "Q1"}}, {"t_forb_active": ["CTPA"]}):
            with self.subTest(gold=gold):
                self.assertEqual(S.score_policy(self.raw, self.plan, gold)["case"], "FAIL")

    def test_update_and_source_are_not_inferred(self):
        result = S.score_policy(self.raw, self.plan, {"update": {"crit_after": "MET"}, "cited": True})
        self.assertEqual(result["case"], "NOT_EVALUATED")
        self.assertEqual(result["fields"]["followup_update"]["result"], "NOT_EVALUATED")
        self.assertEqual(result["fields"]["fact_verification"]["result"], "NOT_EVALUATED")

    def test_hard_errors_fail(self):
        for kwargs in ({"claim_errors": [("CLAIM",)]}, {"contract_violations": [("CONTRACT",)]},
                       {"future_info_used": True}):
            self.assertEqual(S.score_policy(self.raw, self.plan, self.gold, **kwargs)["case"], "FAIL")


if __name__ == "__main__":
    unittest.main()

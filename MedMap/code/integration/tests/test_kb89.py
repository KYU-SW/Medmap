"""89회차: 전체판 결과에 판정 취약성·상충 표시를 붙이는 헬퍼(판정 자체는 바꾸지 않음)."""
import unittest

from medmap_integration import api_jv85 as J


def _result(leaf_states, criteria_state="MET", refuted=False, disease="MM:PE"):
    return {"run": {"sufficiency": {"criteria_state": criteria_state, "refuted": refuted, "leaf_states": leaf_states}},
            "claims": [{"disease": disease}]}


class Kb89(unittest.TestCase):
    def test_fragility_from_full_core_leaf_states(self):
        r = J._kb89(_result({"ctpa_segmental_or_proximal_defect": "T", "pe_prob_intermediate_or_high": "T"}))
        self.assertEqual(r["fragility"]["min_flips"], 1)
        self.assertNotIn("conflict", r)

    def test_conflict_when_criteria_and_refuting_both_met(self):
        ls = {"ctpa_segmental_or_proximal_defect": "T", "pe_prob_intermediate_or_high": "T", "perfusion_scan_normal": "T"}
        r = J._kb89(_result(ls, refuted=True))
        self.assertTrue(r["conflict"]["criteria_met"] and r["conflict"]["refuting_met"])
        self.assertTrue(r["conflict"]["pivots"])   # 89회차: 가르는 관찰
        self.assertTrue(r["conflict"]["checks"])   # 확인 검사

    def test_missing_or_bad_input_attaches_nothing(self):
        self.assertEqual(J._kb89({}), {})
        self.assertEqual(J._kb89(_result({"x": "T"}, disease="MM:NOPE")), {})
        self.assertEqual(J._kb89(None), {})


if __name__ == "__main__":
    unittest.main()

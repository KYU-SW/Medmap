"""EXP-00 그래프 스키마·상태 전이 단위 테스트(가상 데이터만 사용).

실행: ~/ai_env/bin/python -m unittest discover -s exp/main_ai/exp00_readiness/tests -v  (worktree 루트에서)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.evidence_graph import (  # noqa: E402
    Condition, Criterion, KnowledgeGraph, NodeType, Observation, PatientGraph, Rel, Rule, RuleState,
    Status, apply_rules, candidate_set, evaluate,
)


def toy_kg():
    kg = KnowledgeGraph()
    for s in ("chest_pain", "dyspnea", "fever"):
        kg.add_node(s, NodeType.SYMPTOM)
    for d in ("ACS", "PE", "Pneumonia"):
        kg.add_node(d, NodeType.DISEASE)
    kg.add_node("troponin", NodeType.TEST)
    kg.add_edge("chest_pain", Rel.SUGGESTS, "ACS")
    kg.add_edge("chest_pain", Rel.SUGGESTS, "PE")
    kg.add_edge("dyspnea", Rel.SUGGESTS, "PE")
    kg.add_edge("fever", Rel.SUGGESTS, "Pneumonia")
    kg.add_edge("ACS", Rel.EVALUATED_BY, "troponin")
    return kg


def obs(node, status, src, t, rec=None):
    return Observation(node, status, src, t, t if rec is None else rec)


RULE = Rule("r_acs_trop", "ACS", Condition("AND", (Criterion("chest_pain"), Criterion("troponin_drawn"))),
            subtasks=("ask_radiation", "order_ecg"))


class TestStatusSemantics(unittest.TestCase):
    def test_unrecorded_is_not_negative(self):
        pg = PatientGraph("p")
        pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
        self.assertEqual(pg.status("troponin_drawn", 10), Status.NOT_RECORDED)
        self.assertEqual(evaluate(RULE.applicability, pg, 10), RuleState.INDETERMINATE)

    def test_uncertain_and_not_tested_are_indeterminate(self):
        for st in (Status.UNCERTAIN, Status.NOT_TESTED):
            pg = PatientGraph("p")
            pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
            pg.add(obs("troponin_drawn", st, "s2", 2))
            self.assertEqual(evaluate(RULE.applicability, pg, 10), RuleState.INDETERMINATE, st)


class TestPruning(unittest.TestCase):
    def test_explicit_negative_deactivates_subtasks_only(self):
        kg = toy_kg()
        pg = PatientGraph("p")
        pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
        pg.add(obs("troponin_drawn", Status.NEGATIVE, "s2", 2))
        res = apply_rules([RULE], pg, 10)[0]
        self.assertEqual(res.state, RuleState.UNMET)
        self.assertEqual(res.active_subtasks, ())
        self.assertEqual(set(res.inactive_subtasks), {"ask_radiation", "order_ecg"})
        self.assertIn("ACS", candidate_set(kg, pg, 10))   # 질환 자체는 남는다

    def test_reactivation_after_new_observation(self):
        pg = PatientGraph("p")
        pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
        pg.add(obs("troponin_drawn", Status.NEGATIVE, "s2", 2))
        self.assertEqual(apply_rules([RULE], pg, 5)[0].state, RuleState.UNMET)
        pg.add(obs("troponin_drawn", Status.POSITIVE, "s3", 6))
        res = apply_rules([RULE], pg, 10)[0]
        self.assertEqual(res.state, RuleState.SATISFIED)
        self.assertEqual(set(res.active_subtasks), {"ask_radiation", "order_ecg"})
        self.assertEqual(apply_rules([RULE], pg, 5)[0].state, RuleState.UNMET)  # 과거 시점 재현

    def test_negative_symptom_does_not_remove_disease(self):
        kg = toy_kg()
        pg = PatientGraph("p")
        pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
        pg.add(obs("dyspnea", Status.NEGATIVE, "s2", 1))
        self.assertIn("PE", candidate_set(kg, pg, 10))


class TestLogic(unittest.TestCase):
    def test_and_or(self):
        pg = PatientGraph("p")
        pg.add(obs("a", Status.POSITIVE, "s", 1))
        pg.add(obs("b", Status.NEGATIVE, "s", 1))
        a, b, c = Criterion("a"), Criterion("b"), Criterion("c")
        self.assertEqual(evaluate(Condition("OR", (a, b)), pg, 5), RuleState.SATISFIED)
        self.assertEqual(evaluate(Condition("AND", (a, b)), pg, 5), RuleState.UNMET)
        self.assertEqual(evaluate(Condition("OR", (b, c)), pg, 5), RuleState.INDETERMINATE)
        self.assertEqual(evaluate(Condition("AND", (a, c)), pg, 5), RuleState.INDETERMINATE)
        self.assertEqual(evaluate(Criterion("b", Status.NEGATIVE), pg, 5), RuleState.SATISFIED)

    def test_satisfaction_is_not_probability(self):
        pg = PatientGraph("p")
        pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
        res = apply_rules([RULE], pg, 10)[0]
        self.assertAlmostEqual(res.satisfaction, 0.5)
        self.assertFalse(hasattr(res, "probability"))


class TestTimeAndDedup(unittest.TestCase):
    def test_as_of_excludes_future_records(self):
        pg = PatientGraph("p")
        pg.add(obs("troponin_drawn", Status.POSITIVE, "lab1", t=2, rec=8))   # 2시 채혈, 8시 결과 저장
        self.assertEqual(pg.status("troponin_drawn", 5), Status.NOT_RECORDED)
        self.assertEqual(pg.status("troponin_drawn", 8), Status.POSITIVE)

    def test_same_source_counts_once(self):
        pg = PatientGraph("p")
        pg.add(obs("finding_effusion", Status.POSITIVE, "rad_report_1", 3))
        pg.add(obs("finding_consolidation", Status.POSITIVE, "rad_report_1", 3))
        pg.add(obs("fever", Status.POSITIVE, "triage_1", 1))
        groups = pg.independent_evidence(10)
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups["rad_report_1"], {"finding_effusion", "finding_consolidation"})


class TestGraphSharing(unittest.TestCase):
    def test_disease_shared_across_symptom_paths(self):
        kg = toy_kg()
        self.assertEqual(sum(1 for n in kg.nodes if n == "PE"), 1)
        self.assertEqual(kg.diseases_from_symptoms(["chest_pain", "dyspnea"]), {"ACS", "PE"})
        with self.assertRaises(ValueError):
            kg.add_node("PE", NodeType.SYMPTOM)

    def test_working_dx_reorders_but_keeps_others(self):
        kg = toy_kg()
        pg = PatientGraph("p")
        pg.add(obs("chest_pain", Status.POSITIVE, "s1", 1))
        base = candidate_set(kg, pg, 10)
        wd = candidate_set(kg, pg, 10, working_dx="Pneumonia")
        self.assertEqual(wd[0], "Pneumonia")
        self.assertTrue(set(base) <= set(wd))


if __name__ == "__main__":
    unittest.main()

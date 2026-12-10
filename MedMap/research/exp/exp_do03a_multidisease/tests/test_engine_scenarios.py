"""질병별 독립 CDSS 엔진 — 합성 시나리오 12종 + 변형(구조 검증, 임상 정답 아님)."""
import unittest

import _common as X
from scenarios.synthetic_scenarios import scenarios, variants

ALL = scenarios() + list(variants().values())


class Expected(unittest.TestCase):
    def test_all_expected_statuses(self):
        for s in ALL:
            _kg, a = X.run(s)
            for mod, st in s.expected.items():
                self.assertEqual(a[mod].assessment_status, st, f"{s.sid}:{mod}")

    def test_excluded_never_with_current_knowledge(self):
        for s in ALL:
            for a in X.run(s)[1].values():
                self.assertNotEqual(a.assessment_status, "EXCLUDED", s.sid)
                self.assertEqual(a.exclusion_rules, [])


class UnknownIsNotNegative(unittest.TestCase):
    def test_not_mentioned_and_not_performed_are_unknown(self):
        a = X.run(X.scen("S06"))[1]["pe"]
        why = {u["concept"]: u["why"] for u in a.unknown_evidence}
        self.assertEqual(why["MM:CC_HEMOPTYSIS"], "NOT_MENTIONED")
        self.assertEqual(a.assessment_status, "UNKNOWN")
        self.assertFalse(a.contradicting_evidence)

    def test_pending_test_is_unknown(self):
        a = X.run(X.scen("S12"))[1]["pe"]
        self.assertIn("TEST_RESULT_PENDING", {u["finding_why"] for u in a.unknown_evidence})
        self.assertEqual(a.assessment_status, "UNKNOWN")

    def test_not_applicable_is_not_absence(self):
        a = X.run(X.scen("S02"))[1]["copd"]
        self.assertEqual(a.assessment_status, "NOT_APPLICABLE")
        self.assertTrue(any("≠부재" in r for r in a.uncertainty_reason))
        self.assertFalse(a.contradicting_evidence)

    def test_confirmed_absent_cue_not_used_as_exclusion(self):
        a = X.run(X.scen("S01"))[1]["pe"]
        self.assertEqual(a.assessment_status, "WEAKENED")                       # D-dimer 음성 + 비고확률만 약화 근거
        absent = [p for p in a.decision_path if p["finding_status"] == "ABSENT"]
        self.assertTrue(absent and all(not p["active"] for p in absent))
        self.assertEqual({i.concept_id for i in a.contradicting_evidence}, {"MM:DDIMER_RESULT_NEGATIVE"})


class Applicability(unittest.TestCase):
    def test_r050_requires_pretest(self):
        a = X.run(X.scen("S10b"))[1]["pe"]
        self.assertEqual(a.assessment_status, "UNKNOWN")
        r = [x for x in a.inactive_rules if x.relation_id == "R050"][0]
        self.assertEqual((r.reason, r.unmet_conditions), ("APPLICABILITY_UNMET", ("MM:PRETEST_NON_HIGH_DOCUMENTED",)))
        self.assertEqual(X.run(X.scen("S10c"))[1]["pe"].assessment_status, "WEAKENED")

    def test_r041_active_malignancy_condition(self):
        a = X.run(X.scen("S10"))[1]["pe"]
        self.assertIn("R041", {x.relation_id for x in a.inactive_rules if x.reason == "APPLICABILITY_UNMET"})
        self.assertNotIn("MM:HX_MALIGNANCY", {i.concept_id for i in a.supporting_evidence})

    def test_inapplicable_rule_does_not_delete_candidate(self):
        a = X.run(X.scen("S10"))[1]["pe"]
        self.assertEqual(a.assessment_status, "SUPPORTED")

    def test_ablation_ignoring_conditions_changes_result(self):
        """비교용: 조건 무시 시 S10b 가 WEAKENED 로 바뀜 → 조건 관문이 결과를 바꾸는 지점임을 확인(정답 아님)."""
        from md03a.engine import evaluate
        store, mis = X.core()
        pe = [m for m in mis if m.module.module_id == "pe"][0]
        s = X.scen("S10b")
        self.assertEqual(evaluate(store, pe, X.kg_of(s), ablation_ignore_conditions=True).assessment_status, "WEAKENED")

    def test_prohibited_and_reference_rules_never_trigger(self):
        for s in ALL:
            for a in X.run(s)[1].values():
                trig = {r.relation_id for r in a.triggered_rules if r.state == "TRIGGERED"}
                self.assertFalse(trig & {"R057", "R058", "R060", "R061", "R062", "R003", "R004", "R014", "R015", "R030", "R031"}, s.sid)


class Mapping(unittest.TestCase):
    def test_general_chest_pain_is_not_pleuritic(self):
        _kg, a = X.run_evs([X.copd_hx(), X.ev("cp", "HP:0100749")], [X.EXAC])
        self.assertEqual(a["pe"].assessment_status, "UNKNOWN")
        self.assertNotIn("MM:PLEURITIC_CHEST_PAIN", {i.concept_id for i in a["pe"].supporting_evidence})

    def test_bilateral_leg_is_not_unilateral(self):
        _kg, a = X.run_evs([X.copd_hx(), X.ev("leg", "MM:CC_LEG_PAIN_OR_SWELLING", laterality="BILATERAL")])
        self.assertEqual(a["pe"].assessment_status, "UNKNOWN")

    def test_related_mapping_not_used(self):
        _kg, a = X.run_evs([X.copd_hx(), X.ev("pl", "HP:0033771", mapping="RELATED_MATCH")])
        self.assertEqual(a["pe"].assessment_status, "UNKNOWN")

    def test_ddimer_positive_not_support(self):
        a = X.run(X.scen("S05"))[1]["pe"]
        self.assertEqual(a.assessment_status, "UNKNOWN")
        self.assertIn("NOT_INFORMATIVE", {i.role for i in a.supporting_evidence})


class Time(unittest.TestCase):
    def test_future_evidence_excluded(self):
        a0 = X.run(X.scen("S05_T0"))[1]["pe"]
        self.assertIn(("dd", "AVAILABLE_AFTER_AS_OF"), a0.temporal_information["excluded_after_as_of"])
        b = X.run(X.scen("S04"))[1]["pe"]
        self.assertEqual(a0.uncertainty_reason, b.uncertainty_reason)

    def test_s11_changes_over_time(self):
        self.assertEqual(X.run(X.scen("S11_T0"))[1]["pe"].assessment_status, "UNKNOWN")
        self.assertEqual(X.run(X.scen("S11"))[1]["pe"].assessment_status, "SUPPORTED")

    def test_past_current_finding_not_used_as_current(self):
        kg, a = X.run_evs([X.copd_hx(), X.ev("he_old", "HP:0002105", avail=-30000, temporality="PAST")])
        self.assertEqual(a["pe"].assessment_status, "UNKNOWN")


class StatesAndRecords(unittest.TestCase):
    def test_exacerbation_scope_only_with_hypothesis(self):
        _kg, a = X.run_evs([X.copd_hx(), X.ev("tp", "HP:0002789", "Sign")])
        self.assertNotIn("MM:RR", {i.concept_id for i in a["copd"].supporting_evidence if i.role == "EXPLAINED_BY_STATE"})
        _kg, b = X.run_evs([X.copd_hx(), X.ev("tp", "HP:0002789", "Sign")], [X.EXAC])
        self.assertIn("MM:RR", {i.concept_id for i in b["copd"].supporting_evidence if i.role == "EXPLAINED_BY_STATE"})

    def test_explanation_does_not_remove_pe_path(self):
        a = X.run(X.scen("S07"))[1]
        self.assertEqual((a["copd"].assessment_status, a["pe"].assessment_status), ("SUPPORTED", "SUPPORTED"))

    def test_conflict_requires_review(self):
        a = X.run(X.scen("S08"))[1]["pe"]
        self.assertEqual(a.assessment_status, "CONFLICT")
        self.assertTrue(a.review_required)

    def test_no_knowledge_module_reports_not_executable(self):
        from md03a.engine import evaluate
        from md03a.module_loader import index_modules, load_module_file, extra_module_paths
        from ontology.builder import build_store
        store, _ = build_store()
        mods = [load_module_file(p) for p in extra_module_paths()]
        for mi in index_modules(store, mods):
            a = evaluate(store, mi, X.kg_of(X.scen("S03"), store))
            self.assertEqual((a.assessment_status, a.executable), ("UNKNOWN", False))
            self.assertEqual(a.uncertainty_reason, ("NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE",))


if __name__ == "__main__":
    unittest.main()

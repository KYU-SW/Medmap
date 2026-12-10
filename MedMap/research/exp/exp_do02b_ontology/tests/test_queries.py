"""Q1~Q15 질의(합성 환자·온톨로지 지식)."""
import unittest

import _common as X
from ontology import query as Q
from ontology.patient_kg import HypothesisInput, build_patient_kg


def S():
    return X.full_store()[0]


def kg_basic():
    evs = [X.ev("e1", "MM:COPD", "Disease", "PRESENT", -10000, source_type="PROBLEM_LIST"),
           X.ev("e2", "HP:0002094"), X.ev("e3", "HP:0002105", status="NOT_MENTIONED"),
           X.ev("e4", "MM:PLEURITIC_CHEST_PAIN", status="ABSENT"),
           X.ev("e5", "MM:PE", "Disease", "PRESENT", 120, ta="NOT_AVAILABLE_AS_OF", source_type="DISCHARGE_SUMMARY",
                provenance={"diagnosis_status": "CONFIRMED"})]
    return build_patient_kg(S(), "SYN1", "ENC1", X.T0, evs, [HypothesisInput("h1", "MM:COPD_EXACERBATION", "EXPERIMENTAL_ASSIGNED")])


class Hierarchy(unittest.TestCase):
    def test_q1_subtypes_lung(self):
        r = Q.q1_subtypes(S(), "MM:NSCLC")
        self.assertEqual({n for n, _d, _p in r.items}, {"MM:LUNG_ADENOCARCINOMA", "MM:LUNG_SQUAMOUS_CELL_CARCINOMA", "MM:NON_SQUAMOUS_NSCLC"})
        self.assertEqual(r.inference_kind, "HIERARCHY_INFERENCE")
        snomed_only = Q.q1_subtypes(S(), "MM:NSCLC", sources={"SRC:SNOMEDCT_INT"})
        self.assertEqual(snomed_only.items, [])                      # SNOMED 는 선암·편평상피암을 NSCLC 아래에 두지 않음

    def test_q2_supertypes(self):
        ups = {n for n, _d, _p in Q.q2_supertypes(S(), "MM:LUNG_ADENOCARCINOMA").items}
        self.assertTrue({"MM:NSCLC", "MM:LUNG_MALIGNANT_EPITHELIAL_NEOPLASM", "MM:LUNG_MALIGNANT_NEOPLASM", "MM:LUNG_CARCINOMA"} <= ups)
        self.assertIn("MM:PE", {n for n, _d, _p in Q.q2_supertypes(S(), "MM:ACUTE_PE").items})

    def test_disagreement_by_source(self):
        d = Q.hierarchy_disagreements(S(), "MM:LUNG_SQUAMOUS_CELL_CARCINOMA", "MM:NSCLC")
        self.assertEqual((d["SRC:HPO"], d["SRC:SNOMEDCT_INT"], d["SRC:NCIT_UMLS"]), (True, False, False))
        d2 = Q.hierarchy_disagreements(S(), "MM:LUNG_ADENOCARCINOMA", "MM:NSCLC")
        self.assertEqual((d2["SRC:HPO"], d2["SRC:SNOMEDCT_INT"], d2["SRC:NCIT_UMLS"]), (True, False, True))

    def test_upward_only_pleuritic(self):
        """일반 흉통의 하위로 흉막성 흉통이 있지만 일반 흉통 → 흉막성 유도는 없다(Q1 은 개념 계층 조회일 뿐)."""
        self.assertIn("MM:PLEURITIC_CHEST_PAIN", {n for n, _d, _p in Q.q1_subtypes(S(), "MM:CC_CHEST_PAIN").items})
        kg = build_patient_kg(S(), "SYN", "E", X.T0, [X.ev("c1", "HP:0100749")])
        self.assertFalse([1 for _o, anc, _p in kg.hierarchy_derived if anc == "MM:PLEURITIC_CHEST_PAIN"])
        self.assertEqual({o.concept_id for o in kg.observations.values()}, {"MM:CC_CHEST_PAIN"})


class Knowledge(unittest.TestCase):
    def test_q3_state_explains(self):
        pres = {c for c, _r, _u in Q.q3_explainable_findings(S(), "MM:COPD_PRESENT").items}
        exac = {c for c, _r, _u in Q.q3_explainable_findings(S(), "MM:COPD_EXACERBATION").items}
        self.assertEqual(pres, {"MM:CC_DYSPNEA", "MM:CC_COUGH"})
        self.assertEqual(exac, {"MM:CC_DYSPNEA", "MM:RR", "MM:HR", "MM:SPO2"})
        self.assertIn("MM:CC_CHEST_PAIN", {c for c, _r, _u in Q.q3_explainable_findings(S(), "MM:COPD_EXACERBATION").reference_only})

    def test_q4_shared(self):
        r = dict(Q.q4_shared_findings(S(), "MM:COPD", "MM:PE").items)
        self.assertEqual(set(r["DECLARED_SHARED_NONSPECIFIC"]), {"MM:CC_DYSPNEA", "MM:RR", "MM:HR", "MM:SPO2"})
        r2 = dict(Q.q4_shared_findings(S(), "MM:HEART_FAILURE", "MM:PNEUMONIA", include=("UNVALIDATED",)).items)
        self.assertIn("MM:CC_DYSPNEA", r2["BOTH_CAN_EXPLAIN"])               # 합성 모듈: 미검증 포함 질의에서만 보임
        r3 = dict(Q.q4_shared_findings(S(), "MM:HEART_FAILURE", "MM:PNEUMONIA").items)
        self.assertEqual(r3["BOTH_CAN_EXPLAIN"], [])                         # 기본(ACTIVE 만)에서는 합성 관계 미사용

    def test_q5_review_cues(self):
        r = Q.q5_review_cues(S(), "MM:PE")
        self.assertEqual({x[0] for x in r.items}, {"MM:PLEURITIC_CHEST_PAIN", "MM:CC_HEMOPTYSIS", "MM:UNILATERAL_LEG_PAIN_OR_SWELLING"})
        self.assertTrue([x for x in r.items if x[0] == "MM:CC_HEMOPTYSIS" and x[3]])        # 단일 점수표 항목 표시
        self.assertIn("MM:BNP_RESULT_ELEVATED", {x[0] for x in r.reference_only})

    def test_q6_test_conditions(self):
        rows = Q.q6_test_conditions(S(), "MM:DDIMER").items
        self.assertTrue([r for r in rows if r[0] == "WEAKENS_HYPOTHESIS" and r[4] == ("MM:PRETEST_NON_HIGH_DOCUMENTED",)])
        self.assertTrue([r for r in rows if r[0] == "NOT_INFORMATIVE_FOR" and r[1] == "MM:DDIMER_RESULT_POSITIVE"])
        self.assertTrue([r for r in rows if r[0] == "CONDITION" and r[1] == "MM:COND_DDIMER_LOW_SPECIFICITY"])
        self.assertTrue([r for r in Q.q6_test_conditions(S(), "MM:FERRITIN").items if r[0] == "REFERENCE_RANGE"])

    def test_q8_provenance(self):
        r = Q.q8_provenance(S(), "R041").items[0]
        self.assertEqual(r["permitted_use"], "ACTIVE_FOR_REASONING")
        self.assertIn("활성", r["applicability"])
        self.assertEqual([s[0] for s in r["sources"]], ["S08", "S10", "S01"])

    def test_q9_codes(self):
        codes = {(s, c, m) for s, c, m, _p, _v in Q.q9_codes(S(), "MM:COPD_EXACERBATION").items}
        self.assertIn(("SNOMEDCT", "195951007", "RELATED_MATCH"), codes)
        self.assertTrue(Q.q9_codes(S(), "MM:RESP_INFECTION_SIGNS").notes)

    def test_q11_conflicts(self):
        items = dict(Q.q11_conflicts_duplicates(S()).items)
        # R020(USE)·R072(CONTEXT)는 같은 (COPD 악화, COEXISTENCE_PLAUSIBLE, PE) — 근거·사용 허용이 달라 둘 다 보존, 중복으로 보고
        self.assertEqual(items["DUPLICATE_TRIPLES"], [(("MM:COPD_EXACERBATION", "COEXISTENCE_PLAUSIBLE", "MM:PE"), ["MIG-R020", "MIG-R072"])])
        self.assertEqual({g for g, _ in items["DECLARED_CONFLICT_GROUPS"]}, {"CG-LC-ADENO-PARENT", "CG-LC-SCC-PARENT"})
        s = X.fresh_full_store()
        from dataclasses import replace
        s.add_assertion(replace(s.assertions["MIG-R021#2"], assertion_id="SYN-CONFLICT", predicate="DISCRIMINATING_FOR_REVIEW"))
        self.assertTrue(dict(Q.q11_conflicts_duplicates(s).items)["CONFLICTING_PREDICATES"])

    def test_q12_bundle(self):
        r = dict(Q.q12_coexistence_bundle(S(), "MM:COPD", "MM:PE").items)
        self.assertEqual({x[2] for x in r["COEXISTENCE_PLAUSIBLE"]}, {"R020"})
        allp = dict(Q.q12_coexistence_bundle(S(), "MM:COPD", "MM:PE", include=("ACTIVE_FOR_REASONING", "REFERENCE_ONLY")).items)
        self.assertEqual({x[2] for x in allp["COEXISTENCE_PLAUSIBLE"]}, {"R020", "R072"})


class Patient(unittest.TestCase):
    def test_q7_q13_missing_vs_negative(self):
        kg = kg_basic()
        need = {c: s for c, s, _r in Q.q7_missing_information(S(), kg, "MM:PE").items}
        self.assertEqual(need["MM:CC_HEMOPTYSIS"], "NOT_MENTIONED")
        self.assertNotIn("MM:PLEURITIC_CHEST_PAIN", need)                 # 확인된 음성은 미확인 아님
        self.assertEqual(need["MM:PRETEST_NON_HIGH_DOCUMENTED"], "NOT_IN_RECORD")
        m = dict(Q.q13_missing_vs_negative(S(), kg, ["MM:CC_HEMOPTYSIS", "MM:PLEURITIC_CHEST_PAIN", "MM:UNILATERAL_LEG_PAIN_OR_SWELLING"]).items)
        self.assertEqual(m, {"MM:CC_HEMOPTYSIS": "NOT_MENTIONED(음성 아님)", "MM:PLEURITIC_CHEST_PAIN": "CONFIRMED_NEGATIVE",
                             "MM:UNILATERAL_LEG_PAIN_OR_SWELLING": "NO_RECORD(음성 아님)"})

    def test_q10_q14(self):
        kg = kg_basic()
        self.assertEqual(Q.q10_excluded_after_asof(kg).items, [("e5", "NOT_AVAILABLE_AS_OF")])
        from ontology.patient_kg import to_m3_inputs
        m = to_m3_inputs(S(), kg)
        un = dict(Q.q14_unused_patient_info(kg, m).items)
        self.assertEqual(un["e5"], "EXCLUDED:NOT_AVAILABLE_AS_OF")

    def test_q15_impact(self):
        import coexistence_audit as M3
        from ontology import m3m4_adapter as AD
        from ontology.patient_kg import to_m3_inputs
        cases = [("hemo", [X.ev("h1", "MM:COPD", "Disease", "PRESENT", -9999), X.ev("h2", "HP:0002105")]),
                 ("dysp", [X.ev("d1", "MM:COPD", "Disease", "PRESENT", -9999), X.ev("d2", "HP:0002094")])]

        def run(store, evs):
            kg = build_patient_kg(store, "SYN", "E", X.T0, evs, [HypothesisInput("x", "MM:COPD_EXACERBATION", "EXPERIMENTAL_ASSIGNED")])
            m = to_m3_inputs(store, kg)
            return M3.audit(m.asof, m.chronic, AD.ontology_to_kb(store), extra_items=m.extra_items).decision
        r = Q.q15_impact(S(), "R035", cases, run)
        self.assertEqual(r.items, [("hemo", "COEXISTENCE_REVIEW", "HOLD_MISSING_INFORMATION")])
        self.assertIn("MM:CC_HEMOPTYSIS", r.notes[0])
        self.assertEqual(Q.q15_impact(S(), "LC-H-HPO-1", cases, run).items, [])     # 폐암 계층 변경은 COPD·PE 판정에 영향 없음


if __name__ == "__main__":
    unittest.main()

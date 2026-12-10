"""EXP-DO-03A-R1 PART C 합성 시연 unittest. 실행: cd research_c/demo && python3 -B -m unittest -v test_module_selection
합성 환자만 사용(환자 데이터 없음). 의학 지식은 01B relations.yaml(USE)·02B RESOLUTION·03A 모듈 파일을 import 로만 읽는다.
기대값은 '구조 성질'(보존·비활성·보류·대칭 공격 → 검토)만 시험한다. 임상 정답을 시험하지 않는다.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_selection as M  # noqa: E402

K = M.load_knowledge()
P = "MM:"


def obs(i, c, s="PRESENT", t=0):
    return M.Obs(f"o{i}", P + c, s, t, f"SYN-{i}")


def base_case(extra=(), conditions=None, states=None, as_of=100):
    o = [obs(1, "CC_DYSPNEA"), obs(2, "HR"), obs(3, "RR")] + list(extra)
    st = {P + "COPD_PRESENT": "DIAGNOSIS_RECORD", P + "COPD_EXACERBATION": "HYPOTHESIS"} if states is None else states
    return M.PatientCase(as_of, o, st, dict(conditions or {}), confirmed_diagnoses=(P + "COPD",))


def rule(res, rid, finding=None, disease=None):
    rs = [r for r in res.rules.values() if r["rid"] == rid and (finding is None or r["finding"] == P + finding)
          and (disease is None or r["disease"] == P + disease)]
    assert len(rs) == 1, (rid, finding, disease, len(rs))
    return rs[0]


class TestKnowledgeScope(unittest.TestCase):
    def test_only_use_relations_trigger_and_others_preserved(self):
        res = M.run_full(K, base_case([obs(9, "CC_CHEST_PAIN")]))
        for r in res.rules.values():
            if r["triggered"]:
                self.assertEqual(r["scope"], "USE")
        r14 = rule(res, "R014")                        # USE_AS_CONTEXT_ONLY
        self.assertEqual(r14["rule_state"], "INACTIVE_SCOPE")
        self.assertIn(r14["key"], res.rules)          # 원본 보존(삭제 아님)
        self.assertEqual(len(res.rules), len(K.edges))

    def test_relations_file_unchanged(self):
        before = M.sha256(M.RELATIONS_PATH)
        M.run_full(K, base_case())
        self.assertEqual(before, M.sha256(M.RELATIONS_PATH))
        self.assertEqual(before, K.relations_sha)

    def test_no_weights_or_probabilities_in_output(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS")]))
        def walk(x):
            if isinstance(x, float):
                self.fail(f"수치(float) 출력 발견: {x}")
            if isinstance(x, dict):
                for k2, v in x.items():
                    self.assertNotIn(str(k2).lower(), ("probability", "weight", "score"))
                    walk(v)
            elif isinstance(x, (list, tuple, set)):
                for v in x:
                    walk(v)
        walk(res.summary())
        walk(res.selection)


class TestStep1Candidates(unittest.TestCase):
    def test_pe_kept_although_not_in_confirmed_list(self):
        res = M.run_full(K, base_case())
        self.assertEqual(res.candidates["pe"]["status"], "CANDIDATE")
        self.assertFalse(res.candidates["pe"]["in_confirmed_list"])
        self.assertTrue(res.candidates["copd"]["in_confirmed_list"])

    def test_module_without_evidence_still_candidate(self):
        res = M.run_full(K, M.PatientCase(0, [], {}, {}))
        self.assertEqual({v["status"] for v in res.candidates.values()}, {"CANDIDATE"})


class TestStep2Alignment(unittest.TestCase):
    def test_general_chest_pain_not_mapped_to_pleuritic(self):
        res = M.run_full(K, base_case([obs(9, "CC_CHEST_PAIN")]))
        self.assertFalse(rule(res, "R033")["triggered"])
        types = {(x["patient"], x["relation_concept"], x["type"]) for x in res.alignment["non_exact"]}
        self.assertIn((P + "CC_CHEST_PAIN", P + "PLEURITIC_CHEST_PAIN", "BLOCKED_BY_HARD_CONSTRAINT"), types)

    def test_pleuritic_exact_and_narrower_recorded_separately(self):
        res = M.run_full(K, base_case([obs(9, "PLEURITIC_CHEST_PAIN")]))
        self.assertTrue(rule(res, "R033")["triggered"])
        types = {(x["relation_concept"], x["type"]) for x in res.alignment["non_exact"]}
        self.assertIn((P + "CC_CHEST_PAIN", "NARROWER_NOT_MERGED"), types)


class TestStep3Applicability(unittest.TestCase):
    def test_ddimer_negative_condition_unknown_is_held(self):
        res = M.run_full(K, base_case([obs(5, "DDIMER_RESULT_NEGATIVE")]))
        r = rule(res, "R050")
        self.assertEqual(r["rule_state"], "UNCONFIRMED")
        self.assertIn(P + "PRETEST_NON_HIGH_DOCUMENTED", r["need_info"])
        self.assertFalse(r["triggered"])

    def test_ddimer_negative_condition_absent_is_unmet(self):
        res = M.run_full(K, base_case([obs(5, "DDIMER_RESULT_NEGATIVE")], {P + "PRETEST_NON_HIGH_DOCUMENTED": "ABSENT"}))
        self.assertEqual(rule(res, "R050")["rule_state"], "UNMET")

    def test_ddimer_negative_condition_met(self):
        res = M.run_full(K, base_case([obs(5, "DDIMER_RESULT_NEGATIVE")], {P + "PRETEST_NON_HIGH_DOCUMENTED": "PRESENT"}))
        self.assertEqual(rule(res, "R050")["rule_state"], "MET")
        self.assertTrue(rule(res, "R050")["triggered"])

    def test_condition_conflict(self):
        res = M.run_full(K, base_case([obs(5, "DDIMER_RESULT_NEGATIVE")], {P + "PRETEST_NON_HIGH_DOCUMENTED": "CONFLICT"}))
        self.assertEqual(rule(res, "R050")["rule_state"], "CONFLICT")

    def test_temporal_not_applicable(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS", t=500)]))
        self.assertEqual(rule(res, "R035")["rule_state"], "TEMPORAL_NA")

    def test_state_inactive_explains_rules_unmet(self):
        res = M.run_full(K, base_case(states={P + "COPD_PRESENT": "DIAGNOSIS_RECORD"}))
        self.assertEqual(rule(res, "R011")["rule_state"], "UNMET")          # ECOPD 가설 없음
        self.assertTrue(rule(res, "R001")["triggered"])

    def test_unknown_finding_is_not_negative(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS", "UNKNOWN")]))
        r = rule(res, "R035")
        self.assertEqual(r["rule_state"], "UNCONFIRMED")
        self.assertIn(P + "CC_HEMOPTYSIS", r["need_info"])

    def test_absent_finding_not_used_as_exclusion(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS", "ABSENT")]))
        self.assertFalse(rule(res, "R035")["triggered"])
        self.assertNotIn(P + "PE", res.selection)                         # 배제 논증을 만들지 않음


class TestStep4And5(unittest.TestCase):
    def test_shared_node_single_and_overlap_not_conflict(self):
        res = M.run_full(K, base_case())
        n = res.graph[P + "CC_DYSPNEA"]
        self.assertEqual(n["obs_ids"], ("o1",))
        self.assertTrue(n["explains_multiple"])
        ov = [c for c in res.conflicts if c["type"] == "OVERLAP_SHARED_EVIDENCE" and c["concept"] == P + "CC_DYSPNEA"]
        self.assertEqual(len(ov), 1)
        self.assertFalse(ov[0]["is_conflict"])

    def test_paths_have_sources_and_no_depth(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS")]))
        for m, ps in res.paths.items():
            for p in ps:
                self.assertTrue(p["sources"])
                self.assertNotIn("depth", p)

    def test_duplicate_observations_one_argument(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS"), obs(5, "CC_HEMOPTYSIS")]))
        args = res.selection[P + "PE"]["arguments"]
        self.assertEqual([a for a in args if "HEMOPTYSIS" in a], ["REVIEW_CUE:" + P + "CC_HEMOPTYSIS"])


class TestStep6And7(unittest.TestCase):
    def setUp(self):
        self.case = base_case([obs(4, "CC_HEMOPTYSIS"), obs(5, "DDIMER_RESULT_NEGATIVE")],
                              {P + "PRETEST_NON_HIGH_DOCUMENTED": "PRESENT"})

    def test_support_vs_weaken_detected_and_unresolved(self):
        res = M.run_full(K, self.case)
        self.assertIn(("SUPPORT_VS_WEAKEN", P + "PE"), {(c["type"], c["concept"]) for c in res.conflicts})
        sel = res.selection[P + "PE"]
        self.assertEqual(sel["verdict"], "UNRESOLVED_REVIEW")
        self.assertEqual(set(sel["arguments"].values()), {"UNDECIDED"})

    def test_unsourced_priority_rejected(self):
        with self.assertRaises(M.DemoError):
            M.run_full(K, self.case, priorities=[{"winner": "R050", "loser": "R035", "source": ""}])

    def test_review_cue_alone_accepted(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS")]))
        self.assertEqual(res.selection[P + "PE"]["verdict"], "REVIEW_ARGUMENT_ACCEPTED")

    def test_weakening_alone_not_exclusion(self):
        res = M.run_full(K, base_case([obs(5, "DDIMER_RESULT_NEGATIVE")], {P + "PRETEST_NON_HIGH_DOCUMENTED": "PRESENT"}))
        self.assertEqual(res.selection[P + "PE"]["verdict"], "WEAKENING_ONLY")
        self.assertEqual(res.candidates["pe"]["status"], "CANDIDATE")

    def test_record_conflict_not_auto_resolved(self):
        res = M.run_full(K, base_case([obs(4, "CC_HEMOPTYSIS"), obs(6, "CC_HEMOPTYSIS", "ABSENT")]))
        self.assertEqual(rule(res, "R035")["rule_state"], "CONFLICT")
        rc = [c for c in res.conflicts if c["type"] == "RECORD_CONFLICT"]
        self.assertEqual(rc[0]["resolution"], "PHYSICIAN_REVIEW")

    def test_treatment_conflict_not_evaluable(self):
        res = M.run_full(K, self.case)
        t = [c for c in res.conflicts if c["type"] == "TREATMENT_RECOMMENDATION"]
        self.assertIsNone(t[0]["is_conflict"])

    def test_test_condition_unconfirmed_reported(self):
        res = M.run_full(K, base_case([obs(5, "DDIMER_RESULT_NEGATIVE")]))
        self.assertIn("TEST_CONDITION_UNCONFIRMED", {c["type"] for c in res.conflicts})


class TestGroundedAbstract(unittest.TestCase):
    """의미론 자체(의학 무관 추상 그래프)."""
    def test_chain(self):
        lab = M.grounded(["a", "b", "c"], {("a", "b"), ("b", "c")})
        self.assertEqual(lab, {"a": "IN", "b": "OUT", "c": "IN"})

    def test_mutual_attack_undecided(self):
        self.assertEqual(M.grounded(["a", "b"], {("a", "b"), ("b", "a")}), {"a": "UNDECIDED", "b": "UNDECIDED"})

    def test_odd_cycle_undecided(self):
        lab = M.grounded(["a", "b", "c"], {("a", "b"), ("b", "c"), ("c", "a")})
        self.assertEqual(set(lab.values()), {"UNDECIDED"})


class TestStep8Incremental(unittest.TestCase):
    def test_incremental_equals_full_and_scope_limited(self):
        case = base_case()
        eng = M.IncrementalEngine(K, M.PatientCase(case.as_of, list(case.observations), dict(case.states), dict(case.conditions)))
        steps = [("obs", obs(4, "CC_HEMOPTYSIS")), ("obs", obs(5, "DDIMER_RESULT_NEGATIVE")),
                 ("cond", (P + "PRETEST_NON_HIGH_DOCUMENTED", "PRESENT")), ("obs", obs(9, "PLEURITIC_CHEST_PAIN")),
                 ("retract", "o4")]
        for kind, x in steps:
            if kind == "obs":
                eng.add_observation(x)
            elif kind == "cond":
                eng.set_condition(*x)
            else:
                eng.retract_observation(x)
            full = M.run_full(K, M.PatientCase(eng.case.as_of, list(eng.case.observations), dict(eng.case.states),
                                               dict(eng.case.conditions)))
            self.assertEqual(eng.res.summary(), full.summary(), kind)
            self.assertLess(len(eng.last_affected), len(K.edges))

    def test_retraction_restores_previous(self):
        case = base_case()
        eng = M.IncrementalEngine(K, M.PatientCase(case.as_of, list(case.observations), dict(case.states), {}))
        before = eng.res.summary()
        eng.add_observation(obs(4, "CC_HEMOPTYSIS"))
        self.assertNotEqual(before, eng.res.summary())
        eng.retract_observation("o4")
        self.assertEqual(before, eng.res.summary())

    def test_as_of_change(self):
        case = base_case([obs(4, "CC_HEMOPTYSIS", t=150)])
        eng = M.IncrementalEngine(K, case)
        self.assertEqual(rule(eng.res, "R035")["rule_state"], "TEMPORAL_NA")
        eng.set_as_of(200)
        self.assertTrue(rule(eng.res, "R035")["triggered"])


class TestDeterminism(unittest.TestCase):
    def test_order_independent(self):
        a = base_case([obs(4, "CC_HEMOPTYSIS"), obs(5, "DDIMER_RESULT_NEGATIVE")])
        b = M.PatientCase(a.as_of, list(reversed(a.observations)), dict(a.states), dict(a.conditions))
        self.assertEqual(M.run_full(K, a).summary(), M.run_full(K, b).summary())


if __name__ == "__main__":
    unittest.main()

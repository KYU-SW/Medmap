"""마이그레이션 전후 M3·M4 동일 판정(합성 입력만, 실제 DEV 재실행 없음). 01B tests/fixtures 재사용."""
import io
import random
import sys
import unittest
from dataclasses import replace

import _common as X
from ontology import m3m4_adapter as AD

sys.path.insert(0, str(X.EXP / "exp_do01b_coexistence" / "tests"))
import fixtures as F  # noqa: E402  (01B 합성 fixture 재사용)
import coexistence_audit as M3  # noqa: E402
import baseline_m1 as M1  # noqa: E402

KL = AD.KL
PLEUR, UNI = "EXT:HP:0033771", "EXT:HP:0012514|HP:0012398 + HP:0012833(Unilateral)"
CTX = (M3.ChronicContext(present=True, present_evidence="hx:copd", exacerbation_origin="EXPERIMENTAL_ASSIGNED"),
       M3.ChronicContext(present=True, present_evidence="hx:copd"),
       M3.ChronicContext(present=True, present_evidence="hx:copd", exacerbation_origin="PHYSICIAN_RECORDED", exacerbation_source_event="e1"),
       M3.ChronicContext())


def kbs():
    s, _ = X.full_store()
    return AD.ontology_to_kb(s), KL.load_relations()


def random_case(rng):
    conc = ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_COUGH", "CC_LEG_PAIN_OR_SWELLING", "HX_VTE", "HX_AF",
            "HX_MALIGNANCY", "AGE_OVER_65", "HX_RECENT_SURGERY_OR_FRACTURE", "HX_IMMOBILIZATION")
    rows = [F.R(j + 1, c, "2100-01-01T09:30", value_category=v) for j, c in enumerate(conc)
            for v in [rng.choice(("PRESENT", "ABSENT", None))] if v]
    for j, (c, lo, hi, u) in enumerate((("HR", 50, 150, "bpm"), ("RR", 10, 40, "insp/min"), ("SPO2", 80, 100, "%"))):
        if rng.random() < 0.7:
            rows.append(F.V(20 + j, c, str(rng.randint(lo, hi)), u))
    for j, c in enumerate(("DDIMER", "BNP")):
        if rng.random() < 0.5:
            rows.append(F.LAB(30 + j, c, rng.choice(("ABNORMAL", "NORMAL"))))
    extra = {}
    for c in (PLEUR, UNI, "PRETEST_NON_HIGH_DOCUMENTED", "ACTIVE_MALIGNANCY_DOCUMENTED"):
        st = rng.choice(("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE", "NO_RECORD", None))
        if st:
            extra.update(F.extra(c, st, t=None if st == "NO_RECORD" else "2100-01-01T10:00"))
    return F.asof(rows), extra, rng.choice(CTX)


class Structural(unittest.TestCase):
    def test_kb_identical(self):
        ont, ref = kbs()
        self.assertEqual(AD.compare_kb(ont, ref), [])
        self.assertEqual(KL.use_count_statement(ont), KL.use_count_statement(ref))

    def test_core_only_store_also_identical(self):
        s, _ = X.core_store()
        self.assertEqual(AD.compare_kb(AD.ontology_to_kb(s), KL.load_relations()), [])


class Behavioral(unittest.TestCase):
    def test_m3_m4_identical_on_random_synthetic_inputs(self):
        """무작위 합성 입력 1500건(확장 소견·적용 조건·만성 맥락 4종 포함): M3 AuditResult 전체·M4 결과 전체가 같다."""
        ont, ref = kbs()
        rng = random.Random(20261124)
        seen = set()
        for i in range(1500):
            a, extra, ctx = random_case(rng)
            r1, r2 = M3.audit(a, ctx, ont, extra_items=extra), M3.audit(a, ctx, ref, extra_items=extra)
            self.assertEqual(r1, r2, i)
            seen.add(r1.decision)
            for ex in (True, False):
                self.assertEqual(M1.baseline_m4_pct(a, ont, ex), M1.baseline_m4_pct(a, ref, ex), i)
        self.assertTrue({"COEXISTENCE_REVIEW", "HOLD_MISSING_INFORMATION", "NOT_APPLICABLE"} <= seen, seen)

    def test_no_additional_signal_path_identical(self):
        """NO_ADDITIONAL_SIGNAL 경로(모든 구별 근거 확인 음성 + 적용 조건 충족)도 동일."""
        ont, ref = kbs()
        base = [F.P(1, "CC_DYSPNEA"), F.LAB(2, "DDIMER", "NORMAL"), F.AB(3, "CC_HEMOPTYSIS")]
        extra = {}
        for c in (PLEUR, UNI):
            extra.update(F.extra(c, "CONFIRMED_NEGATIVE"))
        extra.update(F.extra("PRETEST_NON_HIGH_DOCUMENTED", "CONFIRMED_POSITIVE"))
        r1, r2 = M3.audit(F.asof(base), CTX[0], ont, extra_items=extra), M3.audit(F.asof(base), CTX[0], ref, extra_items=extra)
        self.assertEqual((r1, r1.decision), (r2, "NO_ADDITIONAL_SIGNAL"))

    def test_01b_relations_testsuite_passes_with_ontology_kb(self):
        """01B tests/test_relations_kb.py(46관계 판정 테스트 전체)를 온톨로지 유래 지식으로 다시 실행 — 01B 테스트 코드는 수정하지 않고
        모듈 안의 kb() 만 대체한다."""
        import importlib
        T = importlib.import_module("test_relations_kb")
        ont, _ = kbs()
        orig = T.kb
        T.kb = lambda: replace(ont)
        try:
            suite = unittest.defaultTestLoader.loadTestsFromModule(T)
            res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        finally:
            T.kb = orig
        self.assertTrue(res.wasSuccessful(), (res.failures, res.errors))
        self.assertGreaterEqual(res.testsRun, 20)

    def test_m1_graph_same_edges(self):
        ont, ref = kbs()
        self.assertEqual(M1.build_m1_graph(ont)[1], M1.build_m1_graph(ref)[1])
        a = F.asof([F.V(1, "HR", "120", "bpm"), F.P(2, "CC_HEMOPTYSIS")])
        self.assertEqual(M1.baseline_m1(a, ont), M1.baseline_m1(a, ref))


class Isolation(unittest.TestCase):
    def test_synthetic_and_module_assertions_not_in_m3_knowledge(self):
        ont, _ = kbs()
        s, _ = X.full_store()
        ids = {r.id for r in ont.relations} | set(ont.context) | set(ont.forbidden) | set(ont.trace_only)
        self.assertFalse({a.relation_id for a in s.assertions.values() if a.leg("order") is None} & ids)

    def test_prohibited_assertion_cannot_reach_m3(self):
        """금지 관계를 ACTIVE 로 잘못 바꾼 저장소 → 어댑터 출력 검증(D)이 잡는다."""
        from ontology import validators as V
        s = X.fresh_full_store()
        a = s.assertions["MIG-R035"]
        s.remove_assertion(a.assertion_id)
        s.add_assertion(replace(a, permitted_use="PROHIBITED_FOR_REASONING"))
        kb = AD.ontology_to_kb(s)
        self.assertNotIn("R035", {r.id for r in kb.relations})
        bad = replace(kb, relations=kb.relations + [KL.Relation("R035", "USE", "CC_HEMOPTYSIS", "DISCRIMINATES_FOR", "PE", "x")])
        self.assertTrue([f for f in V.validate_provenance(s, bad) if f.code == "NON_ACTIVE_RELATION_USED_FOR_REASONING"])


if __name__ == "__main__":
    unittest.main()

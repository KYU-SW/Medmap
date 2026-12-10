"""EXP-DO-04A-FIX + 04B 테스트(합성). 실행: cd exp_do04b_optimization && ~/ai_env/bin/python -I -m unittest discover -s tests -v"""
import os
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D04A = ROOT.parent / "exp_do04a_knowledge_extension"
for p in (str(ROOT), str(D04A), str(ROOT / "phase_a")):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
from md04a import loader as LD  # noqa: E402
import _common as C  # noqa: E402  (실데이터 차단 가드)
from phase_a import labs_v2 as L2  # noqa: E402
from phase_a import fix_eval as FX  # noqa: E402
import run_phase_a as PA  # noqa: E402
import cases_04a as CA  # noqa: E402
import cases_04b as CB  # noqa: E402
from md04b import engine as EN, compare as CP, incremental as INC  # noqa: E402
from md04.pipeline import run_method  # noqa: E402


class TestPhaseALabs(unittest.TestCase):
    def test_lab_expectations(self):
        for cid, desc, evs, lit, exp in PA.EXPECT_LAB:
            r2 = L2.interpret(CA.R([CA.COPD()] + evs))[0]
            with self.subTest(case=cid, desc=desc):
                self.assertEqual(r2.fact(lit).value, exp)

    def test_r050_connected_only_with_complete_reference_and_pretest(self):
        K = LD.k0_k1(list(C.core_modules()))["K1"]
        ok = PA.DD("dd", 300, "ng/mL")
        rec = CA.R([CA.COPD(), CA.E("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED"), ok])
        self.assertEqual(run_method("B6", K, L2.interpret(rec)[0]).decisions["pe"].status, "WEAKENED")
        rec2 = CA.R([CA.COPD(), ok])                                   # 사전확률 미확인 → R050 PENDING
        self.assertNotEqual(run_method("B6", K, L2.interpret(rec2)[0]).decisions["pe"].status, "WEAKENED")
        rec3 = CA.R([CA.COPD(), CA.E("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED"), PA.DD("dd", 1.0, "mg/L")])   # 1000 ng/mL — 음성 아님
        self.assertNotEqual(run_method("B6", K, L2.interpret(rec3)[0]).decisions["pe"].status, "WEAKENED")

    def test_old_04a_propagates_unit_error_new_does_not(self):
        """§24-28: 검사 해석 오류가 추론으로 전파 — 04A 해석은 1.0 mg/L 를 음성으로 읽어 PE 약화, v2 는 안 함."""
        from md04a import labs as L1
        K = LD.k0_k1(list(C.core_modules()))["K1"]
        rec = CA.R([CA.COPD(), CA.E("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED"), PA.DD("dd", 1.0, "mg/L")])
        self.assertEqual(run_method("B6", K, L1.interpret(rec)[0]).decisions["pe"].status, "WEAKENED")
        self.assertNotEqual(run_method("B6", K, L2.interpret(rec)[0]).decisions["pe"].status, "WEAKENED")

    def test_derived_provenance_and_dependents(self):
        rec = CA.R([CA.LAB("g0", "EGFR", 50, CA.EG, days=-120), CA.LAB("g1", "EGFR", 50, CA.EG)])
        _r, _a, reg, _x = L2.interpret(rec)
        d = [x for x in reg.values() if x.literal == "egfr_persistent_lt_60_ge_3mo"][0]
        self.assertEqual(d.source_event_ids, ("g0", "g1"))
        self.assertEqual(d.available_at, max(e.available_at for e in rec.events))
        self.assertIn(d.derived_evidence_id, L2.dependents(reg, "g0"))
        rec2 = CA.R([CA.H1(), CA.LAB("rr", "RR", 26, "/min"), CA.LAB("hr", "HR", 100, "/min"), CA.LAB("sa", "SAO2", 90, "%")])
        _r, _a, reg2, _x = L2.interpret(rec2)
        comp = [x for x in reg2.values() if x.literal == "rome_moderate_criteria_met"][0]
        self.assertEqual(set(comp.source_event_ids), {"rr", "hr", "sa"})
        self.assertLess(comp.available_at, CA.T0)


class TestPhaseAEval(unittest.TestCase):
    def test_c17_combination_fixed(self):
        sys.path.insert(0, str(LD.D04))
        from cases.abstract_cases import cases
        c17 = {c.cid: c for c in cases()}["C17"]
        r = run_method("B4", c17.modules, c17.record)
        self.assertEqual(FX.fixed_action_categories(r), {"do:a": "REVIEW", "do:b": "REVIEW"})

    def test_c23_three_level_and_sham(self):
        rows = {r["policy"]: r for r in PA.c23_rows()}
        for p in ("B1", "B3", "B5", "B6"):
            self.assertTrue(rows[p]["A_ok"] and rows[p]["B_ok"] and rows[p]["C_ok"], p)
        self.assertFalse(rows["SHAM_ALL_HOLD"]["C_ok"])


class TestOptimizer(unittest.TestCase):
    def test_new_cases_equal_and_extra(self):
        for cid, mods, rec, _n in CB.cases():
            kb = EN.build_kb(mods)
            b0 = EN.evaluate(kb, rec, "04B-B0")
            for m in ("04B-B3", "04B-B6s"):
                x, _ = EN.evaluate_safe(kb, rec, m, cache={})
                with self.subTest(case=cid, method=m):
                    self.assertEqual(CP.compare(b0, x), {})
                    if cid in CB.EXTRA:
                        self.assertTrue(CB.EXTRA[cid](x))

    def test_selection_before_evaluation(self):
        """선택은 사실 조회 없이 인덱스·기록 개념만 본다(평가 전 선택): select_closure 동안 fact 호출 0."""
        mods, rec = CB.random_graph(3, n_mod=6, rules_per=12)
        kb = EN.build_kb(mods)
        cr = EN.CountingRecord(rec)
        EN.select_closure(kb, cr)
        self.assertEqual(cr.calls, 0)

    def test_stale_index_rebuilt(self):
        from cases.abstract_cases import E, M, R, REC
        mx = M("X", "X", [R("x1", ("s",), "cue:X")])
        kb = EN.build_kb([mx])
        mx2 = replace(mx, version="2", rules=[replace(mx.rules[0], status="DEPRECATED")])
        r, kb2 = EN.evaluate_safe(kb, REC([E("a", "s")]), "04B-B6s", modules=[mx2])
        self.assertEqual(r.fallback, "INDEX_REBUILT_STALE_VERSION")
        self.assertNotEqual(r.decisions["X"].status, "SUPPORTED")
        self.assertIsNot(kb2, kb)

    def test_cache_not_shared_across_patients(self):
        from cases.abstract_cases import E, M, R, REC
        kb = EN.build_kb([M("X", "X", [R("x1", ("s",), "cue:X")])])
        cache = {}
        EN.evaluate_safe(kb, REC([E("a", "s")], pid="P1"), "04B-B5", cache=cache)
        r2, _ = EN.evaluate_safe(kb, REC([E("b", "s", "ABSENT", pid="P2")], pid="P2"), "04B-B5", cache=cache)
        self.assertNotEqual(r2.decisions["X"].status, "SUPPORTED")

    def test_unsupported_format_falls_back(self):
        from cases.abstract_cases import E, M, R, REC
        mods = [M("X", "X", [R("x1", ("s",), "cue:X")])]
        old = EN.SUPPORTED_KINDS
        EN.SUPPORTED_KINDS = ("STRICT",)
        try:
            kb_dummy = EN.KB([], [], [], ())
            r, _ = EN.evaluate_safe(kb_dummy, REC([E("a", "s")]), "04B-B6s", modules=mods)
        finally:
            EN.SUPPORTED_KINDS = old
        self.assertTrue(r.fallback.startswith("MD04_FULL_PATH"))
        self.assertEqual(r.decisions["X"].status, "SUPPORTED")

    def test_incremental_equals_full_on_updates(self):
        from cases.abstract_cases import E, t
        import random
        for seed in range(15):
            mods, rec = CB.random_graph(seed, n_mod=4, rules_per=10)
            kb = EN.build_kb(mods)
            st = INC.IncState()
            INC.evaluate_inc_safe(kb, rec, st)
            atoms = sorted({x.lstrip("-") for m in mods for r in m.rules for x in r.premises})
            rnd = random.Random(seed)
            cur = rec
            for k in range(3):
                cur = cur.with_events([E(f"u{k}", rnd.choice(atoms), rnd.choice(["PRESENT", "ABSENT"]), available_at=t(-1))])
                with self.subTest(seed=seed, step=k):
                    self.assertEqual(CP.compare(EN.evaluate(kb, cur, "04B-B0"), INC.evaluate_inc_safe(kb, cur, st)), {})


if __name__ == "__main__":
    unittest.main()

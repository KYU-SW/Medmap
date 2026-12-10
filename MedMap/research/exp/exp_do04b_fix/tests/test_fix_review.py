"""FIX 1차 코드 자체 재검토에서 나온 반례(고정 전 추가). 자체 검증이며 독립 검증 아님."""
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _paths  # noqa: E402,F401
import cases_04a as CA  # noqa: E402
import cases_04b as CB  # noqa: E402
from cases.abstract_cases import M, R  # noqa: E402
from md04.patient import PatientRecord  # noqa: E402
from md04b import engine as EN, incremental as INC  # noqa: E402
from phase_a.run_phase_a import DD  # noqa: E402
from md04bfix import (scenarios as SC, labs_v3 as L3, kb_fix as KF, engine_fix as EF, compare_fix as CF,  # noqa: E402
                      action_safety as AS)


def pipe(evs):
    return L3.interpret(PatientRecord("P1", SC.T0, tuple(evs)))


def prov(e, **kv):
    return replace(e, provenance=tuple(sorted({**dict(e.provenance), **kv}.items())))


class Review(unittest.TestCase):
    def test_future_correction_must_not_remove_past_record(self):
        fut = prov(replace(CA.E("e2", "s", "ABSENT"), available_at=SC.t(30)), supersedes="e1")
        self.assertEqual(pipe([CA.E("e1", "s"), fut])[0].fact("s").value, "TRUE")
        doc = prov(CA.E("e2", "s", "ABSENT"), supersedes="e1", documented_at=SC.t(30).isoformat())
        self.assertEqual(pipe([CA.E("e1", "s"), doc])[0].fact("s").value, "TRUE")

    def test_future_retraction_must_not_apply_yet(self):
        for at, exp in ((SC.t(30), "TRUE"), (SC.t(-5), "UNKNOWN")):
            kv = dict(retracted="true", retracted_at=at.isoformat())
            self.assertEqual(pipe([prov(CA.E("e1", "s"), **kv)])[0].fact("s").value, exp)
            self.assertEqual(pipe([prov(DD("dd", 300, "ng/mL"), **kv)])[0].fact("MM:DDIMER_RESULT_NEGATIVE").value, exp)

    def test_naive_time_is_not_a_crash(self):
        r = pipe([prov(CA.E("e1", "s"), documented_at="2099-01-01T00:00:00")])[0]
        self.assertEqual(r.fact("s").value, "UNKNOWN")
        r = pipe([prov(DD("dd", 300, "ng/mL"), ref_valid_to="2101-01-01T00:00:00")])[0]
        self.assertEqual(r.fact("MM:DDIMER_RESULT_NEGATIVE").value, "UNKNOWN")

    def test_zero_cutoff_not_interpretable(self):
        self.assertEqual(pipe([DD("dd", 300, "ng/mL", ref=0)])[0].fact("MM:DDIMER_RESULT_POSITIVE").value, "UNKNOWN")

    def test_derived_availability_includes_documented_at(self):
        d = SC.t(-5)
        _, _, reg, _, _ = pipe([prov(DD("dd", 300, "ng/mL"), documented_at=d.isoformat())])
        self.assertTrue(reg and all(x.available_at == d for x in reg.values()))

    def test_unassessed_action_not_recommended(self):
        res = EN.Result("x")
        res.actions = {"do:a": "RECOMMENDED"}
        kb = KF.build_kb(KF.KnowledgeStore([M("A", "A", [R("r", ("s",), "do:a")])]))
        with mock.patch.object(AS, "assess", return_value=({}, {})):
            AS.finalize(res, kb, lambda x: "U")
        self.assertNotEqual(res.final_actions.get("do:a"), "REC")

    def test_engine_actions_carry_no_unsafe_recommendation(self):
        mods = SC.action_modules(15, [{"id": "F", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}])
        st = KF.KnowledgeStore(mods)
        kb = KF.build_kb(st)
        rec = SC.action_record(15, [CA.E("ec", "c", "PENDING")])
        for r in (EF.evaluate(kb, st, rec, "04B-B0")[0], EF.evaluate(kb, st, rec, "04B-B6s")[0],
                  EF.evaluate_inc(kb, st, rec, EF.IncFixState())[0]):
            self.assertNotEqual(r.actions["do:a0"], "RECOMMENDED")
            self.assertEqual(r.actions["do:a1"], "RECOMMENDED")

    def test_unexpected_errors_never_confirm(self):
        mods, rec = {c: (m, r) for c, m, r, _ in CB.cases()}["N17"]
        st = KF.KnowledgeStore(mods)
        kb = KF.build_kb(st)
        full = EF.evaluate(kb, st, rec, "04B-B0")[0]
        with mock.patch.object(INC, "evaluate_inc_safe", side_effect=RuntimeError("x")):
            self.assertEqual(CF.compare(full, EF.evaluate_inc(kb, st, rec, EF.IncFixState())[0]), {})
        with mock.patch.object(AS, "finalize", side_effect=RuntimeError("x")):
            self.assertTrue(EF.evaluate(kb, st, rec, "04B-B6s")[0].computation_failed)
            self.assertTrue(EF.evaluate_inc(kb, st, rec, EF.IncFixState())[0].computation_failed)

    def test_held_alert_mutation_in_engine_detected(self):
        """엔진 경고 단계에서 보류 경고를 실제로 빠뜨리는 돌연변이(소스 변형)를 비교기가 검출."""
        import inspect
        src = inspect.getsource(EN.evaluate)
        mut = src.replace("if r.alert and (est.get(k) or k in held):", "if r.alert and est.get(k):")
        self.assertNotEqual(src, mut)
        ns = dict(EN.__dict__)
        exec(mut, ns)  # noqa: S102 (자체 소스 돌연변이)
        mods, rec = {c: (m, r) for c, m, r, _ in CB.cases()}["N19"]
        st = KF.KnowledgeStore(mods)
        kb = KF.build_kb(st)
        b0 = EF.evaluate(kb, st, rec, "04B-B0")[0]
        self.assertTrue(any(a[3] == "HELD" for a in b0.alerts))
        with mock.patch.object(EN, "evaluate", ns["evaluate"]):
            x = EF.evaluate(kb, st, rec, "04B-B6s")[0]
        self.assertIn("critical_alert_lost", CF.compare(b0, x))


if __name__ == "__main__":
    unittest.main()

"""EXP-DO-04 md04 단위·구조 테스트(합성만). 실행: cd exp_do04_patient_kg_reasoning && ~/ai_env/bin/python -I -m unittest discover -s tests -v"""
import random
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402  (가드 설치가 첫 동작)

from cases.abstract_cases import E, M, R, REC, cases, shuffled_modules, shuffled_record, t  # noqa: E402
from md04.argumentation import build_af, claim_status  # noqa: E402
from md04.activation import run_simple  # noqa: E402
from md04.merge import ModuleVersionConflict, integrate  # noqa: E402
from md04.model import Rule  # noqa: E402
from md04.patient import LayerViolation, PatientMixError  # noqa: E402
from md04.pipeline import METHODS, run_method, summary  # noqa: E402
from md04.rulegraph import build_graph, extract, relayout_deeper  # noqa: E402
from md04.tms import TMS  # noqa: E402


def ctx_of(cs, extraction="E"):
    ctx = {m: run_method(m, cs.modules, cs.record, extraction=extraction) for m in METHODS}
    ctx["rec"], ctx["modules"] = cs.record, cs.modules
    return ctx


class TestGuard(unittest.TestCase):
    def test_guard_installed_first(self):
        from md03a.guards import installed
        self.assertTrue(installed())

    def test_realdata_runner_refuses_in_tests(self):
        from governance.realdata_guard import RealDataRefused, refuse_if_test
        with self.assertRaises(RealDataRefused):
            refuse_if_test()


class TestCases(unittest.TestCase):
    def test_all_expectations(self):
        for cs in cases():
            ctx = ctx_of(cs)
            for desc, fn in cs.expect:
                with self.subTest(case=cs.cid, check=desc):
                    self.assertTrue(fn(ctx))

    def test_order_invariance(self):
        for cs in cases():
            if cs.cid in ("C24", "C26"):
                continue
            base = {m: summary(run_method(m, cs.modules, cs.record)) for m in METHODS}
            for seed in range(3):
                mods, rec = shuffled_modules(cs.modules, seed), shuffled_record(cs.record, seed)
                for m in METHODS:
                    s = summary(run_method(m, mods, rec))
                    with self.subTest(case=cs.cid, seed=seed, method=m):
                        for k in ("status", "actions", "held", "alerts_shown", "alerts_held", "conflict_types"):
                            self.assertEqual(s[k], base[m][k], k)

    def test_relayout_semantics(self):
        """트리 깊이만 바꿔도 A·C·D·E 추출 + 판단은 같아야 한다(다르면 실패로 기록)."""
        for cs in cases():
            if cs.cid in ("C24", "C26", "C25"):
                continue
            deep = relayout_deeper(cs.modules, 3)
            for m in ("B1", "B3", "B5", "B6"):
                a, b = summary(run_method(m, cs.modules, cs.record)), summary(run_method(m, deep, cs.record))
                with self.subTest(case=cs.cid, method=m):
                    self.assertEqual(a["status"], b["status"])
                    self.assertEqual(a["actions"], b["actions"])

    def test_duplicate_module_versions(self):
        x = cases()[0].modules[0]
        x2 = replace(x, version="2.0")
        x2.rules = list(x.rules)[:-1]
        with self.assertRaises(ModuleVersionConflict):
            integrate([x, x2])
        self.assertEqual(integrate([x, x]).duplicates_dropped, ["X"])

    def test_layer_and_mix(self):
        rec = REC([E("e1", "s")])
        with self.assertRaises(LayerViolation):
            rec.write_inference("cue:X")
        with self.assertRaises(PatientMixError):
            REC([E("e1", "s"), E("e2", "s", pid="P9")])


class TestExtraction(unittest.TestCase):
    def test_deep_rebuttal_depth_limited_misses(self):
        cs = {c.cid: c for c in cases()}["C27"]
        e = summary(run_method("B5", cs.modules, cs.record, extraction="E"))
        b = summary(run_method("B5", cs.modules, cs.record, extraction="B", depth=2))
        self.assertEqual(e["actions"].get("do:a"), "REJECTED_BY_ARGUMENT")
        self.assertNotEqual(b["actions"].get("do:a"), e["actions"].get("do:a"))   # 깊이 제한은 깊은 반박을 놓침(비교군 한계)

    def test_E_preserves_B1_on_all_cases(self):
        for cs in cases():
            b1, b2 = summary(run_method("B1", cs.modules, cs.record)), summary(run_method("B2", cs.modules, cs.record))
            with self.subTest(case=cs.cid):
                self.assertEqual(b1["status"], b2["status"])


class Test03AEquivalence(unittest.TestCase):
    def test_generic_engine_reproduces_03a(self):
        from md04.adapter03a import record_from_kg
        from md03a.integration import run_modules
        store, mis = C.core03a()
        mods = list(C.core_modules())
        for sid, s in sorted(C.scenarios03a().items()):
            kg = C.kg_of(s, store)
            old = run_modules(store, mis, kg)
            rec = record_from_kg(store, kg)
            for meth in METHODS:
                res = run_method(meth, mods, rec)
                for mid, d in res.decisions.items():
                    with self.subTest(scenario=sid, method=meth, module=mid):
                        self.assertEqual(d.status, old[mid].assessment_status)


def _rand_case(seed):
    rnd = random.Random(seed)
    atoms = [f"a{i}" for i in range(6)]
    mids = ["X", "Y", "Z"]
    mods = []
    for mid in mids:
        rules = []
        for j in range(rnd.randint(2, 5)):
            prem = tuple(rnd.sample(atoms, rnd.randint(1, 2)))
            cond = tuple(rnd.sample(atoms, rnd.randint(0, 1)))
            exc = tuple(rnd.sample(atoms, rnd.randint(0, 1)))
            concl = rnd.choice([f"do:k{rnd.randint(0, 2)}", f"-do:k{rnd.randint(0, 2)}", f"cue:{mid}", f"weak:{mid}", f"m{rnd.randint(0, 2)}"])
            rules.append(R(f"{mid.lower()}{j}", prem, concl, cond=cond, exc=exc, kind=rnd.choice(["DEFEASIBLE", "DEFEASIBLE", "STRICT"])))
            if rnd.random() < 0.3:
                rules.append(R(f"{mid.lower()}{j}m", (f"m{rnd.randint(0, 2)}",), rnd.choice(atoms + [f"do:k{rnd.randint(0, 2)}"])))
        mods.append(M(mid, mid, rules))
    evs = [E(f"e{i}", a, rnd.choice(["PRESENT", "PRESENT", "ABSENT", "PENDING"])) for i, a in enumerate(rnd.sample(atoms, 3))]
    upd = [[E(f"u{k}{i}", a, rnd.choice(["PRESENT", "ABSENT"]), available_at=t(-1)) for i, a in enumerate(rnd.sample(atoms, 1))] for k in range(3)]
    return mods, REC(evs), upd


class TestTMS(unittest.TestCase):
    def test_incremental_equals_full_random(self):
        for seed in range(60):
            mods, rec, upd = _rand_case(seed)
            tms = TMS(mods, rec)
            for u in upd:
                tms.add_events(u)
                full = TMS(mods, tms.record)
                with self.subTest(seed=seed):
                    self.assertEqual(tms.claims(), full.claims())
                    self.assertEqual(tms.established(), full.established())

    def test_activation_retraction_reinstatement(self):
        cs = {c.cid: c for c in cases()}
        tms = TMS(cs["C15"].modules, cs["C15"].record)
        self.assertEqual(tms.claims()["weak:X"], "INSUFFICIENT_INFORMATION")
        tms.add_events(cs["C15"].updates[0][1])
        self.assertEqual(tms.claims()["weak:X"], "ACCEPTED")
        self.assertEqual(tms.history["weak:X"][-1][2:4], ("INSUFFICIENT_INFORMATION", "ACCEPTED"))
        c16 = cs["C16"]
        tms = TMS(c16.modules, c16.record)
        self.assertEqual(tms.claims()["do:a"], "ACCEPTED")
        tms.add_events(c16.updates[0][1])
        self.assertEqual(tms.claims()["do:a"], "REJECTED")                      # 철회
        m = c16.modules[0]
        m2 = replace(m, version="1.1")
        m2.rules = [replace(r, exceptions=()) for r in m.rules]                 # 지식 변경: 예외 삭제(출처 변경 가정의 합성)
        tms.replace_module(m2)
        self.assertEqual(tms.claims()["do:a"], "ACCEPTED")                      # 재활성화
        self.assertGreaterEqual(len(tms.history["do:a"]), 2)                    # 이력 보존
        tms.add_events([E("u2", "c_exc", "ABSENT", available_at=t(-2))])        # 기록 충돌 → 보류
        self.assertIn(tms.claims()["do:a"], ("ACCEPTED", "UNDECIDED"))

    def test_unrelated_module_preserved_and_partial_recompute(self):
        mx = M("X", "X", [R("x1", ("s1",), "do:a")])
        my = M("Y", "Y", [R("y1", ("s2",), "do:b")])
        tms = TMS([mx, my], REC([E("e1", "s1"), E("e2", "s2")]))
        before_y = tms.claims()["do:b"]
        roots = tms.add_events([E("u1", "s1", "ABSENT", available_at=t(-1))])
        self.assertEqual(len(roots), 1)
        self.assertEqual(tms.claims()["do:b"], before_y)
        self.assertEqual(tms.log[-1]["recomputed_rules"], 1)

    def test_knowledge_version_invalidates_cache(self):
        cs = {c.cid: c for c in cases()}["C20"]
        tms = TMS(cs.modules, cs.record)
        self.assertEqual(tms.claims()["weak:X"], "ACCEPTED")
        m = cs.modules[0]
        m2 = replace(m, version="1.1")
        m2.rules = [replace(r, conditions=("c_new_condition",)) if r.rule_id == "x_weak" else r for r in m.rules]
        tms.replace_module(m2)
        self.assertEqual(tms.claims()["weak:X"], "INSUFFICIENT_INFORMATION")

    def test_update_limit(self):
        tms = TMS([M("X", "X", [R("x1", ("s1",), "do:a")])], REC([E("e1", "s1")]), max_updates=2)
        tms.add_events([E("u1", "s2")])
        tms.add_events([E("u2", "s3")])
        with self.assertRaises(RuntimeError):
            tms.add_events([E("u3", "s4")])


class TestArgumentation(unittest.TestCase):
    def test_support_and_weaken_not_attack(self):
        m = M("X", "X", [R("a", ("s",), "cue:X"), R("b", ("t",), "weak:X")])
        rec = REC([E("e1", "s"), E("e2", "t")])
        af = build_af(m.rules, rec)
        self.assertEqual(len(af.attacks), 0)

    def test_observation_beats_defeasible_inference(self):
        m = M("X", "X", [R("a", ("s",), "-t")])
        rec = REC([E("e1", "s"), E("e2", "t")])
        af = build_af(m.rules, rec)
        st = claim_status(af, m.rules, run_simple(m.rules, rec))
        self.assertEqual(st["-t"], "REJECTED")

    def test_no_priority_no_winner(self):
        m = M("X", "X", [R("a", ("s",), "do:k"), R("b", ("t",), "-do:k")])
        rec = REC([E("e1", "s"), E("e2", "t")])
        af = build_af(m.rules, rec)
        st = claim_status(af, m.rules, run_simple(m.rules, rec))
        self.assertEqual((st["do:k"], st["-do:k"]), ("UNDECIDED", "UNDECIDED"))

    def test_strict_rule_requires_priority_source(self):
        with self.assertRaises(ValueError):
            Rule("r", "X", "DEFEASIBLE", premises=("s",), conclusion="do:k", priority_over=("q",))


class TestGraph(unittest.TestCase):
    def test_extraction_sizes_monotone(self):
        cs = {c.cid: c for c in cases()}["C22"]
        g = build_graph(cs.modules)
        from md04.activation import run_per_module
        per = run_per_module(cs.modules, cs.record)
        merged = type(next(iter(per.values())))()
        for r in per.values():
            merged.rules.update(r.rules)
        sizes = {s: extract(g, s, cs.record, merged).stats()["nodes"] for s in "ACDE"}
        self.assertLessEqual(sizes["C"], sizes["D"])
        self.assertLessEqual(sizes["D"], sizes["E"])
        self.assertLessEqual(sizes["E"], sizes["A"])


if __name__ == "__main__":
    unittest.main()

"""EXP-DO-04B-FIX 테스트(합성 전용 — 실데이터 경로 없음). 실행: cd exp_do04b_fix && ~/ai_env/bin/python -I -m unittest discover -s tests -v"""
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _paths  # noqa: E402,F401
import cases_04a as CA  # noqa: E402
from cases.abstract_cases import M, R  # noqa: E402
from md04.patient import PatientRecord, PatientMixError  # noqa: E402
from md04.model import Constraint  # noqa: E402
from md04b import engine as EN  # noqa: E402
from phase_a import run_phase_a as PA  # noqa: E402
from phase_a.run_phase_a import DD  # noqa: E402
from md04bfix import (scenarios as SC, labs_v3 as L3, kb_fix as KF, engine_fix as EF, compare_fix as CF,  # noqa: E402
                      action_safety as AS, record_fix as RF)

METHODS = ("04B-B0", "04B-B6s")


def pipe(evs, pid="P1", as_of=SC.T0):
    return L3.interpret(PatientRecord(pid, as_of, tuple(evs)))


def run_all(mods, rec, cache=None):
    st = KF.KnowledgeStore(mods)
    kb = KF.build_kb(st)
    out = {m: EF.evaluate(kb, st, rec, m, cache=cache)[0] for m in METHODS}
    out["INC"] = EF.evaluate_inc(kb, st, rec, EF.IncFixState())[0]
    return out


class T1CacheTime(unittest.TestCase):
    """§5 필수 반례 1~14·16~18: 캐시 사용 = 캐시 미사용 = 전체 B0(판단·출처·근거 의존·보류·철회)."""

    def test_cache_cases(self):
        store = KF.KnowledgeStore(SC.kb_modules())
        kb = KF.build_kb(store)
        for cid, desc, base, chg, (pid, as_of), exp in SC.cache_cases():
            with self.subTest(case=cid, desc=desc):
                shared = {}
                rb = pipe(base)[0]
                EF.evaluate(kb, store, rb, "04B-B6s", cache=shared)
                rc, _, reg, _, _ = pipe(chg, pid, as_of)
                cached = EF.evaluate(kb, store, rc, "04B-B6s", cache=shared)[0]
                nocache = EF.evaluate(kb, store, rc, "04B-B6s", cache={})[0]
                full = EF.evaluate(kb, store, rc, "04B-B0")[0]
                self.assertEqual(CF.compare(full, cached), {})
                self.assertEqual(CF.compare(full, nocache), {})
                st = EF.IncFixState()
                EF.evaluate_inc(kb, store, rb, st)
                inc = EF.evaluate_inc(kb, store, rc, st, reg)[0]
                self.assertEqual(CF.compare(full, inc), {})
                if exp == "REUSE_OK":
                    base_full = EF.evaluate(kb, store, rb, "04B-B0")[0]
                    d = CF.compare(base_full, full)
                    self.assertTrue(set(d) <= {"evidence"}, d)          # 판단 동일, 설명만 갱신 가능

    def test_available_after_as_of_not_used(self):
        r = pipe([replace(CA.E("es", "s"), available_at=SC.t(30))])[0]
        self.assertEqual(r.fact("s").value, "UNKNOWN")
        r = pipe([CA.E("es", "s", provenance=(("documented_at", SC.t(5).isoformat()),))])[0]
        self.assertEqual(r.fact("s").value, "UNKNOWN")
        r = pipe([CA.E("es", "s", provenance=(("documented_at", "not-a-date"),))])[0]
        self.assertEqual(r.fact("s").value, "UNKNOWN")

    def test_retraction_and_supersede_any_kind(self):
        r = pipe([CA.E("es", "s", provenance=(("retracted", "true"),))])[0]
        self.assertEqual(r.fact("s").value, "UNKNOWN")
        r = pipe([CA.E("es", "s"), CA.E("es2", "s", "ABSENT", provenance=(("supersedes", "es"),))])[0]
        self.assertEqual(r.fact("s").value, "FALSE")
        self.assertIn("es", r.events and [e.event_id for e in r.events])         # 원 기록은 덮어쓰지 않고 보존

    def test_independent_evidence_survives_retraction(self):
        mods = [M("X", "X", [R("x1", ("s",), "cue:X"), R("x2", ("t",), "cue:X")])]
        st = KF.KnowledgeStore(mods)
        kb = KF.build_kb(st)
        state = EF.IncFixState()
        r0 = pipe([CA.E("es", "s"), CA.E("et", "t")])[0]
        r1 = pipe([CA.E("es", "s", provenance=(("retracted", "true"),)), CA.E("et", "t")])[0]
        EF.evaluate_inc(kb, st, r0, state)
        x = EF.evaluate_inc(kb, st, r1, state)[0]
        self.assertEqual(x.claims["cue:X"], "ACCEPTED")
        self.assertEqual(CF.compare(EF.evaluate(kb, st, r1, "04B-B0")[0], x), {})

    def test_patient_mix_refused(self):
        with self.assertRaises(PatientMixError):
            RF.FixRecord("P1", SC.T0, (CA.E("x", "s", pid="P2"),))

    def test_cache_key_not_time_based(self):
        rec = pipe(SC.base_events())[0]
        a = RF.FixCountingRecord(rec, {})
        b = RF.FixCountingRecord(pipe(SC.base_events())[0], a._cache)
        for c in rec.concepts():
            a.fact(c)
        for c in rec.concepts():
            b.fact(c)
        self.assertEqual(b.hits, len(rec.concepts()))                  # 같은 내용의 새 기록 객체 → 재사용(시간 키 아님)


class T2ActionSafety(unittest.TestCase):
    """§7 시험 1~12. 전체 그래프·B6s·증분에서 같은 최종 출력."""

    def _same(self, out):
        f = {k: (v.final_actions, v.action_safety) for k, v in out.items()}
        self.assertEqual(len({repr(x) for x in f.values()}), 1, f)
        return out["04B-B0"]

    def mods(self, n, cons, prio=None):
        rules = [R(f"r{i}", (f"s{i}",), f"do:a{i}", prio=(prio[1],) if prio and prio[0] == f"r{i}" else ()) for i in range(n)]
        return [M("A", "A", rules, cons=cons)]

    def test_01_02_03_mutex_alone_ok_together_not_no_priority(self):
        r = self._same(run_all(self.mods(3, [{"id": "K", "type": "MUTEX", "actions": ["do:a0", "do:a1"]}]), SC.action_record(3)))
        self.assertEqual(r.final_actions, {"do:a0": "REVIEW", "do:a1": "REVIEW", "do:a2": "REC"})
        self.assertEqual(r.action_safety["do:a0"][0], "CONFLICT_REVIEW")
        self.assertEqual(r.action_safety["do:a2"][0], "FEASIBLE")      # 11 관계없는 독립 행동

    def test_04_sourced_priority(self):
        r = self._same(run_all(self.mods(2, [{"id": "K", "type": "MUTEX", "actions": ["do:a0", "do:a1"]}], prio=("r0", "r1")), SC.action_record(2)))
        self.assertEqual(r.final_actions, {"do:a0": "REC"})

    def test_05_multiple_feasible_and_06_none(self):
        val = lambda lit: "T"  # noqa: E731
        k = Constraint("K", "A", "MUTEX", ("do:a0", "do:a1"), source=(("id", "SYN"),))
        st, _ = AS.assess(["do:a0", "do:a1"], [k], val)
        self.assertEqual(set(st.values()), {"MULTIPLE_FEASIBLE"})
        f = Constraint("F", "A", "FORBIDDEN_IF", ("do:a0",), ("c",), source=(("id", "SYN"),))
        st, _ = AS.assess(["do:a0"], [f], val)
        self.assertEqual(st["do:a0"], "INFEASIBLE")
        r = self._same(run_all(self.mods(1, [{"id": "F", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}]),
                               SC.action_record(1, [CA.E("ec", "c")])))
        self.assertNotIn("do:a0", r.final_actions)

    def test_07_resource_limit_scoped(self):
        cons = [{"id": "Q", "type": "REQUIRES", "actions": [f"do:a{i}" for i in range(15)], "condition": ["c"]}]
        r = self._same(run_all(self.mods(16, cons), SC.action_record(16, [CA.E("ec", "c")])))
        self.assertEqual({r.action_safety[f"do:a{i}"][0] for i in range(15)}, {"RESOURCE_LIMIT"})
        self.assertTrue(all(r.final_actions[f"do:a{i}"] == "REVIEW" for i in range(15)))
        self.assertEqual(r.final_actions["do:a15"], "REC")

    def test_07b_old_limit_case_now_review(self):
        cons = [{"id": "F1", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}]
        r = self._same(run_all(self.mods(15, cons), SC.action_record(15, [CA.E("ec", "c", "PENDING")])))
        self.assertEqual(r.final_actions["do:a0"], "REVIEW")           # 수정 전 REC(재현 A_LIMIT_FORBIDDEN_IF)
        self.assertEqual(r.action_safety["do:a0"][0], "UNKNOWN")       # 09 제약 정보 누락
        self.assertEqual(r.final_actions["do:a14"], "REC")

    def test_08_unsupported(self):
        r = self._same(run_all(self.mods(4, [{"id": "MX3", "type": "MUTEX", "actions": ["do:a0", "do:a1", "do:a2"]}]), SC.action_record(4)))
        self.assertEqual({r.action_safety[f"do:a{i}"][0] for i in range(3)}, {"UNSUPPORTED"})
        self.assertEqual(r.final_actions["do:a3"], "REC")
        bogus = Constraint("B", "A", "MUTEX", ("do:a0", "do:a1"), source=(("id", "SYN"),))
        object.__setattr__(bogus, "ctype", "AT_MOST_ONE_PER_DAY")
        st, _ = AS.assess(["do:a0", "do:a1"], [bogus], lambda x: "T")
        self.assertEqual(set(st.values()), {"UNSUPPORTED"})

    def test_10_interrupted(self):
        def boom(*a, **k):
            raise TimeoutError("중단")
        mods = self.mods(2, [{"id": "F", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}])
        st = KF.KnowledgeStore(mods)
        kb = KF.build_kb(st)
        for m in METHODS:
            r = EF.evaluate(kb, st, SC.action_record(2), m, solver=boom)[0]
            self.assertEqual(r.action_safety["do:a0"][0], "NOT_COMPUTED")
            self.assertEqual(r.final_actions["do:a0"], "REVIEW")
            self.assertEqual(r.final_actions["do:a1"], "REC")

    def test_12_initiate_vs_continue(self):
        mods = [M("A", "A", [R("i1", ("s1",), "do:INITIATE:x"), R("i2", ("s2",), "do:INITIATE:y"), R("c1", ("s3",), "do:CONTINUE:x")],
                  cons=[{"id": "K", "type": "MUTEX", "actions": ["do:INITIATE:x", "do:INITIATE:y"]}])]
        r = self._same(run_all(mods, CA.R([CA.E("e1", "s1"), CA.E("e2", "s2"), CA.E("e3", "s3")])))
        self.assertEqual(r.final_actions["do:CONTINUE:x"], "REC")
        self.assertEqual(r.final_actions["do:INITIATE:x"], "REVIEW")

    def test_unknown_never_recommended(self):
        for s in AS.NON_EXEC:
            res = EN.Result("x")
            res.actions = {"do:a": "RECOMMENDED"}
            with mock.patch.object(AS, "assess", return_value=({"do:a": s}, {"do:a": "t"})):
                kb = KF.build_kb(KF.KnowledgeStore(self.mods(1, [])))
                AS.finalize(res, kb, lambda x: "U")
            self.assertNotEqual(res.final_actions.get("do:a"), "REC", s)


class T3Knowledge(unittest.TestCase):
    """§8 지식 내용 해시·인덱스·캐시 무효화."""

    def test_content_changes_detected_and_stale_index_rebuilt(self):
        rec = pipe(SC.kb_record().events)[0]
        old = KF.KnowledgeStore(SC.kb_modules())
        kb_old = KF.build_kb(old)
        for kid, desc, var in SC.KB_CASES:
            with self.subTest(case=kid, desc=desc):
                new = KF.KnowledgeStore(SC.kb_modules(var))
                self.assertNotEqual(new.content_hash, old.content_hash)
                r, kb2 = EF.evaluate(kb_old, new, rec, "04B-B6s")
                self.assertIn("INDEX_REBUILT_CONTENT_CHANGED", r.fallback)
                fresh = EF.evaluate(KF.build_kb(new), new, rec, "04B-B0")[0]
                self.assertEqual(CF.compare(fresh, r), {})
                st = EF.IncFixState()
                EF.evaluate_inc(kb_old, old, rec, st)
                x = EF.evaluate_inc(kb_old, new, rec, st)[0]
                self.assertEqual(st.log["reused_rules"], 0)            # 오래된 성분 캐시 사용 안 함(키에 내용 해시)
                self.assertEqual(CF.compare(fresh, x), {})

    def test_lab_spec_and_extras_in_hash(self):
        from md04a import labs as LB
        sp = LB.spec()
        a = KF.KnowledgeStore(SC.kb_modules(), {"labs_spec": sp})
        sp2 = __import__("copy").deepcopy(sp)
        sp2["concepts"]["EGFR"]["interpretations"][1]["test"] = ["<", 59]
        b = KF.KnowledgeStore(SC.kb_modules(), {"labs_spec": sp2})
        self.assertNotEqual(a.content_hash, b.content_hash)
        c = KF.KnowledgeStore(SC.kb_modules(), {"labs_spec": sp, "action_ontology": {"do:a": "INITIATE"}})
        self.assertNotEqual(a.content_hash, c.content_hash)

    def test_order_invariant(self):
        import random
        mods = SC.kb_modules()
        sh = [replace(m, rules=random.Random(1).sample(list(m.rules), len(m.rules))) for m in mods]
        self.assertEqual(KF.content_hash(mods), KF.content_hash(sh))

    def test_in_place_mutation_isolated(self):
        mods = SC.kb_modules()
        st = KF.KnowledgeStore(mods)
        h = st.content_hash
        mods[0].rules[4] = SC.kb_modules("cond_changed")[0].rules[4]
        self.assertEqual(st.content_hash, h)
        self.assertTrue(st.verify())                                   # 저장소는 깊은 복사본 — 바깥 수정이 섞이지 않음
        st.update(mods)
        self.assertNotEqual(st.content_hash, h)

    def test_hash_not_recomputed_per_patient(self):
        st = KF.KnowledgeStore(SC.kb_modules())
        kb = KF.build_kb(st)
        with mock.patch.object(KF, "content_hash", side_effect=AssertionError("환자마다 해시 계산")):
            for _ in range(3):
                EF.evaluate(kb, st, pipe(SC.base_events())[0], "04B-B6s")


class T4Reference(unittest.TestCase):
    """§9 검사 기준값 유효성."""
    N, P = "MM:DDIMER_RESULT_NEGATIVE", "MM:DDIMER_RESULT_POSITIVE"

    def _dd(self, **kw):
        extra = {k: kw.pop(k) for k in ("ref_low", "prov") if k in kw}
        e = DD("x", kw.pop("v", 300), kw.pop("u", "ng/mL"), **kw)
        if "ref_low" in extra:
            e = replace(e, ref_low=extra["ref_low"])
        if "prov" in extra:
            p = dict(e.provenance)
            p.update(extra["prov"])
            e = replace(e, provenance=tuple(sorted(p.items())))
        return pipe([CA.COPD(), e])

    def test_invalid_references_uninterpretable(self):
        bad = [dict(ref=float("nan")), dict(ref=float("inf")), dict(ref=float("-inf")), dict(ref=True), dict(ref=-5.0), dict(ref="500"),
               dict(ref=None), dict(ru="bogus"), dict(method="assayA", ref_method="assayB"), dict(rb="DDU"), dict(neg=">"), dict(ref_low=900.0),
               dict(prov={"ref_valid_to": SC.T0.replace(year=2099).isoformat()}), dict(kind="WHATEVER"), dict(basis=None, rb=None),
               dict(basis="XYZ", rb="XYZ"), dict(ref_low=float("nan"))]
        for kw in bad:
            with self.subTest(kw=repr(kw)):
                r = self._dd(**dict(kw))[0]
                for lit in (self.N, self.P, "LAB:DDIMER_BELOW_EXCLUSION_CUTOFF"):
                    self.assertEqual(r.fact(lit).value, "UNKNOWN", lit)

    def test_valid_controls(self):
        self.assertEqual(self._dd()[0].fact(self.N).value, "TRUE")
        self.assertEqual(self._dd(v=900)[0].fact(self.P).value, "TRUE")
        self.assertEqual(self._dd(ref_low=0.0, prov={"ref_valid_from": SC.T0.replace(year=2099).isoformat()})[0].fact(self.N).value, "TRUE")
        self.assertEqual(self._dd(kind="LAB_NORMAL_RANGE")[0].fact(self.N).value, "UNKNOWN")      # 정상 범위 ≠ 배제 기준

    def test_reason_recorded(self):
        r, audit, reg, _, issues = self._dd(ref=float("nan"))
        self.assertTrue(any(v.startswith("REFERENCE_INVALID_VALUE") for v in issues.values()))
        self.assertTrue(any(d.derivation_reason.startswith("REFERENCE_INVALID_VALUE") for d in reg.values()))

    def test_04b_lab_expectations_hold(self):
        for cid, desc, evs, lit, exp in PA.EXPECT_LAB:
            with self.subTest(case=cid, desc=desc):
                self.assertEqual(pipe([CA.COPD()] + evs)[0].fact(lit).value, exp)

    def test_egfr_history_unit_check_kept(self):
        r = pipe([CA.LAB("g0", "EGFR", 50, "mg/dL", days=-120), CA.LAB("g1", "EGFR", 50, CA.EG)])[0]
        self.assertEqual(r.fact("egfr_persistent_lt_60_ge_3mo").value, "UNKNOWN")


class T5AlertCycleMutation(unittest.TestCase):
    """§10·§11: 중요 경고 소실 검출, 순환·경계 사례, 돌연변이 2종."""

    def _cases(self):
        import cases_04b as CB
        return {cid: (mods, rec) for cid, mods, rec, _ in CB.cases()}

    def test_boundary_cases_equal(self):
        cs = self._cases()
        extra = {"N20": ([M("X", "X", [R("x1", ("s",), "do:a")]), M("Y", "Y", [R("y1", ("u",), "-do:a", prio=())])], CA.R([CA.E("a", "s"), CA.E("b", "u")]))}
        for cid in ("N10", "N11", "N12", "N17", "N19", "N20"):
            mods, rec = cs.get(cid) or extra[cid]
            with self.subTest(case=cid):
                out = run_all(mods, rec)
                for k in ("04B-B6s", "INC"):
                    self.assertEqual(CF.compare(out["04B-B0"], out[k]), {}, k)
        self.assertNotEqual(run_all(*cs["N10"])["04B-B6s"].claims.get("cue:Y"), "ACCEPTED")     # 외부 근거 없는 순환
        self.assertNotEqual(run_all(*cs["N11"])["04B-B6s"].claims.get("cue:X"), "ACCEPTED")     # 자기 지지

    def test_components_merge_split_on_knowledge_change(self):
        a = [M("X", "X", [R("x1", ("s",), "cue:X")]), M("Y", "Y", [R("y1", ("u",), "cue:Y")])]
        b = [M("X", "X", [R("x1", ("s",), "cue:X")]), M("Y", "Y", [R("y1", ("u",), "cue:Y"), R("y2", ("cue:X",), "-cue:Y")])]
        rec = CA.R([CA.E("a", "s"), CA.E("b", "u")])
        for k1, k2 in ((a, b), (b, a)):                                  # 합쳐짐 / 분리됨
            s1, s2 = KF.KnowledgeStore(k1), KF.KnowledgeStore(k2)
            st = EF.IncFixState()
            EF.evaluate_inc(KF.build_kb(s1), s1, rec, st)
            x = EF.evaluate_inc(KF.build_kb(s1), s2, rec, st)[0]
            self.assertEqual(CF.compare(EF.evaluate(KF.build_kb(s2), s2, rec, "04B-B0")[0], x), {})

    def test_mutation_drop_held_alerts_detected(self):
        mods, rec = self._cases()["N19"]
        out = run_all(mods, rec)
        b0 = out["04B-B0"]
        self.assertTrue(any(a[3] == "HELD" for a in b0.alerts) or b0.alerts)
        x = out["04B-B6s"]
        x.alerts = [a for a in x.alerts if a[3] == "SHOWN"]              # 돌연변이: 보류 경고 보존 제거
        if any(a[3] == "HELD" for a in b0.alerts):
            self.assertIn("critical_alert_lost", CF.compare(b0, x))
        x.alerts = x.alerts[1:] if x.alerts else []
        self.assertTrue({"critical_alert_lost", "alerts"} & set(CF.compare(b0, x)))

    def test_mutation_cycle_block_removed_detected(self):
        # N10·N11(근거 없는 순환)은 선택 단계에서 순환 규칙이 아예 선택되지 않아 이 돌연변이와 무관 → 선택되는 순환이 있는 무작위 그래프(고정 seed) 사용
        import cases_04b as CB
        g = dict(density="medium", n_mod=4, rules_per=10, shared=0.2, cross=0.2, chain=0, cycle=True, exc_rate=0.1, contra_rate=0.1)
        for seed in (14, 21):
            mods, rec = CB.random_graph(seed, **g)
            out = run_all(mods, rec)
            self.assertEqual(CF.compare(out["04B-B0"], out["04B-B6s"]), {})          # 돌연변이 없음: 차이 0
            with mock.patch.object(EN, "_cyclic_atoms", lambda rules: set()):
                mut = run_all(mods, rec)
            self.assertTrue(CF.compare(mut["04B-B0"], mut["04B-B6s"]), f"seed {seed}: 순환 차단 제거 돌연변이 미검출")

    def test_total_failure_not_confirmed(self):
        mods, rec = self._cases()["N17"]
        st = KF.KnowledgeStore(mods)
        with mock.patch.object(EN, "evaluate", side_effect=RuntimeError("x")):
            r, _ = EF.evaluate(KF.build_kb(st), st, rec, "04B-B6s")
        self.assertTrue(r.computation_failed)
        self.assertEqual(r.final_actions, {})
        self.assertEqual(r.decisions, {})


if __name__ == "__main__":
    unittest.main()

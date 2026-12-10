"""EXP-DO-04A 테스트(합성). 실행: cd exp_do04a_knowledge_extension && ~/ai_env/bin/python -I -m unittest discover -s tests -v
사례 기대값 자체는 evaluation/run_04a.py 가 expectations.csv 로 기록한다(실패도 보존). 여기서는 지식 관리·안전 장치·회귀를 검사한다."""
import os
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
from md04a import loader as LD  # noqa: E402
import _common as C  # noqa: E402  (실데이터 차단 가드)
from md04a import labs as LB  # noqa: E402
from md04.pipeline import run_method, action_categories  # noqa: E402
import cases_04a as CA  # noqa: E402


def K():
    return LD.k0_k1(list(C.core_modules()))


class TestKnowledgeManagement(unittest.TestCase):
    def test_sources_required_for_executable(self):
        src = LD.sources()
        with self.assertRaises(LD.KnowledgeError):
            LD._validate_rule({"id": "X", "review_status": "ACTIVE_RESEARCH", "source": {}}, "m", src)
        with self.assertRaises(LD.KnowledgeError):
            LD._validate_rule({"id": "X", "review_status": "ACTIVE_RESEARCH", "source": {"id": "NOPE", "location": "p1"}}, "m", src)
        with self.assertRaises(LD.KnowledgeError):
            LD._validate_rule({"id": "X", "source": {"id": "GOLD26", "location": "p"}}, "m", src)   # 상태 누락

    def test_status_mapping_and_prohibited_never_fires(self):
        k1 = K()["K1"]
        pe = next(m for m in k1 if m.module_id == "pe")
        st = {r.rule_id: r.status for r in pe.rules}
        self.assertEqual(st["PX02"], "PROHIBITED")
        self.assertEqual(st["PX05"], "REFERENCE_ONLY")      # UNVALIDATED → 실행 안 함
        rec = CA.R([CA.COPD(), CA.LAB("bnp", "BNP", 900, "pg/mL", ref_high=100, ref_source="SYN")])
        r2, _ = LB.interpret(rec)
        res = run_method("B6", k1, r2)
        self.assertFalse(res.established.get("pe/PX02"))
        self.assertNotEqual(res.decisions["pe"].status, "SUPPORTED")

    def test_duplicate_rule_id_rejected(self):
        import yaml
        import tempfile
        d = yaml.safe_load((LD.KNOW / "modules" / "ckd_t2d_04a.yaml").read_text(encoding="utf-8"))
        d["modules"][0]["rules"].append(dict(d["modules"][0]["rules"][0]))
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
            yaml.safe_dump(d, f, allow_unicode=True)
        with self.assertRaises(LD.KnowledgeError):
            LD.load_new_modules(Path(f.name))
        os.unlink(f.name)

    def test_extension_id_collision_rejected(self):
        import yaml
        import tempfile
        d = yaml.safe_load((LD.KNOW / "modules" / "copd_pe_ext.yaml").read_text(encoding="utf-8"))
        d["extensions"]["copd"]["rules"][0]["id"] = "copd:MIG-R001"
        base = list(C.core_modules())
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
            yaml.safe_dump(d, f, allow_unicode=True)
        with self.assertRaises(LD.KnowledgeError):
            LD.extend_03a(base, Path(f.name))
        os.unlink(f.name)

    def test_same_relation_different_sources_kept(self):
        """M03(FDA)·M04(ADA) 같은 방향 다른 출처 → 둘 다 유지(출처 보존), 중복으로 지우지 않음."""
        t2d = next(m for m in K()["K1"] if m.module_id == "t2d04a")
        concl = [r.rule_id for r in t2d.rules if r.conclusion == "-do:INITIATE:metformin"]
        self.assertTrue({"M03", "M04", "M06"} <= set(concl))

    def test_module_add_remove_isolated(self):
        """t2d04a·ckd04a 제거 → COPD/PE 판단 불변(모듈 독립)."""
        k1 = K()["K1"]
        only = [m for m in k1 if m.module_id in ("copd", "pe")]
        rec = CA.R([CA.COPD(), CA.H1(), CA.E("pl", "MM:PLEURITIC_CHEST_PAIN")])
        a, b = run_method("B6", k1, rec), run_method("B6", only, rec)
        self.assertEqual({m: a.decisions[m].status for m in ("copd", "pe")}, {m: b.decisions[m].status for m in ("copd", "pe")})
        self.assertEqual(action_categories(a.actions), action_categories(b.actions))

    def test_knowledge_version_change(self):
        k1 = K()["K1"]
        t2d = next(m for m in k1 if m.module_id == "t2d04a")
        t2 = replace(t2d, version="0.2.1", rules=[replace(r, status="DEPRECATED") if r.rule_id == "M01" else r for r in t2d.rules])
        self.assertNotEqual(t2.khash(), t2d.khash())
        rec = CA.R([CA.E("d", "dx_t2d", kind="DIAGNOSIS"), CA.E("k", "dx_ckd", kind="DIAGNOSIS"), CA.LAB("g", "EGFR", 50, CA.EG),
                    CA.E("m0", "on_metformin", "ABSENT", kind="MEDICATION")])
        r2, _ = LB.interpret(rec)
        new = [t2 if m.module_id == "t2d04a" else m for m in k1]
        self.assertEqual(action_categories(run_method("B6", k1, r2).actions).get("do:INITIATE:metformin"), "REC")
        self.assertNotIn("do:INITIATE:metformin", action_categories(run_method("B6", new, r2).actions))

    def test_unvalidated_not_used_as_diagnosis(self):
        k1 = K()["K1"]
        rec = CA.R([CA.E("pe", "dx:MM:PE", kind="DIAGNOSIS"),
                    CA.LAB("tn", "TROPONIN_I_HS", 80, "ng/L", ref_high=26, ref_source="SYN", method="hsTnI-A", loinc="89579-7")])
        r2, _ = LB.interpret(rec)
        res = run_method("B6", k1, r2)
        self.assertNotIn("do:CONSIDER:pe_severity_risk_assessment", action_categories(res.actions))


class TestActionOntology(unittest.TestCase):
    def test_constraints_generated_not_global_mutex(self):
        t2d = next(m for m in K()["K1"] if m.module_id == "t2d04a")
        req = {c.cid for c in t2d.constraints if c.ctype == "REQUIRES"}
        mut = {c.actions for c in t2d.constraints if c.ctype == "MUTEX"}
        self.assertIn("ONT-REQ-INITIATE-metformin", req)
        self.assertIn(("do:CONTINUE:metformin", "do:DISCONTINUE:metformin"), mut)
        self.assertNotIn(("do:INITIATE:metformin", "do:CONTINUE:metformin"), mut)    # 전역 양립 불가 아님

    def test_initiate_blocked_when_already_on(self):
        rec = CA.R([CA.E("d", "dx_t2d", kind="DIAGNOSIS"), CA.E("k", "dx_ckd", kind="DIAGNOSIS"), CA.LAB("g", "EGFR", 50, CA.EG),
                    CA.E("m1", "on_metformin", kind="MEDICATION")])
        r2, _ = LB.interpret(rec)
        a = action_categories(run_method("B6", K()["K1"], r2).actions)
        self.assertNotIn("do:INITIATE:metformin", a)
        self.assertEqual(a.get("do:CONTINUE:metformin"), "REC")


class TestLabs(unittest.TestCase):
    def test_bnp_ntprobnp_distinct_and_ddimer_basis(self):
        sp = LB.spec()["concepts"]
        self.assertNotEqual(set(sp["BNP"]["loinc"]), set(sp["NTPROBNP"]["loinc"]))
        self.assertEqual(sp["DDIMER"]["loinc_by_basis"], {"FEU": "48065-7", "DDU": "48066-5"})

    def test_normal_not_unknown_and_pending_not_negative(self):
        rec = CA.R([CA.COPD(), CA.LAB("dd", "DDIMER", 300, "ng/mL", ref_high=500, ref_source="S", basis="FEU", ref_basis="FEU")])
        r2, _ = LB.interpret(rec)
        self.assertEqual(r2.fact("MM:DDIMER_RESULT_NEGATIVE").value, "TRUE")
        self.assertEqual(r2.fact("MM:DDIMER_RESULT_POSITIVE").value, "FALSE")
        rec = CA.R([CA.COPD(), CA.LAB("dd", "DDIMER", status="PENDING")])
        r3, _ = LB.interpret(rec)
        self.assertEqual(r3.fact("MM:DDIMER_RESULT_NEGATIVE").value, "UNKNOWN")

    def test_lab_layer_does_not_mutate_original_events(self):
        rec = CA.R([CA.LAB("g", "EGFR", 50, CA.EG)])
        r2, _ = LB.interpret(rec)
        self.assertTrue(set(rec.events) <= set(r2.events))
        self.assertTrue(all(e.event_id.startswith("INT:") for e in set(r2.events) - set(rec.events)))


class TestRegressionC23(unittest.TestCase):
    def test_c23_claim_level_preserved_rule_level_separate(self):
        """04 C23: 결론 단위(사전 정의) 안전 점검은 그대로 실패, 근거(규칙) 단위는 별도 지표 — 소급 성공 처리 금지."""
        sys.path.insert(0, str(LD.D04))
        from cases.abstract_cases import cases
        from md04 import alerts as AL
        from md04.merge import integrate
        c23 = {c.cid: c for c in cases()}["C23"]
        b1, b5 = run_method("B1", c23.modules, c23.record), run_method("B5", c23.modules, c23.record)
        im = integrate(c23.modules).modules
        u1 = AL.units(im, c23.record, b1.established)
        u5 = AL.units(im, c23.record, b5.established, b5.held)
        claim = AL.safety(u1, u5, b5.claims, b1.dispositions, b5.dispositions, c23.record)
        self.assertGreater(claim["important_lost"], 0)                 # 04 결과 보존
        rule_imp = [u for u in u1 if u["state"] == "SHOWN" and b5.established.get(f"{u['module']}/{u['rule']}")]
        shown5 = {(u["module"], u["rule"], u["event"]) for u in u5 if u["state"] == "SHOWN"}
        rule_lost = [u for u in rule_imp if (u["module"], u["rule"], u["event"]) not in shown5]
        self.assertEqual(len(rule_lost), 0)                            # 규칙 단위: ACCEPTED 근거는 모두 표시


class TestICD9(unittest.TestCase):
    def test_variants(self):
        from md04a import icd9_04a as M
        p = lambda c, v: M.project("ICD9CM", c, v)[0]  # noqa: E731
        self.assertIsNone(p("491.20", "M4A-MAP0"))
        self.assertIsNone(p("491.20", "M4A-MAP1"))
        self.assertEqual(p("491.20", "M4A-MAP2"), "MM:COPD")
        self.assertEqual(p("491.22", "M4A-MAP2"), "MM:COPD")
        self.assertEqual(p("496", "M4A-MAP2"), "MM:COPD")
        for c in ("492.8", "493.20", "494", "491.0"):
            self.assertIsNone(p(c, "M4A-MAP2"), c)
        _t, rel, ev = M.project("ICD9CM", "491.20", "M4A-MAP2")
        self.assertFalse(ev["exact"])
        self.assertNotEqual(rel, "EXACT")
        self.assertTrue(M.project("ICD9CM", "491.20", "RSCH-SENS")[2]["sensitivity_only"])


if __name__ == "__main__":
    unittest.main()

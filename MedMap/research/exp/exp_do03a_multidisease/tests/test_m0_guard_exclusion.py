"""M0 기준선(기존 코드 무수정 호출)·실데이터 차단 가드·실데이터 실행기 골격·검증된 배제 규칙 경로(픽스처)."""
import dataclasses
import json
import os
import re
import unittest
from pathlib import Path

import _common as X
from md03a import baselines_m0 as M0


class M0Baselines(unittest.TestCase):
    def test_m0_runs_and_matches_freeze_shas(self):
        store, _ = X.core()
        out = M0.run_m0(store, X.kg_of(X.scen("S03")))
        self.assertEqual(out["M0a"]["decision"], "SIGNAL")
        self.assertEqual(out["M0b"]["decision"], "COEXISTENCE_REVIEW")
        fz = json.loads((X._paths.D01B / "FREEZE.json").read_text())
        shas = M0.code_shas()
        self.assertEqual(shas["graph_engine.py"], fz["decision_code"]["exp01b_graph_engine/graph_engine.py"])
        self.assertEqual(shas["coexistence_audit.py"], fz["decision_code"]["exp_do01b_coexistence/coexistence_audit.py"])
        self.assertEqual(shas["relations.yaml"], fz["relations_yaml"])

    def test_m0a_not_run_without_copd(self):
        store, _ = X.core()
        out = M0.run_m0(store, X.kg_of(X.scen("S02")))
        self.assertEqual(out["M0a"]["decision"], "NOT_RUN")
        self.assertEqual(out["M0b"]["decision"], "NOT_APPLICABLE")              # 01B 는 COPD 없으면 PE 를 평가하지 않음

    def test_product_engine_recorded_not_used(self):
        self.assertIn("NOT_COMPARABLE", M0.PRODUCT_CHECK["decision"])


class Guards(unittest.TestCase):
    def test_guards_installed(self):
        self.assertTrue(X.G02A.installed() and X.G02B.is_installed())

    def test_real_data_paths_blocked(self):
        for p in ("<WINDOWS_HOME>/Downloads/MIMIC-IV-Ext-PE.csv", str(Path.home() / "medmap_exp_do01_sealed" / "x.json")):
            with self.assertRaises(PermissionError):
                open(p)
        with self.assertRaises(PermissionError):
            os.listdir("<WINDOWS_HOME>/Downloads")

    def test_no_real_data_paths_in_03a_source(self):
        pat = re.compile(r"(/mnt/[a-z]/Users/[^\s\"']*Downloads|mimic_raw|mc-med/|MIMIC-IV-Ext-PE\.csv|er-reason-1)", re.I)
        for p in list((X.ROOT / "md03a").glob("*.py")) + list((X.ROOT / "scenarios").glob("*.py")) + list((X.ROOT / "evaluation").glob("*.py")):
            self.assertIsNone(pat.search(p.read_text(encoding="utf-8")), p.name)

    def test_realdata_runner_blocked_without_approval(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("rdr", X.ROOT / "governance" / "realdata_runner.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertFalse(m.APPROVAL_PATH.exists())
        self.assertEqual(m.main([]), 3)


class VerifiedExclusionFixture(unittest.TestCase):
    """픽스처(의학 지식 아님): 검증된 배제 규칙이 '선언되고 발동'할 때만 EXCLUDED, 지지 근거와 함께면 CONFLICT."""
    def _setup(self):
        from ontology.schema import KnowledgeAssertion
        from md03a.module_loader import index_modules
        store, mis = X.core()
        s2 = store.copy()
        s2.add_assertion(KnowledgeAssertion("FIX-EXCL-1", "FIX-EXCL-1", "MM:DDIMER_RESULT_NEGATIVE", "WEAKENS_HYPOTHESIS", "MM:PE",
                                            "SRC:02B_MODEL", "-", "-", "MODEL_DESIGN", "fixture", "fixture", "fixture", "fixture",
                                            "UNVALIDATED", "ACTIVE_FOR_REASONING", "2026-11-24", "2026-11-24",
                                            required_conditions=("MM:PRETEST_NON_HIGH_DOCUMENTED",), semantic_tags=("VERIFIED_EXCLUSION",)))
        pe = [m.module for m in mis if m.module.module_id == "pe"][0]
        mod = dataclasses.replace(pe, relation_ids=pe.relation_ids + ("FIX-EXCL-1",),
                                  exclusion_rules=((("assertion_id", "FIX-EXCL-1"), ("basis", "fixture")),))
        return s2, index_modules(s2, [mod])[0]

    def test_excluded_only_when_triggered(self):
        from md03a.engine import evaluate
        s2, mi = self._setup()
        self.assertEqual(evaluate(s2, mi, X.kg_of(X.scen("S10c"), s2)).assessment_status, "EXCLUDED")
        self.assertEqual(evaluate(s2, mi, X.kg_of(X.scen("S10b"), s2)).assessment_status, "UNKNOWN")

    def test_exclusion_with_support_is_conflict(self):
        from md03a.engine import evaluate
        from scenarios.synthetic_scenarios import Scenario
        s2, mi = self._setup()
        evs = X.scen("S10c").evidences + [X.ev("he", "HP:0002105")]
        a = evaluate(s2, mi, X.kg_of(Scenario("FX2", "fx", evs, X.scen("S10c").hypotheses), s2))
        self.assertEqual(a.assessment_status, "CONFLICT")


if __name__ == "__main__":
    unittest.main()

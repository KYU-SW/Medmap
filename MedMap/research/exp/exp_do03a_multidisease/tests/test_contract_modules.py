"""표준 출력 계약(§6) · 모듈 파일(데이터) · 엔진 일반성(질병 하드코딩 없음)."""
import re
import unittest

import _common as X
from md03a import core as C
from md03a import module_loader as ML
from tools.split_modules import mechanical_split


class Contract(unittest.TestCase):
    def test_fields_exact(self):
        a = X.run(X.scen("S03"))[1]["pe"]
        d = a.to_dict()
        for f in C.OUTPUT_FIELDS:
            self.assertIn(f, d)
        self.assertNotIn("probability", str(sorted(d)))
        self.assertNotIn("score", " ".join(sorted(d)))

    def test_status_guards(self):
        with self.assertRaises(ValueError):
            C.DiseaseAssessment("MM:PE", "pe@0", "CONFLICT", review_required=False)
        with self.assertRaises(ValueError):
            C.DiseaseAssessment("MM:PE", "pe@0", "EXCLUDED", exclusion_rules=[{"assertion_id": "x", "met": False}])
        with self.assertRaises(ValueError):
            C.DiseaseAssessment("MM:PE", "pe@0", "PROBABLE")


class Modules(unittest.TestCase):
    def test_relation_ids_equal_mechanical_split(self):
        split = mechanical_split()
        for m in ML.default_modules():
            self.assertEqual(list(m.relation_ids), split[m.module_id], m.module_id)

    def test_all_46_relations_covered(self):
        ids = set()
        for m in ML.default_modules():
            ids |= set(m.relation_ids)
        self.assertEqual(len(ids), 46)

    def test_missing_relation_id_stops(self):
        import dataclasses
        store, mis = X.core()
        bad = dataclasses.replace(mis[0].module, relation_ids=("R999",))
        with self.assertRaises(ML.ModuleError):
            ML.select_assertions(store, bad)

    def test_unknown_disease_concept_stops(self):
        import dataclasses
        store, mis = X.core()
        with self.assertRaises(ML.ModuleError):
            ML.select_assertions(store, dataclasses.replace(mis[0].module, disease_concept="MM:NOPE"))

    def test_knowledge_hash_stable_and_module_specific(self):
        store, mis = X.core()
        again = ML.index_modules(store, ML.default_modules())
        self.assertEqual([m.khash for m in mis], [m.khash for m in again])
        self.assertNotEqual(mis[0].khash, mis[1].khash)

    def test_state_activation_requires_basis(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.yaml"
            p.write_text("module_id: x\ndisease_concept: MM:PE\nversion: '0'\nrelation_ids: []\nfrom_02b_modules: []\nexclusion_rules: []\n"
                         "state_activation: {MM:PE: {by: [HYPOTHESIS]}}\n", encoding="utf-8")
            with self.assertRaises(ML.ModuleError):
                ML.load_module_file(p)


class EngineGenerality(unittest.TestCase):
    """엔진 코드에 질병 개념·관계 id 가 없어야 한다(모듈 추가 = 데이터 파일만)."""
    def test_no_disease_or_relation_literals_in_engine_code(self):
        for name in ("engine.py", "module_loader.py", "evidence_fusion.py", "core.py", "alert_management.py", "patient_graph.py",
                     "conflict_resolution.py"):
            src = (X.ROOT / "md03a" / name).read_text(encoding="utf-8")
            src = re.sub(r'"""[\s\S]*?"""', "", src)
            code = "\n".join(line.split("#")[0] for line in src.splitlines())
            self.assertIsNone(re.search(r"\bR0\d\d\b", code), name)
            self.assertNotIn("MM:COPD", code, name)
            self.assertNotIn("MM:PE", code, name)


if __name__ == "__main__":
    unittest.main()

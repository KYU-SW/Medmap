"""모듈 데이터 검증: 공식 코드·계층이 로컬 원본 추출본과 일치(지어낸 ID 없음), 새 질병 = 데이터만, 합성 표시, RDF 내보내기."""
import unittest

import _common as X
from ontology.codes import OfficialIdIndex
from ontology.export_rdf import to_turtle, turtle_stats
from ontology import m3m4_adapter as AD

SYS = ("SNOMEDCT", "HPO", "NCIT", "LOINC", "RXNORM", "HGNC", "ICD10CM")


class OfficialIds(unittest.TestCase):
    def test_every_checked_code_exists_locally(self):
        idx = OfficialIdIndex()
        s, _ = X.full_store()
        missing, unchecked = [], set()
        for c in s.concepts.values():
            for m in c.codes:
                if m.system in SYS:
                    if not idx.exists(m.system, m.code):
                        missing.append((c.concept_id, m.system, m.code))
                else:
                    unchecked.add(m.system)
        self.assertEqual(missing, [])
        self.assertEqual(unchecked, {"MONDO", "UCUM"})             # 원본 미보유 체계 — 보고서에 '미검증'으로 명시

    def test_official_isa_assertions_match_extract(self):
        idx = OfficialIdIndex()
        edges = idx.isa_edges()
        s, _ = X.full_store()
        sysmap = {"SRC:SNOMEDCT_INT": "SNOMEDCT", "SRC:HPO": "HPO", "SRC:NCIT_UMLS": "NCIT"}
        for a in s.assertions.values():
            if a.predicate != "IS_A" or a.evidence_type != "OFFICIAL_TERMINOLOGY_HIERARCHY":
                continue
            sysname = sysmap[a.source_id]
            ch = [m.code for m in s.concepts[a.subject_id].codes if m.system == sysname]
            pa = [m.code for m in s.concepts[a.object_id].codes if m.system == sysname]
            self.assertTrue(any((sysname, c, p) in edges for c in ch for p in pa), a.assertion_id)


class DataOnlyExtension(unittest.TestCase):
    def test_new_modules_do_not_change_copd_pe_engine_knowledge(self):
        core, _ = X.core_store()
        full, _ = X.full_store()
        self.assertEqual(AD.kb_structure(AD.ontology_to_kb(core)), AD.kb_structure(AD.ontology_to_kb(full)))
        self.assertNotEqual(core.version_hash(), full.version_hash())

    def test_new_disease_module_loaded_as_data(self):
        """임시 질병 모듈(YAML)을 추가해도 엔진 코드 변경 없이 질의 가능."""
        import tempfile
        from pathlib import Path
        from ontology.store import load_module
        from ontology import query as Q
        s = X.fresh_full_store()
        y = """module: tmp_synthetic_disease
version: "0"
description: "합성"
assertion_defaults: {source_id: SRC:SYNTHETIC_SCHEMA, source_version: "-", source_location: "-", evidence_type: SYNTHETIC_SCHEMA_TEST,
  applicability_conditions: "합성", population_scope: "합성", clinical_context: "합성", limitations: "합성", validation_status: SYNTHETIC_TEST_ONLY,
  permitted_use: UNVALIDATED, created_at: "2026-11-24", updated_at: "2026-11-24"}
concepts:
  - {concept_id: "SYN:DZ_A", concept_type: Disease, label: "합성 질병 A", synthetic: true}
  - {concept_id: "SYN:DZ_A1", concept_type: DiseaseSubtype, label: "합성 질병 A1", synthetic: true}
assertions:
  - {assertion_id: SYN-1, subject_id: "SYN:DZ_A1", predicate: IS_A, object_id: "SYN:DZ_A"}
  - {assertion_id: SYN-2, subject_id: "SYN:DZ_A", predicate: CAN_EXPLAIN, object_id: MM:CC_COUGH}
"""
        with tempfile.TemporaryDirectory(dir=str(X.ROOT / "logs")) as d:
            p = Path(d) / "tmp.yaml"
            p.write_text(y, encoding="utf-8")
            load_module(s, p)
        self.assertEqual([n for n, _d, _p in Q.q1_subtypes(s, "SYN:DZ_A", include=("UNVALIDATED",)).items], ["SYN:DZ_A1"])
        self.assertEqual(AD.compare_kb(AD.ontology_to_kb(s), AD.KL.load_relations()), [])

    def test_synthetic_flags(self):
        s, _ = X.full_store()
        for a in s.assertions.values():
            if a.evidence_type == "SYNTHETIC_SCHEMA_TEST":
                self.assertIn(a.permitted_use, ("UNVALIDATED", "REFERENCE_ONLY"), a.assertion_id)
                self.assertEqual(a.validation_status, "SYNTHETIC_TEST_ONLY", a.assertion_id)


class Export(unittest.TestCase):
    def test_turtle(self):
        s, _ = X.full_store()
        ttl = to_turtle(s)
        st = turtle_stats(ttl)
        self.assertTrue(st["all_terminated"])
        self.assertIn("rdfs:subClassOf", ttl)
        self.assertNotIn("SYNTHETIC_SCHEMA_TEST", ttl)                       # 합성 단언은 기본 내보내기 제외
        self.assertIn("SYNTHETIC_SCHEMA_TEST", to_turtle(s, include_synthetic=True))


class SchemaCoverage(unittest.TestCase):
    def test_spec_types_and_predicates(self):
        from ontology.schema import CONCEPT_TYPES, PREDICATES, SPEC_PREDICATES
        self.assertEqual([p for p in SPEC_PREDICATES if p not in PREDICATES], [])
        self.assertEqual(sum(len(v) for v in CONCEPT_TYPES.values()), 7 + 8 + 10 + 7 + 8 + 7 + 8)
        for p in PREDICATES.values():
            self.assertTrue(p.meaning and p.direction and p.layer and p.reasoning_use, p.name)


if __name__ == "__main__":
    unittest.main()

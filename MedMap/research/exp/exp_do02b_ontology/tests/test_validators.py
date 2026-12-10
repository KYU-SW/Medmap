"""검증기 A~G: 정상 지식에서 형식 오류 0 + 오류 주입(변이)마다 해당 검증기가 잡는지(검증기 자체 검증)."""
import unittest
from dataclasses import replace

import _common as X
from ontology import validators as V
from ontology import m3m4_adapter as AD
from ontology.patient_kg import MeasurementInput, build_patient_kg, to_m3_inputs
from ontology.schema import Concept


def codes(fs, sev=None):
    return {f.code for f in fs if sev is None or f.severity == sev}


class Clean(unittest.TestCase):
    def test_full_store_no_formal_errors(self):
        s, _ = X.full_store()
        fs = V.run_all(s, kb=AD.ontology_to_kb(s))
        self.assertEqual([f for f in fs if f.severity == V.FE], [])
        self.assertEqual(codes(fs, V.ER), {"HIERARCHY_SOURCE_DISAGREEMENT"})   # 출처 간 계층 불일치 2건 = 전문가 검토 대상


class MutationA(unittest.TestCase):
    def test_schema_errors_detected(self):
        s = X.fresh_full_store()
        a = s.assertions["MIG-R001"]
        s.add_assertion(replace(a, assertion_id="BAD1", object_id="MM:DOES_NOT_EXIST"))
        s.add_assertion(replace(a, assertion_id="BAD2", subject_id="MM:CC_DYSPNEA", object_id="MM:CC_COUGH"))   # CAN_EXPLAIN 시작 유형 위반
        s.add_assertion(replace(a, assertion_id="BAD3", predicate="CAUSES"))
        s.add_assertion(replace(a, assertion_id="BAD4", limitations=""))
        self.assertTrue({"MISSING_CONCEPT_REFERENCE", "TYPE_NOT_ALLOWED", "UNKNOWN_PREDICATE", "REQUIRED_FIELD_EMPTY"}
                        <= codes(V.validate_schema(s)))

    def test_patient_type_rejected_by_store(self):
        from ontology.store import StoreError
        with self.assertRaises(StoreError):
            X.fresh_full_store().add_concept(Concept("patient:1", "Patient", "p"))


class MutationB(unittest.TestCase):
    def test_cycle_self_category(self):
        s = X.fresh_full_store()
        a = s.assertions["LC-H-HPO-1"]
        s.add_assertion(replace(a, assertion_id="CYC", subject_id="MM:NSCLC", object_id="MM:LUNG_ADENOCARCINOMA", conflict_group=None))
        s.add_assertion(replace(a, assertion_id="SELF", subject_id="MM:NSCLC", object_id="MM:NSCLC", conflict_group=None))
        s.add_assertion(replace(a, assertion_id="XCAT", subject_id="MM:CC_DYSPNEA", object_id="MM:PE", conflict_group=None))
        s.add_assertion(replace(a, assertion_id="INV", predicate="HAS_SUBTYPE", subject_id="MM:LUNG_ADENOCARCINOMA", object_id="MM:NSCLC",
                                conflict_group=None))
        c = {f.code for f in V.validate_hierarchy(s)}
        self.assertTrue({"IS_A_CYCLE", "SELF_REFERENCE", "IS_A_ACROSS_CATEGORY", "INVERSE_INCONSISTENT"} <= c)

    def test_duplicate_concept_candidate(self):
        s = X.fresh_full_store()
        s.add_concept(replace(s.concepts["MM:PE"], concept_id="MM:PE_DUP", legacy_m3_id=None))
        self.assertIn("DUPLICATE_CONCEPT_CANDIDATE", codes(V.validate_hierarchy(s), V.ER))


class MutationC(unittest.TestCase):
    def test_general_to_pleuritic_mapping(self):
        s = X.fresh_full_store()
        c = s.concepts["MM:CC_CHEST_PAIN"]
        s.concepts["MM:CC_CHEST_PAIN"] = replace(c, codes=c.codes + (replace(c.codes[0], code="HP:0033771"),))
        self.assertIn("PROHIBITED_MAPPING_PRESENT", codes(V.validate_semantics(s)))

    def test_active_condition_and_test_vs_result(self):
        s = X.fresh_full_store()
        a = s.assertions["MIG-R041"]
        s.remove_assertion(a.assertion_id)
        s.add_assertion(replace(a, required_conditions=()))
        b = s.assertions["MIG-R050"]
        s.add_assertion(replace(b, assertion_id="BADTEST", subject_id="MM:DDIMER"))
        s.add_assertion(replace(s.assertions["MIG-R033"], assertion_id="RFSUP", subject_id="MM:HX_VTE"))
        c = codes(V.validate_semantics(s))
        self.assertTrue({"ACTIVE_STATUS_CONDITION_NOT_STRUCTURED", "TEST_CONCEPT_USED_AS_RESULT", "RISK_FACTOR_USED_AS_SUPPORT"} <= c)

    def test_patient_downward_promotion_and_unconfirmed_negative(self):
        s, _ = X.full_store()
        kg = build_patient_kg(s, "SYN", "E", X.T0, [X.ev("p1", "HP:0033771", provenance={"mapped_from_concept": "HP:0100749"}),
                                                     X.ev("p2", "MM:COPD", "Disease", "PRESENT", -9999),
                                                     X.ev("p3", "HP:0002105", status="NOT_MENTIONED")])
        self.assertIn("MAPPING_PROHIBITED", kg.observations["obs:p1"].mapping_reason)
        o = kg.observations["obs:p1"]
        kg.observations["obs:p1"] = replace(o, usable=True)                  # 매핑 결정을 우회했다고 가정 → 검증기가 잡아야 함
        m = to_m3_inputs(s, kg)
        it = m.asof.items["CC_HEMOPTYSIS"]
        m.asof.items["CC_HEMOPTYSIS"] = replace(it, state="CONFIRMED_NEGATIVE")   # 미확인 → 음성 오류 주입
        c = codes(V.validate_patient_semantics(s, kg, m))
        self.assertTrue({"DOWNWARD_PROMOTION_PARENT_TO_CHILD", "PROHIBITED_MAPPING_USED", "UNCONFIRMED_AS_NEGATIVE"} <= c, c)


class MutationD(unittest.TestCase):
    def test_provenance_errors(self):
        s = X.fresh_full_store()
        a = s.assertions["MIG-R033"]
        s.add_assertion(replace(a, assertion_id="D1", source_id="S99"))
        s.add_assertion(replace(a, assertion_id="D2", source_version=""))
        s.add_assertion(replace(a, assertion_id="D3", applicability_conditions=""))
        s.add_assertion(replace(a, assertion_id="D4", evidence_type="SYNTHETIC_SCHEMA_TEST"))
        s.add_assertion(replace(a, assertion_id="D5", source_refs=(replace(a.source_refs[0], verification="MEMORY"),)))
        c = codes(V.validate_provenance(s))
        self.assertTrue({"UNKNOWN_SOURCE_REFERENCE", "SOURCE_VERSION_MISSING", "APPLICABILITY_MISSING", "SYNTHETIC_ASSERTION_ACTIVE",
                         "EVIDENCE_FROM_MEMORY"} <= c, c)


class MutationE(unittest.TestCase):
    def test_time(self):
        s, _ = X.full_store()
        kg = build_patient_kg(s, "SYN", "E", X.T0, [X.ev("t1", "HP:0002094", observed=-10, documented=-30, avail=-5)])
        self.assertIn("DOCUMENTED_BEFORE_OBSERVED", codes(V.validate_time(kg)))
        o = kg.observations["obs:t1"]
        kg.observations["obs:t1"] = replace(o, evidence=replace(o.evidence, available_at=X.t(30)))   # 미래 정보 주입
        self.assertIn("FUTURE_INFORMATION", codes(V.validate_time(kg)))

    def test_excluded_not_in_m3(self):
        s, _ = X.full_store()
        kg = build_patient_kg(s, "SYN", "E", X.T0, [X.ev("x1", "MM:COPD", "Disease", "PRESENT", -9999),
                                                     X.ev("x2", "HP:0002105", avail=60)])
        m = to_m3_inputs(s, kg)
        self.assertEqual(V.validate_time(kg, m), [])
        self.assertEqual(m.asof.items["CC_HEMOPTYSIS"].state, "NO_RECORD")


class MutationF(unittest.TestCase):
    def test_units_methods_ranges(self):
        s, _ = X.full_store()
        evs = [X.ev("f1", "LOINC:2276-4", "LaboratoryTest"), X.ev("f2", "LOINC:2276-4", "LaboratoryTest", avail=-30),
               X.ev("f3", "LOINC:718-7", "LaboratoryTest")]
        ms = [MeasurementInput("m1", "f1", "MM:FERRITIN", "RESULTED", 8.0, "MM:UNIT_NG_ML", "M-A", "MM:REFRANGE_FERRITIN_SYNTH", "LOW",
                               "SYNTHETIC_PEDIATRIC"),
              MeasurementInput("m2", "f2", "MM:FERRITIN", "RESULTED", 0.8, "MM:UNIT_G_DL", "M-B", None, None),
              MeasurementInput("m3", "f3", "MM:HEMOGLOBIN", "NOT_PERFORMED", None, None, None, None, "NORMAL")]
        kg = build_patient_kg(s, "SYN", "E", X.T0, evs, measurements=ms)
        c = codes(V.validate_units_tests(s, kg))
        self.assertTrue({"UNIT_NOT_DECLARED_FOR_TEST", "UNIT_MIXING_IN_SERIES", "METHOD_MIXING_IN_SERIES", "NOT_PERFORMED_AS_NORMAL",
                         "REFERENCE_RANGE_POPULATION_MISMATCH"} <= c, c)

    def test_interpretation_without_condition(self):
        s = X.fresh_full_store()
        s.add_assertion(replace(s.assertions["CKD-SYN-17"], assertion_id="F-NOCOND", required_conditions=()))
        self.assertIn("TEST_INTERPRETATION_WITHOUT_CONDITION", codes(V.validate_units_tests(s)))


class MutationG(unittest.TestCase):
    def test_change_validator_clean(self):
        from ontology.builder import build_store
        from ontology.migrate_relations import build_core_store
        self.assertEqual(V.validate_change(build_core_store, build_store), [])

    def test_change_validator_detects_semantic_change(self):
        from ontology.builder import build_store
        from ontology.migrate_relations import build_core_store

        def broken_core():
            s, r = build_core_store()
            a = s.assertions["MIG-R035"]
            s.remove_assertion(a.assertion_id)
            s.add_assertion(replace(a, semantic_tags=()))                # '단일 점수표 항목' 의미 손실 주입
            return s, r
        self.assertIn("COPD_PE_SEMANTICS_CHANGED", codes(V.validate_change(broken_core, build_store)))

    def test_version_hash_changes_on_edit(self):
        s = X.fresh_full_store()
        h = s.version_hash()
        a = s.assertions["MIG-R001"]
        s.remove_assertion(a.assertion_id)
        s.add_assertion(replace(a, limitations=a.limitations + " (변경)"))
        self.assertNotEqual(h, s.version_hash())


if __name__ == "__main__":
    unittest.main()

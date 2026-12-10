"""정적 분리(참조 라벨 ↔ 구조 평가) + 감사 수치(개념 종류 수, 02A→02B COPD 전달) + 집계·가림."""
import re
import unittest
from datetime import timedelta

from _common import BASE, ROOT, case, dx, row

STRUCT_FILES = ("r1/structural.py", "r1/aggregate.py", "r1/contract_r1.py", "r1/copd_mapping.py")


class StaticSeparation(unittest.TestCase):
    def test_structural_code_has_no_reference_groups(self):
        for f in STRUCT_FILES:
            src = (ROOT / f).read_text(encoding="utf-8")
            for tok in ("PE_POS", "PE_NEG", "EXPECTED_01A", "label_counts"):
                self.assertFalse(tok in src, f"{f}: {tok}")
            self.assertIsNone(re.search(r"\[\s*['\"]label['\"]\s*\]", src), f)            # 라벨 열 접근 없음
            self.assertNotIn("import cohort", src)
            self.assertNotIn("from .cohort", src)
            self.assertFalse("real_cases" in src, f)

    def test_public_output_has_no_group_keys(self):
        import run_r1 as R
        res, fl = {}, {}
        for v in R.VARIANTS_RUN:
            res[v], fl[v] = R.split_failed(R.evaluate(R.dry_run_cases(), v))
        chk = {"n_cases_from_01a_loader": 4, "excluded_t1_not_before_reference": 0, "matches_01a_reported_counts": True}
        _sd, pd = R.build_outputs("T", R.dry_run_cases(), chk, {}, [], res, fl, {})
        txt = repr({k: v for k, v in pd.items() if k != "interpretation_scope"})
        for tok in ("PE_POS", "PE_NEG", "label", "sensitivity", "specificity", "AUC", "|M0|", "PE_VISIBLE", "|C|", "|D|", "|F|", "M2xM0b"):
            self.assertNotIn(tok, txt)
        self.assertIn("interpretation_scope", pd)


class AuditCounts(unittest.TestCase):
    def test_concept_type_count_from_code(self):
        from ontology.schema import ALL_TYPES, CONCEPT_TYPES, EXTENSION_TYPES, PREDICATES, SPEC_PREDICATES
        spec_listed = sum(len(v) for v in CONCEPT_TYPES.values()) - len(EXTENSION_TYPES)
        self.assertEqual(len(ALL_TYPES), 55)                 # 코드 정의 = 55(확장 2 포함)
        self.assertEqual(spec_listed, 53)                    # 사용자 사양 A~G 목록 = 53 → 문서의 '55 + 확장 2 = 57' 은 산술 오류
        self.assertEqual(set(EXTENSION_TYPES) <= ALL_TYPES, True)
        self.assertEqual((len(PREDICATES), len(SPEC_PREDICATES)), (41, 34))

    def test_02a_copd_phenotype_does_not_reach_02b_as_copd(self):
        """감사 7: 02A 사전의 COPD(HP:0006510, RELATED)는 02B·03A 에서 COPD 보유로 전달되지 않는다(같은 의미로 전달 안 됨)."""
        from contract import AssertionStatus, ClinicalEvidence, MappingStatus, PermittedUse, TimeAvailability, ValidationStatus
        from md03a.integration import run_modules
        from ontology.patient_kg import build_patient_kg, to_m3_inputs
        from _common import core
        store, mis = core()
        ce = ClinicalEvidence("e1", "HP:0006510", "Disease", "COPD", "copd", AssertionStatus.HISTORICAL, TimeAvailability.AVAILABLE_AS_OF,
                              BASE - timedelta(days=3), BASE - timedelta(days=3), BASE - timedelta(days=3), "doc", "ED_NOTE", "hpo",
                              MappingStatus.RELATED_MATCH, ValidationStatus.UNVALIDATED, PermittedUse.ACTIVE_FOR_REASONING, {"patient_key": "p"})
        kg = build_patient_kg(store, "p", "e", BASE, [ce])
        self.assertFalse(kg.observations["obs:e1"].usable)
        a = run_modules(store, mis, kg)
        self.assertNotIn("DIAGNOSIS_RECORD", {i.role for i in a["copd"].supporting_evidence})
        self.assertFalse(to_m3_inputs(store, kg).chronic.present)



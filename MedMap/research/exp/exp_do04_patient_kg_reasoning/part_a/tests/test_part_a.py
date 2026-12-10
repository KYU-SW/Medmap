"""담당 A 합성 테스트: MAP-0/1/2 투영, 대조군, 표현형, LabResultV3 6상태·비교 거부·NO_REFERENCE. 실데이터 없음."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import _common  # noqa: E402,F401  (실데이터 가드 설치)
sys.path.insert(0, str(ROOT / "part_a"))
import copd_map as CM  # noqa: E402
import lab_result_v3 as L  # noqa: E402


class TestCopdMap(unittest.TestCase):
    def test_map0_reproduces_r1(self):
        for code in ("491.21", "496", "491.20"):
            self.assertIsNone(CM.project("ICD9CM", code, "MAP-0")[0])           # R1: ICD-9 미전달
        self.assertEqual(CM.project("ICD10CM", "J44.1", "MAP-0")[0], "MM:COPD")

    def test_map1(self):
        self.assertEqual(CM.project("ICD9CM", "496", "MAP-1")[0], "MM:COPD")
        self.assertEqual(CM.project("ICD9CM", "491.21", "MAP-1")[0], "MM:COPD")
        for code in ("491.20", "491.22", "493.20", "494", "518.81", "491.0"):
            self.assertIsNone(CM.project("ICD9CM", code, "MAP-1")[0], code)  # 추가 조건 필요·대조군

    def test_map1_status_not_exact_for_group_inclusion(self):
        _t, rel, ev = CM.project("ICD9CM", "496", "MAP-1")
        self.assertNotEqual(ev["mapping_status"], "EXACT_MATCH")

    def test_map2_sensitivity_only(self):
        t, _r, ev = CM.project("ICD9CM", "491.20", "MAP-2")
        self.assertEqual(t, "MM:COPD")
        self.assertTrue(ev["sensitivity_only"])
        self.assertFalse(ev["primary_analysis_allowed"])

    def test_exacerbation_code_is_past_record(self):
        _t, _r, ev = CM.project("ICD9CM", "491.21", "MAP-1")
        self.assertTrue(ev["exacerbation_in_code"])
        self.assertIn("PAST_EXACERBATION_RECORD", ev["exacerbation_temporal_rule"])


def lab(**kw):
    base = dict(patient_id="P", event_id="e", test_concept="MM:BNP", loinc=None, value=None, unit_ucum=None, unit_raw=None, method=None,
                ref_low=None, ref_high=None, ref_source=None, result_status="FINAL", interpretation="NOT_INTERPRETED",
                observed_at=datetime(2100, 1, 1, tzinfo=timezone.utc), available_at=None, source_doc=None, provenance={})
    base.update(kw)
    return L.LabResultV3(**base)


class TestLab(unittest.TestCase):
    def test_six_states_distinct(self):
        st = {lab(result_status=s).result_status for s in ("PENDING", "NOT_PERFORMED", "NOT_RECORDED", "UNINTERPRETABLE")}
        self.assertEqual(len(st), 4)
        n = lab(value=50.0, unit_ucum="pg/mL", ref_high=100.0, ref_source="SYN")
        h = lab(value=150.0, unit_ucum="pg/mL", ref_high=100.0, ref_source="SYN")
        self.assertEqual((L.interpret(n), L.interpret(h)), ("NORMAL", "ABNORMAL_HIGH"))

    def test_no_reference(self):
        self.assertEqual(L.interpret(lab(value=50.0, unit_ucum="pg/mL")), "NO_REFERENCE")

    def test_unit_method_mismatch_not_comparable(self):
        a = lab(value=50.0, unit_ucum="pg/mL")
        self.assertFalse(L.comparable(a, lab(value=50.0, unit_ucum="ng/L")))
        self.assertFalse(L.comparable(a, lab(value=50.0, unit_ucum="pg/mL", method="other")))
        self.assertTrue(L.comparable(a, lab(value=60.0, unit_ucum="pg/mL")))

    def test_pending_with_value_rejected(self):
        with self.assertRaises(L.LabResultError):
            lab(result_status="PENDING", value=1.0)


if __name__ == "__main__":
    unittest.main()

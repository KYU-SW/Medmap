"""P3(연구 근거 실험 패널)·P4(검사 결과 입력) 인터페이스 검증. 설계 수준이며 제품 화면에 연결하지 않았다."""
import unittest

import helpers  # noqa: F401

from medmap_integration import lab_results as L
from medmap_integration import research_panel as P


class ResearchPanelTest(unittest.TestCase):
    SESSION = {"E_66", "E_201", "E_123"}

    def assessment(self):
        return {"working_dx": "COPD_exacerbation", "status": "ASSESSED", "note": "",
                "supporting_nodes": ["dyspnea"], "unexplained": [("hemoptysis", "UNEXPLAINED_IN_GRAPH", ())],
                "conflicting_nodes": [], "undetermined": [("d_dimer", "NOT_TESTED")],
                "review_candidates": [("Pulmonary embolism", "unexplained finding")]}

    def build(self):
        return P.from_wd_assessment(self.assessment(),
                                    node_to_evidence={"dyspnea": ["E_66"], "hemoptysis": []},
                                    source_of={"dyspnea": "HPO:0002094", "hemoptysis": "HPO:0002105", "d_dimer": "TOY"},
                                    grade_of={"dyspnea": "REAL", "hemoptysis": "REAL", "d_dimer": "TOY"})

    def test_valid_panel_marked_experimental(self):
        panel = self.build()
        P.validate_panel(panel, self.SESSION)
        self.assertEqual(panel["status"], "EXPERIMENTAL")
        self.assertFalse(panel["product_feature"])
        self.assertTrue(panel["unexplained"][0]["unmapped_node"])     # 매핑 없는 노드는 지어내지 않고 표시

    def test_rejects_scores(self):
        panel = self.build()
        panel["supporting"][0]["score"] = 0.9
        with self.assertRaises(P.PanelError):
            P.validate_panel(panel, self.SESSION)

    def test_rejects_unmarked(self):
        panel = self.build()
        panel["product_feature"] = True
        with self.assertRaises(P.PanelError):
            P.validate_panel(panel, self.SESSION)

    def test_rejects_evidence_not_in_session(self):
        panel = self.build()
        panel["supporting"][0]["evidence_ids"] = ["E_45"]
        with self.assertRaises(P.PanelError):
            P.validate_panel(panel, self.SESSION)

    def test_rejects_missing_provenance(self):
        panel = self.build()
        panel["supporting"][0]["source_ref"] = None
        with self.assertRaises(P.PanelError):
            P.validate_panel(panel, self.SESSION)

    def test_rejects_undetermined_as_negative(self):
        panel = self.build()
        panel["undetermined"][0]["patient_status"] = "NEGATIVE"
        with self.assertRaises(P.PanelError):
            P.validate_panel(panel, self.SESSION)


class LabObservationTest(unittest.TestCase):
    def ctpa(self, **kw):
        d = {"test_code": "CTPA", "state": "POSITIVE", "ordered_at": "2026-11-20T10:00:00Z",
             "collected_at": "2026-11-20T11:00:00Z", "result_available_at": "2026-11-20T12:30:00Z", "source": "RESEARCH_REPLAY"}
        d.update(kw)
        return L.LabObservation.from_dict(d)

    def test_as_of_before_result_is_pending_not_negative(self):
        o = L.as_of(self.ctpa(), "2026-11-20T12:00:00Z")
        self.assertEqual(o.state, "PENDING")
        self.assertIsNone(o.result_available_at)

    def test_as_of_before_order_is_not_recorded(self):
        self.assertEqual(L.as_of(self.ctpa(), "2026-11-20T09:00:00Z").state, "NOT_RECORDED")

    def test_as_of_after_result(self):
        self.assertEqual(L.as_of(self.ctpa(), "2026-11-20T13:00:00Z").state, "POSITIVE")

    def test_time_order_enforced(self):
        with self.assertRaises(L.LabValidationError):
            self.ctpa(result_available_at="2026-11-20T09:00:00Z")

    def test_resulted_requires_available_time(self):
        with self.assertRaises(L.LabValidationError):
            self.ctpa(result_available_at=None)

    def test_not_performed_has_no_value(self):
        with self.assertRaises(L.LabValidationError):
            L.LabObservation.from_dict({"test_code": "D-dimer", "state": "NOT_PERFORMED", "value": 0.3})
        o = L.LabObservation.from_dict({"test_code": "D-dimer", "state": "NOT_RECORDED"})
        self.assertEqual(L.as_of(o, "2026-11-20T12:00:00Z").state, "NOT_RECORDED")

    def test_unknown_field_rejected(self):
        with self.assertRaises(L.LabValidationError):
            L.LabObservation.from_dict({"test_code": "BNP", "state": "NOT_RECORDED", "patient_name": "x"})


if __name__ == "__main__":
    unittest.main()

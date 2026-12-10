"""합성 전용 테스트 — 실데이터·파일 I/O 없음.

실행: cd research_d && PYTHONDONTWRITEBYTECODE=1 ~/ai_env/bin/python -m unittest discover -s tests -t .
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from expert_ext import review_tasks as RT  # noqa: E402
import time_policy as TP  # noqa: E402  (02A, expert_ext 가 경로 추가)

T = datetime(2150, 1, 1, 12, 0, tzinfo=timezone.utc)
VA = {"validator_id": "V01", "data_access_confirmed": True, "confirmed_by_user_at": "2026-11-24T00:00:00+09:00",
      "datasets_authorized": ["SYN"], "involved_in_knowledge_authoring": False, "local_only_environment": True}


def syn(i="S1", **kw):
    return TP.DocumentMeta(i, "ED_TRIAGE", "P1", available_at=T - timedelta(hours=1), is_synthetic=True, **kw)


ALERTS = [{"module": "pe", "level": "REVIEW_RECOMMENDED", "role": "DISCRIMINATING_CUE", "concepts": ["C1"]},
          {"module": "copd", "level": "INFORMATION", "role": "DIAGNOSIS_RECORD", "concepts": ["C2"]},
          {"module": "pe", "level": "DEFERRED", "role": "UNKNOWN", "concepts": []}]


def ans(item, target, value, ann="A", task="c1_x", **kw):
    return {"task_id": task, "annotator_id": ann, "item": item, "target": target, "value": value, **kw}


class TestC1(unittest.TestCase):
    def test_c1_has_no_system_output_or_reference(self):
        task, keys = RT.build_c1_task([(syn(), "Short of breath.")], T, ["pe", "copd"], salt="s", dataset="SYN")
        self.assertEqual(task["phase"], "C1_INDEPENDENT")
        self.assertNotIn("alerts", task)
        self.assertNotIn("source_id", str(task["documents"]))      # 가명 doc_ref 만
        self.assertEqual(keys[0]["source_id"], "S1")

    def test_reference_document_rejected_via_02a(self):
        with self.assertRaises(Exception):
            RT.build_c1_task([(syn(reference_role="INDEX_CTPA"), "x")], T, ["pe"], salt="s", dataset="SYN")

    def test_real_data_needs_extended_access(self):
        real = TP.DocumentMeta("R1", "ED_TRIAGE", "P", available_at=T, is_synthetic=False)
        with self.assertRaises(RT.ReviewError):
            RT.build_c1_task([(real, "x")], T, ["pe"], salt="s", dataset="SYN", validator_access={**VA, "local_only_environment": None})
        with self.assertRaises(RT.ReviewError):
            RT.build_c1_task([(real, "x")], T, ["pe"], salt="s", dataset="OTHER", validator_access=VA)
        with self.assertRaises(RT.ReviewError):
            RT.build_c1_task([(real, "x")], T, ["pe"], salt="s", dataset="SYN",
                             validator_access={**VA, "involved_in_knowledge_authoring": True})
        task, _ = RT.build_c1_task([(real, "x")], T, ["pe"], salt="s", dataset="SYN", validator_access=VA)
        self.assertFalse(task["synthetic"])


class TestC2(unittest.TestCase):
    def setUp(self):
        self.c1, _ = RT.build_c1_task([(syn(), "Short of breath.")], T, ["pe", "copd"], salt="s", dataset="SYN")
        a = ans("c1_review_need", "pe", "REVIEW_NEEDED", task=self.c1["task_id"])
        self.lock = RT.lock_c1([a], T)

    def test_c2_requires_locked_c1(self):
        with self.assertRaises(RT.ReviewError):
            RT.build_c2_task(self.c1, None, ALERTS, [], salt="s")

    def test_c2_rejects_method_identity_and_reference(self):
        with self.assertRaises(RT.ReviewError):
            RT.build_c2_task(self.c1, self.lock, [{**ALERTS[0], "policy": "GROUPED"}], [], salt="s")
        with self.assertRaises(RT.ReviewError):
            RT.build_c2_task(self.c1, self.lock, ALERTS, [{"module": "pe", "pe_label": 0}], salt="s")

    def test_c2_shows_alerts_shuffled_deterministically(self):
        t1 = RT.build_c2_task(self.c1, self.lock, ALERTS, [{"module": "pe", "assessment_status": "UNKNOWN"}], salt="s")
        t2 = RT.build_c2_task(self.c1, self.lock, ALERTS, [{"module": "pe", "assessment_status": "UNKNOWN"}], salt="s")
        self.assertEqual(t1, t2)
        self.assertEqual(sorted(a["alert_ref"] for a in t1["alerts"]), ["a01", "a02", "a03"])
        self.assertEqual(set(t1["items"]), set(RT.C2_ITEMS))


class TestAnswers(unittest.TestCase):
    def test_tp_fp_fields_forbidden(self):
        with self.assertRaises(RT.ReviewError):
            RT.validate_answer(ans("alert_clinical_need", "a01", "NEEDED", false_positive=True))

    def test_rationale_required_for_negative(self):
        with self.assertRaises(RT.ReviewError):
            RT.validate_answer(ans("alert_clinical_need", "a01", "NOT_NEEDED"))
        RT.validate_answer(ans("alert_clinical_need", "a01", "NOT_NEEDED", rationale="as-of 근거로 불필요"))

    def test_redundancy_needs_overlap_target(self):
        with self.assertRaises(RT.ReviewError):
            RT.validate_answer(ans("alert_redundancy", "a02", "REDUNDANT", rationale="same cue"))
        RT.validate_answer(ans("alert_redundancy", "a02", "REDUNDANT", rationale="same cue", overlaps_with=["a01"]))

    def test_bad_value(self):
        with self.assertRaises(RT.ReviewError):
            RT.validate_answer(ans("deferral_appropriateness", "pe", "TRUE_NEGATIVE"))


class TestAgreement(unittest.TestCase):
    def test_kappa_and_post_unblinding_excluded(self):
        recs = []
        vals_a = ["NEEDED", "NEEDED", "NOT_NEEDED", "REASONABLE_OPTIONAL"]
        vals_b = ["NEEDED", "REASONABLE_OPTIONAL", "NOT_NEEDED", "REASONABLE_OPTIONAL"]
        for i, (x, y) in enumerate(zip(vals_a, vals_b)):
            recs.append(ans("alert_clinical_need", f"a{i}", x, ann="A", task="c2_x", rationale="r"))
            recs.append(ans("alert_clinical_need", f"a{i}", y, ann="B", task="c2_x", rationale="r"))
        # 참조 공개 후 수정 — 제외되어야 함
        recs.append(ans("alert_clinical_need", "a1", "NEEDED", ann="B", task="c2_x", revision=2, post_unblinding=True))
        r = RT.agreement(recs, "A", "B", "alert_clinical_need")
        self.assertEqual(r["n_paired"], 4)
        self.assertAlmostEqual(r["percent_agreement"], 0.75)
        self.assertIsNotNone(r["kappa"])


if __name__ == "__main__":
    unittest.main()

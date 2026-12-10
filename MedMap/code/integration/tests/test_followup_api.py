"""TRACK B 후속: 기존 통합 API 의 wire 입력·수신 종류 대조·receipt·증상 6종 상태·질문 수 구분."""
import json
import unittest
import warnings

from helpers import NUMBER, VECTORS, handoff, rec, sym

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration import mm_crypto as C  # noqa: E402
from medmap_integration.app import app  # noqa: E402

CLIENT = TestClient(app)


def setUpModule():
    CLIENT.__enter__()


def tearDownModule():
    CLIENT.__exit__(None, None, None)


def wire_of(case):
    kind, plain = C.open_any(VECTORS["cases"][case]["sealed"], NUMBER)
    return kind, json.loads(plain)


class WireInputTest(unittest.TestCase):
    def test_wire_accepted_same_result_as_full_shape(self):
        kind, wire = wire_of("full_qr")
        a = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": wire, "received_kind": kind}).json()
        b = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": VECTORS["cases"]["full_qr"]["handoff"]}).json()
        self.assertEqual(a["session"], b["session"])
        self.assertEqual(a["receipt"]["content_digest"], VECTORS["cases"]["full_qr"]["handoff"]["contentDigest"])
        self.assertEqual(a["receipt"]["expiry_rule"], "NONE_IN_MM2_SPEC")

    def test_received_kind_mismatch(self):
        kind, wire = wire_of("full_qr")
        r = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": wire, "received_kind": "handoff_file"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("transport.mismatch", r.text)

    def test_wire_digest_tampered(self):
        kind, wire = wire_of("full_qr")
        wire["d"] = "0" * 64
        r = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": wire, "received_kind": kind})
        self.assertIn("MM2_INVALID:digest", r.text)

    def test_wire_newer_version(self):
        r = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": {"f": "mmh", "v": 3}})
        self.assertIn("MM2_INVALID:version.newer", r.text)

    def test_number_field_not_accepted(self):
        kind, wire = wire_of("full_qr")
        r = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": wire, "number": NUMBER})
        self.assertEqual(r.status_code, 422)            # extra=forbid: 번호 필드 자체를 받지 않음
        self.assertNotIn(NUMBER, r.text)

    def test_bad_received_kind_value(self):
        kind, wire = wire_of("full_qr")
        self.assertEqual(CLIENT.post("/v1/integration/mm2/convert",
                                     json={"handoff": wire, "received_kind": "summary_v1"}).status_code, 422)


class SixStatusTest(unittest.TestCase):
    def test_each_status(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [
            sym("호흡곤란", "present"), sym("발열", "absent"), sym("흉통", "absent"), sym("기침", "uncertain"),
            sym("딸꾹질", "present"), sym("야간 호흡곤란", "present"), sym("객혈", "present"), sym("객혈", "absent"),
            sym("미지의증상", "absent")], history=["만성 폐쇄성 폐질환", "고혈압"])])
        conv = CLIENT.post("/v1/integration/mm2/convert", json={"handoff": h}).json()
        rep = {e["name"]: e for e in conv["symptom_report"]}
        self.assertEqual((rep["호흡곤란"]["mapping_status"], rep["호흡곤란"]["used_by_model"]), ("MAPPED", True))
        self.assertEqual((rep["발열"]["mapping_status"], rep["발열"]["used_by_model"]), ("EXPLICIT_NEGATIVE", True))
        self.assertEqual((rep["흉통"]["mapping_status"], rep["흉통"]["used_by_model"]), ("EXPLICIT_NEGATIVE", False))
        self.assertEqual(rep["흉통"]["reason"], "NEGATIVE_MANY_TO_ONE")
        self.assertEqual((rep["기침"]["mapping_status"], rep["기침"]["model_input"]), ("UNCERTAIN", "UNKNOWN"))
        self.assertFalse(rep["기침"]["used_by_model"])
        self.assertEqual(rep["딸꾹질"]["mapping_status"], "MODEL_UNSUPPORTED")
        self.assertEqual(rep["야간 호흡곤란"]["mapping_status"], "SYNONYM_MAPPABLE")
        self.assertEqual(rep["야간 호흡곤란"]["candidates"], ["E_66", "E_67"])
        self.assertEqual(rep["객혈"]["mapping_status"], "FORMAT_ERROR")         # 같은 기록 안 있음·없음 동시
        # 미지원 증상은 '없음'이어도 음성으로 바뀌지 않는다(원본 보존, 세션에 없음)
        self.assertEqual((rep["미지의증상"]["mapping_status"], rep["미지의증상"]["reported_status"]), ("MODEL_UNSUPPORTED", "absent"))
        self.assertNotIn("E_45", conv["session"]["patient_state"]["asked_question_ids"])
        hist = {h["name"]: h for h in conv["history_report"]}
        self.assertEqual((hist["만성 폐쇄성 폐질환"]["mapping_status"], hist["만성 폐쇄성 폐질환"]["used_by_model"]), ("MAPPED", True))
        self.assertEqual((hist["고혈압"]["mapping_status"], hist["고혈압"]["used_by_model"]), ("MODEL_UNSUPPORTED", False))


class QuestionAccountingTest(unittest.TestCase):
    def test_imported_observations_separated_from_engine_questions(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym(n, "present") for n in ("기침", "발열", "호흡곤란", "객혈", "부종", "식은땀")])])
        out = CLIENT.post("/v1/integration/doctor/view-from-mm2",
                          json={"handoff": h, "working_diagnosis": {"state": "SKIPPED"}}).json()
        qa = out["question_accounting"]
        self.assertEqual(qa["engine_questions_asked"], 0)
        self.assertEqual(qa["imported_observations"], 6)
        self.assertEqual(qa["product_questions_used"], 3)          # 제품 값은 바꾸지 않음
        self.assertEqual(qa["raw_status"], "BUDGET_REACHED")
        self.assertEqual(qa["display_status"], "IMPORTED_OBSERVATIONS_FILL_BUDGET")

    def test_locked_has_no_accounting(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])])
        out = CLIENT.post("/v1/integration/doctor/view-from-mm2", json={"handoff": h, "working_diagnosis": {"state": "PENDING"}}).json()
        self.assertIsNone(out["question_accounting"])

    def test_engine_question_counted_after_doctor_answer(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym(n, "present") for n in ("기침", "발열", "호흡곤란")])])
        out = CLIENT.post("/v1/integration/doctor/view-from-mm2",
                          json={"handoff": h, "working_diagnosis": {"state": "SKIPPED"}}).json()
        self.assertEqual(out["doctor_view"]["next_information"]["status"], "QUESTION")
        q = out["doctor_view"]["next_information"]["question"]
        kind = "UNKNOWN"
        r = CLIENT.post("/v1/doctor/answer", json={"session": out["doctor_view"]["session"], "working_diagnosis": {"state": "SKIPPED"},
                                                  "submission": {"question_id": q["question_id"], "answer": {"kind": kind, "value": None}}})
        self.assertEqual(r.status_code, 200, r.text)
        from medmap_integration.api_integration import question_accounting
        imported = [m["evidence_id"] for m in out["conversion"]["mapped"]]
        qa = question_accounting(r.json()["session"], imported, r.json()["next_information"])
        self.assertEqual((qa["engine_questions_asked"], qa["imported_observations"]), (1, 3))


if __name__ == "__main__":
    unittest.main()

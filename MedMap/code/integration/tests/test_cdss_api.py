"""BASE-08·09 연구용 CDSS endpoint 시험 — 실제 TRACK A 엔진 실행(가상 출력 없음). 합성 입력만.
BASE-09: 결과 가용 시각 없는 검사는 채취 시각으로 대체하지 않음 → 기존 입력에 가용 시각 추가(수정 전 시험은 대체 동작에 의존했음)."""
import os
import unittest
import warnings

warnings.filterwarnings("ignore")
os.environ["MEDMAP_RESEARCH_CDSS"] = "1"
from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration.app import app  # noqa: E402

CLIENT = TestClient(app)
LABS = [{"test": "SCR", "value": 1.0, "unit": "mg/dL", "collected_at": "2150-03-09T04:00:00+00:00", "available_at": "2150-03-09T05:00:00+00:00"},
        {"test": "SCR", "value": 1.6, "unit": "mg/dL", "collected_at": "2150-03-10T07:00:00+00:00", "available_at": "2150-03-10T07:40:00+00:00"}]


def body(**kw):
    b = {"patient_id": "p1", "as_of": "2150-03-10T10:00:00+00:00", "demographics": {"age": 70, "sex": "M"}, "labs": LABS,
         "working_diagnoses": [{"label": "급성 신손상", "entered_at": "2150-03-10T09:00:00+00:00"}]}
    b.update(kw)
    return b


class CdssApi(unittest.TestCase):
    def test_support(self):
        r = CLIENT.get("/v1/integration/cdss/support")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["research_only"])
        self.assertIn("MM:AKI", r.json()["support"])

    def test_review_runs_engine(self):
        r = CLIENT.post("/v1/integration/cdss/review", json=body())
        self.assertEqual(r.status_code, 200, r.text[:300])
        j = r.json()
        b = j["reviews"][0]
        self.assertEqual(b["existence"]["status"], "CRITERIA_MET")
        self.assertTrue(b["supporting"][0]["source_input"])
        self.assertIn("top", j["next_information"])

    def test_reassessment_diff(self):
        prev = body(labs=LABS[1:], as_of="2150-03-10T08:00:00+00:00")
        r = CLIENT.post("/v1/integration/cdss/review", json=body(previous=prev))
        self.assertTrue(r.json()["changes_from_previous"]["changes"])

    def test_extra_field_and_bad_time(self):
        self.assertEqual(CLIENT.post("/v1/integration/cdss/review", json=body(unknown=1)).status_code, 422)
        r = CLIENT.post("/v1/integration/cdss/review", json=body(as_of="2150-03-10T10:00:00"))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["error"]["code"], "CDSS_INPUT_INVALID")

    def test_patient_mix(self):
        labs = LABS + [{"test": "SCR", "value": 5.0, "unit": "mg/dL", "collected_at": "2150-03-10T08:00:00+00:00", "available_at": "2150-03-10T08:30:00+00:00", "patient_id": "other"}]
        self.assertEqual(CLIENT.post("/v1/integration/cdss/review", json=body(labs=labs)).json()["status"], "BLOCKED_PATIENT_MIX")

    def test_lab_without_available_at_not_backfilled(self):
        labs = [LABS[0], {k: v for k, v in LABS[1].items() if k != "available_at"}]
        j = CLIENT.post("/v1/integration/cdss/review", json=body(labs=labs)).json()
        self.assertTrue(any(d["reason"].startswith("AVAILABLE_AT_MISSING") for d in j["input_dropped"]))
        self.assertNotEqual(j["reviews"][0]["existence"]["status"], "CRITERIA_MET")

    def test_b09_support_lists_new_diseases(self):
        j = CLIENT.get("/v1/integration/cdss/support").json()
        for c in ("MM:PE", "MM:COPD_EXACERBATION", "MM:T2D", "MM:HEART_FAILURE", "MM:PNEUMONIA", "MM:MYOCARDIAL_INFARCTION"):
            self.assertIn(c, j["support"])
            self.assertIn(c, j["observations_by_disease"])
        self.assertNotIn("L4", {v["level"] for v in j["support"].values()})

    def test_b09_pe_review_with_observations(self):
        obs = [{"code": "OBS:PE_CLINICAL_PROBABILITY", "value": "LOW", "at": "2150-03-10T08:00:00+00:00"},
               {"code": "OBS:CTPA_RESULT", "value": "NORMAL", "at": "2150-03-10T08:30:00+00:00"}]
        j = CLIENT.post("/v1/integration/cdss/review", json=body(labs=[], observations=obs,
                                                                    working_diagnoses=[{"label": "폐색전증", "entered_at": "2150-03-10T09:00:00+00:00"}])).json()
        b = j["reviews"][0]
        self.assertEqual(b["support_level"], "L3")
        self.assertTrue(b["existence"]["status"].startswith("GUIDELINE_REJECTION"))
        self.assertTrue(b["contradicting"])

    def test_disabled_flag(self):
        os.environ["MEDMAP_RESEARCH_CDSS"] = "0"
        try:
            self.assertEqual(CLIENT.post("/v1/integration/cdss/review", json=body()).status_code, 404)
        finally:
            os.environ["MEDMAP_RESEARCH_CDSS"] = "1"

    def test_existing_routes_still_respond(self):
        """기존 의사·세션·MM2 경로가 그대로 응답(404 아님 — 빈 요청이라 422 등 검사 오류가 정상). 라우트 목록 대신 실제 요청으로 확인."""
        for p in ("/v1/doctor/view", "/v1/doctor/diagnoses", "/v1/doctor/answer", "/v1/integration/mm2/convert", "/v1/session/start"):
            self.assertNotEqual(CLIENT.post(p, json={}).status_code, 404, p)
        self.assertEqual(CLIENT.get("/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()

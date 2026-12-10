"""방문별 진료 기록 저장: 승인 필수·중복 방지·덮어쓰기 없음(판 추가)·방문 분리·환자 경로에서 의사 내부 기록 제외·합성 환자만."""
import os
import tempfile
import unittest
import warnings

import helpers  # noqa: F401  (경로 설정)

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration.app import app  # noqa: E402

CLIENT = TestClient(app)
TMP = tempfile.TemporaryDirectory()
V1 = {"visit_no": 1, "date": "2026-12-06", "kind": "FIRST"}
V2 = {"visit_no": 2, "date": "2026-12-13", "kind": "REVISIT"}


def setUpModule():
    os.environ["MEDMAP_VISIT_STORE"] = TMP.name


def tearDownModule():
    os.environ.pop("MEDMAP_VISIT_STORE", None)
    TMP.cleanup()


def post(pid, vid, kind, content, visit=V1, by="의사"):
    return CLIENT.post(f"/v1/integration/visits/{pid}/{vid}/records", json={"record_kind": kind, "visit": visit, "content": content, "approved_by": by})


class VisitStoreTest(unittest.TestCase):
    def test_patient_record_needs_approval(self):
        r = post("SYN-0901", "V-20261206-a", "PATIENT", {"x": 1}, by=None)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["error"]["code"], "APPROVAL_REQUIRED")
        self.assertEqual(CLIENT.get("/v1/integration/visits/SYN-0901").json()["visits"], [])

    def test_duplicate_not_saved_and_edit_appends_version(self):
        a = post("SYN-0902", "V-20261206-a", "PATIENT", {"symptoms": ["가슴 통증"]}).json()
        b = post("SYN-0902", "V-20261206-a", "PATIENT", {"symptoms": ["가슴 통증"]}).json()
        c = post("SYN-0902", "V-20261206-a", "PATIENT", {"symptoms": ["가슴 통증", "숨참"]}).json()
        self.assertEqual((a["status"], a["version"]), ("SAVED", 1))
        self.assertEqual((b["status"], b["version"]), ("DUPLICATE", 1))
        self.assertEqual((c["status"], c["version"]), ("SAVED", 2))
        hist = CLIENT.get("/v1/integration/visits/SYN-0902/V-20261206-a/history").json()["versions"]
        self.assertEqual([v["content"]["symptoms"] for v in hist], [["가슴 통증"], ["가슴 통증", "숨참"]])

    def test_visits_separate_and_patient_route_hides_doctor_record(self):
        post("SYN-0903", "V-20261206-a", "PATIENT", {"n": 1})
        post("SYN-0903", "V-20261206-a", "DOCTOR", {"internal": "판단 근거"})
        post("SYN-0903", "V-20261213-b", "PATIENT", {"n": 2}, visit=V2)
        doc = CLIENT.get("/v1/integration/visits/SYN-0903").json()["visits"]
        self.assertEqual([v["visit_no"] for v in doc], [1, 2])
        self.assertEqual(doc[0]["doctor"]["content"], {"internal": "판단 근거"})
        pat = CLIENT.get("/v1/integration/patient-app/SYN-0903/records").json()["records"]
        self.assertEqual([v["visit_no"] for v in pat], [2, 1])
        self.assertNotIn("doctor", pat[0])
        self.assertNotIn("판단 근거", str(pat))

    def test_visit_meta_conflict_and_synthetic_only(self):
        post("SYN-0904", "V-20261206-a", "PATIENT", {"n": 1})
        self.assertEqual(post("SYN-0904", "V-20261206-a", "PATIENT", {"n": 2}, visit=V2).status_code, 409)
        self.assertEqual(post("P-12345", "V-20261206-a", "PATIENT", {"n": 1}).status_code, 422)
        self.assertIn(CLIENT.get("/v1/integration/visits/..%2Fetc").status_code, (404, 422))


if __name__ == "__main__":
    unittest.main()

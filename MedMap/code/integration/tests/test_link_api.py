"""환자 앱 연결: 1회용 코드·토큰으로만 환자 결정, 진료 전 MM2 재검사, 중복 무시, 다른 환자 혼입 차단, 승인 기록만 조회, 재시작 후 유지(파일)."""
import os
import tempfile
import unittest
import warnings

from helpers import VECTORS

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration.app import app  # noqa: E402

C = TestClient(app)
TMP = tempfile.TemporaryDirectory()
H = lambda t: {"X-MedMap-Link": t}  # noqa: E731
HANDOFF = VECTORS["cases"]["full_qr"]["handoff"]


def setUpModule():
    os.environ["MEDMAP_VISIT_STORE"] = TMP.name


def tearDownModule():
    os.environ.pop("MEDMAP_VISIT_STORE", None)
    TMP.cleanup()


def pair(pid):
    code = C.post(f"/v1/integration/link/{pid}/code").json()["code"]
    return C.post("/v1/integration/patient-link/claim", json={"code": code}).json()["token"]


class LinkTest(unittest.TestCase):
    def test_code_once_and_token_binds_patient(self):
        code = C.post("/v1/integration/link/SYN-0701/code").json()["code"]
        t = C.post("/v1/integration/patient-link/claim", json={"code": code}).json()
        self.assertEqual(t["patient_id"], "SYN-0701")
        self.assertEqual(C.post("/v1/integration/patient-link/claim", json={"code": code}).status_code, 404)
        self.assertEqual(C.get("/v1/integration/patient-link/me").status_code, 401)
        self.assertEqual(C.get("/v1/integration/patient-link/me", headers=H("bad" * 10)).status_code, 401)
        self.assertEqual(C.get("/v1/integration/patient-link/me", headers=H(t["token"])).json()["patient_id"], "SYN-0701")

    def test_previsit_checked_dedup_and_visible_to_doctor(self):
        tok = pair("SYN-0702")
        C.put("/v1/integration/link/SYN-0702/visit", json={"visit_id": "V-20261206-a"})
        r = C.post("/v1/integration/patient-link/previsit", json={"message_id": "m-000001", "handoff": HANDOFF}, headers=H(tok)).json()
        self.assertEqual((r["status"], r["visit_id"]), ("RECEIVED", "V-20261206-a"))
        self.assertEqual(C.post("/v1/integration/patient-link/previsit", json={"message_id": "m-000001", "handoff": HANDOFF}, headers=H(tok)).json()["status"], "DUPLICATE")
        broken = {**HANDOFF, "contentDigest": "0" * 64}
        self.assertEqual(C.post("/v1/integration/patient-link/previsit", json={"message_id": "m-000002", "handoff": broken}, headers=H(tok)).status_code, 422)
        got = C.get("/v1/integration/link/SYN-0702/previsit").json()
        self.assertEqual(got["count"], 1)
        self.assertEqual(got["latest"]["handoff"]["handoffId"], HANDOFF["handoffId"])
        self.assertEqual(C.get("/v1/integration/link/SYN-0799/previsit").json()["count"], 0)

    def test_inbox_and_records_only_own_patient(self):
        a, b = pair("SYN-0703"), pair("SYN-0704")
        C.post("/v1/integration/relay/SYN-0703/to-patient", json={"visit_id": "V-20261206-a", "kind": "TEST_EXPLAIN", "payload": {"test": "ctpa"}})
        self.assertEqual(len(C.get("/v1/integration/patient-link/inbox", headers=H(a)).json()["messages"]), 1)
        self.assertEqual(C.get("/v1/integration/patient-link/inbox", headers=H(b)).json()["messages"], [])
        C.post("/v1/integration/visits/SYN-0703/V-20261206-a/records", json={"record_kind": "PATIENT", "visit": {"visit_no": 1, "date": "2026-12-06", "kind": "FIRST"}, "content": {"x": 1}, "approved_by": "의사"})
        C.post("/v1/integration/visits/SYN-0703/V-20261206-a/records", json={"record_kind": "DOCTOR", "visit": {"visit_no": 1, "date": "2026-12-06", "kind": "FIRST"}, "content": {"internal": 1}, "approved_by": "의사"})
        ra = C.get("/v1/integration/patient-link/records", headers=H(a)).json()["records"]
        self.assertEqual([r["content"] for r in ra], [{"x": 1}])
        self.assertEqual(C.get("/v1/integration/patient-link/records", headers=H(b)).json()["records"], [])

    def test_reply_dedup_and_followup_patient_check(self):
        tok = pair("SYN-0705")
        m = C.post("/v1/integration/relay/SYN-0705/to-patient", json={"visit_id": "V-20261206-a", "kind": "TEST_EXPLAIN", "payload": {}}).json()
        body = {"message_id": "r-000001", "visit_id": "V-20261206-a", "kind": "DECISION", "reply_to": m["id"], "payload": {"decision": "ACCEPT"}}
        self.assertEqual(C.post("/v1/integration/patient-link/reply", json=body, headers=H(tok)).json()["status"], "RECEIVED_BY_SERVER")
        self.assertEqual(C.post("/v1/integration/patient-link/reply", json=body, headers=H(tok)).json()["status"], "DUPLICATE")
        self.assertEqual(C.post("/v1/integration/patient-link/followup", json={"message_id": "f-000001", "bundle": {"patient_id": "SYN-0001"}}, headers=H(tok)).status_code, 409)
        self.assertEqual(C.post("/v1/integration/patient-link/followup", json={"message_id": "f-000002", "bundle": {"patient_id": "SYN-0705", "days": []}}, headers=H(tok)).json()["status"], "RECEIVED")
        self.assertEqual(C.get("/v1/integration/link/SYN-0705/followup").json()["latest"]["bundle"]["provenance"], "patient_self_report")


if __name__ == "__main__":
    unittest.main()

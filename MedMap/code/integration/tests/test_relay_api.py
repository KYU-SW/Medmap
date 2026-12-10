"""의사 ↔ 환자 중계: 수신 확인(delivered_at), 다른 방문·다른 환자 응답 거부, 의사 쪽은 방문별로만, 합성 환자만."""
import os
import tempfile
import unittest
import warnings

import helpers  # noqa: F401

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration.app import app  # noqa: E402

C = TestClient(app)
V1, V2 = "V-20261206-a", "V-20261207-b"
TMP = tempfile.TemporaryDirectory()


def setUpModule():
    # V9: 중계가 SQLite 에 영구 저장되므로 시험마다 빈 임시 저장소(실행 기본 저장소에 시험 메시지를 남기지 않게)
    os.environ["MEDMAP_VISIT_STORE"] = TMP.name


def tearDownModule():
    os.environ.pop("MEDMAP_VISIT_STORE", None)
    TMP.cleanup()


class RelayTest(unittest.TestCase):
    def test_delivery_confirmed_only_after_patient_fetch(self):
        r = C.post("/v1/integration/relay/SYN-0801/to-patient", json={"visit_id": V1, "kind": "TEST_EXPLAIN", "payload": {"test": "ctpa"}}).json()
        self.assertEqual(C.get(f"/v1/integration/relay/SYN-0801/to-patient/{r['id']}").json()["status"], "QUEUED")
        got = C.get("/v1/integration/relay/SYN-0801/to-patient?after=0").json()["messages"]
        self.assertEqual([m["payload"]["test"] for m in got], ["ctpa"])
        self.assertEqual(C.get(f"/v1/integration/relay/SYN-0801/to-patient/{r['id']}").json()["status"], "DELIVERED")

    def test_reply_must_match_patient_and_visit(self):
        r = C.post("/v1/integration/relay/SYN-0802/to-patient", json={"visit_id": V1, "kind": "TEST_EXPLAIN", "payload": {"test": "ctpa"}}).json()
        ok = C.post("/v1/integration/relay/SYN-0802/to-doctor", json={"visit_id": V1, "kind": "SYMPTOM_CHECK", "reply_to": r["id"], "payload": {"items": ["숨참"]}})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(C.post("/v1/integration/relay/SYN-0802/to-doctor", json={"visit_id": V2, "kind": "DECISION", "reply_to": r["id"], "payload": {}}).status_code, 409)
        self.assertEqual(C.post("/v1/integration/relay/SYN-0803/to-doctor", json={"visit_id": V1, "kind": "DECISION", "reply_to": r["id"], "payload": {}}).status_code, 409)
        mine = C.get(f"/v1/integration/relay/SYN-0802/to-doctor?visit_id={V1}").json()["messages"]
        other_visit = C.get(f"/v1/integration/relay/SYN-0802/to-doctor?visit_id={V2}").json()["messages"]
        self.assertEqual((len(mine), len(other_visit)), (1, 0))
        self.assertEqual(C.get("/v1/integration/relay/SYN-0803/to-patient").json()["messages"], [])

    def test_epoch_present_for_restart_resync(self):
        a = C.get("/v1/integration/relay/SYN-0806/to-patient").json()
        b = C.get("/v1/integration/relay/SYN-0806/to-doctor?visit_id=V-20261206-a").json()
        self.assertTrue(a["epoch"] and a["epoch"] == b["epoch"])

    def test_synthetic_only(self):
        self.assertEqual(C.post("/v1/integration/relay/P-1/to-patient", json={"visit_id": V1, "kind": "TEST_EXPLAIN", "payload": {}}).status_code, 422)


if __name__ == "__main__":
    unittest.main()

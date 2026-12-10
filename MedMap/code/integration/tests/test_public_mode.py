"""공개 저장소판(UMLS 지식 DB 없음) 종단 시험: 판단 검증 화면(#/verify)은 공개 코어로, 진단 검토(상담·의사 화면)는 연구 엔진으로 동작한다.

88회차 결함 재발 방지: 공개 코어(demo/medmap_demo)와 연구 코드의 옛 시연 패키지(medmap_final_demo/medmap_demo)가 같은 이름이라,
판단 검증을 먼저 부르면 진단 검토가 ModuleNotFoundError(medmap_demo.events)로 실패했다. 순서를 바꿔 불러도 둘 다 동작해야 한다."""
from __future__ import annotations

import os
import unittest
import warnings

os.environ["MEDMAP_RESEARCH_CDSS"] = "1"
os.environ["MEDMAP_RESEARCH_JV"] = "1"
os.environ["MEDMAP_JV_MODE"] = "public"
warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration.app import app  # noqa: E402

REVIEW = {"patient_id": "SYN-0412", "as_of": "2026-12-06T00:02:27+00:00", "demographics": {"age": 68, "sex": "M"},
          "observations": [{"code": "MM:CC_CHEST_PAIN", "status": "PRESENT", "at": "2026-12-04T23:00:00+00:00"},
                           {"code": "MM:HX_VTE", "status": "PRESENT", "at": "2026-12-06T00:00:46+00:00"},
                           {"code": "OBS:PE_CLINICAL_PROBABILITY", "status": "PRESENT", "value": "INTERMEDIATE", "at": "2026-12-06T00:00:59+00:00"},
                           {"code": "OBS:CTPA_RESULT", "status": "PRESENT", "value": "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", "at": "2026-12-06T00:00:59+00:00"}],
          "working_diagnoses": [{"label": "폐색전증", "entered_at": "2026-12-06T00:02:20+00:00"}]}
PNA = "기침 가래 심해지고 열 삼십팔 점 오 도, 흉부 X-ray에서 우하엽 침윤 보여서 폐렴으로 보고 치료하겠습니다"


class PublicModeTest(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(app)

    def test_verify_then_review_both_work(self):
        r = self.c.post("/v1/integration/jv/verify_utterance", json={"text": PNA})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "PUBLIC_CORE")
        self.assertEqual(r.json()["public_review"]["criteria"]["state"], "MET")
        r2 = self.c.post("/v1/integration/cdss/review", json=REVIEW)
        self.assertEqual(r2.status_code, 200, r2.text[:200])

    def test_public_safety_warning(self):
        r = self.c.post("/v1/integration/jv/verify_utterance", json={"text": "임상 확률 높은데 디다이머 음성이라 폐색전증 배제하려고 합니다"})
        self.assertTrue(r.json()["public_review"]["safety"], "ESC III A: 높은 임상 확률에서 D-dimer 음성 배제 경고")

    def test_no_judgment(self):
        self.assertEqual(self.c.post("/v1/integration/jv/verify_utterance", json={"text": "기침하고 열이 나요"}).json()["status"], "NO_JUDGMENT_IN_UTTERANCE")


if __name__ == "__main__":
    unittest.main()

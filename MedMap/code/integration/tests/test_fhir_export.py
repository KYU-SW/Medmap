"""의사 승인 환자 기록 → HL7 FHIR R4 Bundle. HL7 공식 JSON 스키마(fixtures/fhir_r4_schema.json.zip, HL7 FHIR R4 4.0.1)로 전체 검사."""
import json
import os
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

import helpers  # noqa: F401  (경로 설정)

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration import fhir_export  # noqa: E402
from medmap_integration.app import app  # noqa: E402

C = TestClient(app)
TMP = tempfile.TemporaryDirectory()
SCHEMA_ZIP = Path(__file__).resolve().parent / "fixtures" / "fhir_r4_schema.json.zip"

RECORD = {   # 상담 화면 buildPatientRecord 형식(합성)
    "schema": "medmap-patient-visit-record/v1",
    "patient": {"id": "SYN-0412", "name": "김○○"},
    "visit": {"visit_id": "V-20261206-a", "visit_no": 1, "date": "2026-12-06", "kind": "FIRST"},
    "known": [{"name": "COPD", "plain": "숨길과 폐에 오래 이상이 생기는 폐 질환"}],
    "symptoms": [{"name": "숨참", "detail": "평소부터 있던 증상"}, {"name": "가슴 통증", "detail": "사흘 전부터"}, {"name": "종아리 당김", "detail": ""}],
    "confirmed": [{"name": "폐색전증", "plain": "폐 혈관이 혈전으로 막히는 병"}],
    "unconfirmed": [{"name": "지역사회 획득 폐렴", "plain": None, "stage": "의심"}],
    "ruled_out": [{"name": "COPD 급성 악화", "plain": None}],
    "tests": [{"title": "가슴 CT 혈관조영 검사", "result": "폐 혈관에서 혈전이 보였습니다"}, {"title": "피검사", "result": None}],
    "care_plan": {"guidelines": [{"id": "g1", "type": "MED", "plain": "(가상) 항응고제 A 1정, 하루 2번"}]},
}


def setUpModule():
    os.environ["MEDMAP_VISIT_STORE"] = TMP.name


def tearDownModule():
    os.environ.pop("MEDMAP_VISIT_STORE", None)
    TMP.cleanup()


def _validator():
    import jsonschema
    with zipfile.ZipFile(SCHEMA_ZIP) as z:
        schema = json.loads(z.read("fhir.schema.json"))
    return jsonschema.Draft6Validator(schema)


class FhirExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.V = _validator()

    def assertValid(self, b):
        errs = sorted(self.V.iter_errors(b), key=lambda e: list(e.path))
        self.assertEqual([f"{list(e.path)}: {e.message[:120]}" for e in errs[:5]], [])

    def test_bundle_valid_against_official_r4_schema(self):
        self.assertValid(fhir_export.bundle(RECORD, "담당 의사", "2026-12-06T10:00:00+09:00"))

    def test_content_mapping(self):
        b = fhir_export.bundle(RECORD)
        by = {}
        for e in b["entry"]:
            by.setdefault(e["resource"]["resourceType"], []).append(e["resource"])
        self.assertEqual(len(by["Patient"]), 1)
        conds = {c["code"]["text"]: c for c in by["Condition"]}
        self.assertEqual(conds["폐색전증"]["code"]["coding"][0]["code"], "I26.9")
        self.assertEqual(conds["폐색전증"]["verificationStatus"]["coding"][0]["code"], "confirmed")
        self.assertEqual(conds["지역사회 획득 폐렴"]["verificationStatus"]["coding"][0]["code"], "provisional")
        self.assertNotIn("clinicalStatus", conds["COPD 급성 악화"])   # 배제(refuted)는 clinicalStatus 없음(FHIR con-5)
        self.assertEqual(conds["COPD"]["category"][0]["coding"][0]["code"], "problem-list-item")
        obs = {o["code"]["text"]: o for o in by["Observation"]}
        self.assertEqual(obs["숨참"]["code"]["coding"][0], {"system": fhir_export.HPO_SYSTEM, "code": "HP:0002094"})   # 통합 어휘 → HPO
        self.assertNotIn("coding", obs["종아리 당김"]["code"])   # HPO 코드 없으면 글자만(지어내지 않음)
        self.assertEqual(obs["가슴 CT 혈관조영 검사"]["valueString"], "폐 혈관에서 혈전이 보였습니다")
        self.assertNotIn("피검사", obs)   # 결과 없는 검사는 내보내지 않음
        self.assertEqual(by["CarePlan"][0]["activity"][0]["detail"]["description"], "(가상) 항응고제 A 1정, 하루 2번")
        refs = {e["fullUrl"] for e in b["entry"]}
        for r in by["Observation"] + by["Condition"]:
            self.assertIn(r["subject"]["reference"], refs)   # 모든 참조가 Bundle 안에서 풀림

    def test_validator_rejects_broken_bundles(self):
        """검증기 자체 확인: 공식 스키마가 틀린 번들을 실제로 거부하는지(통과만 보고 믿지 않기).
        공식 스키마는 Reference·CodeableConcept 를 객체로 강제하지 않으므로(문자열도 통과) 참조·코드 형식은 test_content_mapping 이 따로 확인한다."""
        import copy
        b = fhir_export.bundle(RECORD)
        bad = []
        m = copy.deepcopy(b); m["type"] = "bag"; bad.append(m)
        m = copy.deepcopy(b); m["entry"][1]["resource"]["status"] = "done"; bad.append(m)
        m = copy.deepcopy(b); m["entry"][0]["resource"]["unknownField"] = 1; bad.append(m)
        m = copy.deepcopy(b); del m["entry"][2]["resource"]["subject"]; bad.append(m)          # 필수 항목 빠짐
        m = copy.deepcopy(b); m["entry"][4]["resource"]["valueBoolean"] = "yes"; bad.append(m)  # 자료형 틀림
        for x in bad:
            self.assertTrue(list(self.V.iter_errors(x)))

    def test_deterministic_ids(self):
        self.assertEqual(fhir_export.bundle(RECORD), fhir_export.bundle(RECORD))

    def test_api_exports_latest_approved_record(self):
        url = "/v1/integration/visits/SYN-0412/V-20261206-a"
        self.assertEqual(C.get(url + "/fhir").status_code, 404)
        r = C.post(url + "/records", json={"record_kind": "PATIENT", "visit": {"visit_no": 1, "date": "2026-12-06", "kind": "FIRST"}, "content": RECORD, "approved_by": "담당 의사"})
        self.assertEqual(r.status_code, 200)
        r = C.get(url + "/fhir")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["content-type"].startswith("application/fhir+json"))
        self.assertValid(r.json())
        self.assertEqual(C.get("/v1/integration/visits/REAL-1/V-20261206-a/fhir").status_code, 422)   # 합성 환자만


if __name__ == "__main__":
    unittest.main()

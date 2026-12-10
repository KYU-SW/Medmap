"""TRACK B-3 통합 시나리오 1~12: 환자 앱 MM2 → (Python 복호화·검사) → 변환 → 제품 세션 → 제품 의사 화면/8자리 인계.

실행: cd <worktree> && ~/ai_env/bin/python -m unittest discover -s integration/tests -t integration/tests
합성 자료만 쓴다. 실기기 QR 촬영은 여기서 검증하지 않는다(DEMO.md 의 수동 절차).
"""
import io
import json
import logging
import unittest
import warnings

from helpers import NUMBER, VECTORS, evidence_ids, handoff, rec, sym

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap import api_handoff  # noqa: E402
from medmap.handoff_codes import HandoffInvalid, HandoffStore  # noqa: E402
from medmap_integration import mm_crypto as C  # noqa: E402
from medmap_integration import mm2_schema as S  # noqa: E402
from medmap_integration.app import app  # noqa: E402
from medmap_integration.mm2_to_session import MM2Converter  # noqa: E402
from medmap_integration.receiver import HandoffReceiver, freshness  # noqa: E402

CLIENT = TestClient(app)
PENDING = {"state": "PENDING"}
WD_PE = {"state": "ENTERED", "value": {"kind": "CATALOG", "code": "Pulmonary embolism"}}


def setUpModule():
    CLIENT.__enter__()


def tearDownModule():
    CLIENT.__exit__(None, None, None)


def view(h, wd=PENDING, **kw):
    return CLIENT.post("/v1/integration/doctor/view-from-mm2", json={"handoff": h, "working_diagnosis": wd, **kw})


def convert(h, **kw):
    return CLIENT.post("/v1/integration/mm2/convert", json={"handoff": h, **kw})


def mapped(conv):
    return {m["evidence_id"]: m["status"] for m in conv["mapped"]}


class S01NormalHandoff(unittest.TestCase):
    """1. 정상 인계: 팀 TS 가 봉인한 MM2 QR → Python 이 열고 → 의사 화면(blind → 가설 입력 후 후보)."""

    def setUp(self):
        kind, plain = C.open_any(VECTORS["cases"]["full_qr"]["sealed"], NUMBER)
        self.h = S.open_wire_json(plain, kind)

    def test_blind_then_candidates(self):
        r = view(self.h)
        self.assertEqual(r.status_code, 200, r.text)
        dv = r.json()["doctor_view"]
        self.assertEqual(dv["schema_version"], "medmap-doctor-view-v1")
        self.assertEqual(dv["independent_assessment"], {"status": "LOCKED"})      # 가설 전 후보 비공개
        self.assertEqual(dv["next_information"], {"status": "LOCKED"})
        r2 = view(self.h, WD_PE)
        dv2 = r2.json()["doctor_view"]
        self.assertEqual(dv2["independent_assessment"]["status"], "AVAILABLE")
        self.assertEqual(len(dv2["independent_assessment"]["candidates"]), 8)
        self.assertEqual(dv2["working_diagnosis"]["value"]["code"], "Pulmonary embolism")  # 가설은 에코만
        self.assertNotIn("probability", json.dumps(dv2))

    def test_also_through_product_8digit_handoff(self):
        """변환 세션 → 제품 /v1/handoff/codes → claim → /v1/doctor/view 가 직접 경로와 같은 후보를 낸다."""
        api_handoff.ENABLED = True
        api_handoff.set_store_for_tests(HandoffStore())
        try:
            session = convert(self.h).json()["session"]
            code = CLIENT.post("/v1/handoff/codes", json={"session": session, "cache": []}).json()["code"]
            claimed = CLIENT.post("/v1/handoff/claim", json={"code": code}).json()
            self.assertEqual(claimed["session"], session)
            via_code = CLIENT.post("/v1/doctor/view", json={"session": claimed["session"], "working_diagnosis": WD_PE}).json()
            direct = view(self.h, WD_PE).json()["doctor_view"]
            self.assertEqual(via_code["independent_assessment"], direct["independent_assessment"])
        finally:
            api_handoff.ENABLED = False
            api_handoff.set_store_for_tests(None)


class S02MultipleSymptoms(unittest.TestCase):
    def test_all_mappable_present_symptoms_enter(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present"), sym("발열", "present"),
                                                         sym("호흡곤란", "present"), sym("객혈", "present")])])
        m = mapped(convert(h).json())
        for eid in ("E_201", "E_91", "E_66", "E_45"):
            self.assertEqual(m[eid], "POSITIVE")


class S03ChronicHistory(unittest.TestCase):
    def test_copd_history_positive_and_unmapped_reported(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("호흡곤란", "present")],
                         history=["만성 폐쇄성 폐질환", "고혈압"], meds=["흡입기"])])
        conv = convert(h).json()
        self.assertEqual(mapped(conv)["E_123"], "POSITIVE")
        self.assertEqual(conv["display_only"]["medical_history_unmapped"], [{"name": "고혈압", "reason": "DDXPlus 질문 없음"}])
        self.assertEqual(conv["display_only"]["medications"], ["흡입기"])
        self.assertEqual(conv["display_only"]["medication_current_use"], "unknown")


class S04NegativeSymptoms(unittest.TestCase):
    def test_negative_only_when_safe(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("호흡곤란", "present"), sym("발열", "absent"),
                                                         sym("흉통", "absent"), sym("창백함", "absent")])])
        conv = convert(h).json()
        m = mapped(conv)
        self.assertEqual(m["E_91"], "NEGATIVE")
        self.assertNotIn("E_53", m)          # "흉통 없음" ≠ "어디에도 통증 없음"
        reasons = {a["name"]: a["reason"] for a in conv["abstained"] if "name" in a}
        self.assertEqual(reasons["흉통"], "NEGATIVE_MANY_TO_ONE")
        self.assertEqual(reasons["창백함"], "NEGATIVE_POLICY_ABSTAIN")

    def test_negative_visible_on_doctor_screen(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("호흡곤란", "present"), sym("발열", "absent")])])
        ps = view(h).json()["doctor_view"]["patient_summary"]
        self.assertIn("E_91", evidence_ids(ps["confirmed_negative"]))


class S05UncertainAndNotMentioned(unittest.TestCase):
    def test_uncertain_is_unknown_and_unmentioned_is_unasked(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("호흡곤란", "present"), sym("기침", "uncertain")])])
        conv = convert(h).json()
        self.assertEqual(mapped(conv)["E_201"], "UNKNOWN")
        asked = conv["session"]["patient_state"]["asked_question_ids"]
        self.assertNotIn("E_91", asked)       # 발열은 언급 안 함 → 세션에 없음(음성 아님)
        ps = view(h).json()["doctor_view"]["patient_summary"]
        self.assertIn("E_201", evidence_ids(ps["unknown"]))
        self.assertNotIn("E_201", evidence_ids(ps["confirmed_negative"]))

    def test_unmapped_symptom_reported_not_dropped_silently(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("호흡곤란", "present"), sym("딸꾹질", "present"),
                                                         sym("야간 호흡곤란", "present")])])
        um = {u["name"]: u["reason"] for u in convert(h).json()["unmapped_symptoms"]}
        self.assertEqual(um["딸꾹질"], "UNMAPPED")
        self.assertEqual(um["야간 호흡곤란"], "CONFLICT")     # 팀 코드 E_67 ↔ 제품 alias E_66


class S06MissingRecords(unittest.TestCase):
    def test_age_missing_blocks_session(self):
        kind, plain = C.open_any(VECTORS["cases"]["noage_qr"]["sealed"], NUMBER)
        h = S.open_wire_json(plain, kind)
        self.assertIn("PROFILE_AGE_MISSING", convert(h).json()["blocked"])
        r = view(h)
        self.assertEqual(r.status_code, 409)
        self.assertIn("MM2_SESSION_BLOCKED", r.text)

    def test_empty_records_rejected(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])])
        h["records"] = []
        self.assertEqual(convert(h).status_code, 400)

    def test_as_of_before_all_records(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])])
        conv = convert(h, as_of="2026-11-19T00:00:00Z").json()
        self.assertIn("NO_RECORDS_AS_OF", conv["blocked"])

    def test_as_of_cuts_later_records(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")]),
                     rec("r2", "2026-11-22T09:00:00Z", [sym("객혈", "present")])])
        m = mapped(convert(h, as_of="2026-11-21T00:00:00Z").json())
        self.assertIn("E_201", m)
        self.assertNotIn("E_45", m)


class S07InvalidCodes(unittest.TestCase):
    def test_wrong_8digit_code(self):
        api_handoff.ENABLED = True
        api_handoff.set_store_for_tests(HandoffStore())
        try:
            r = CLIENT.post("/v1/handoff/claim", json={"code": "00000000"})
            self.assertEqual(r.status_code, 404)
            self.assertEqual(r.json()["error"]["code"] if "error" in r.json() else r.json().get("code"), "HANDOFF_CODE_INVALID")
        finally:
            api_handoff.ENABLED = False
            api_handoff.set_store_for_tests(None)

    def test_tampered_handoff_rejected_with_code_only(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])])
        h["records"][0]["intake"]["symptoms"][0]["name"] = "객혈"
        r = convert(h)
        self.assertEqual(r.status_code, 400)
        self.assertIn("MM2_INVALID:digest", r.text)
        self.assertNotIn("객혈", r.text)


class S08ExpiryAndDuplicate(unittest.TestCase):
    def test_8digit_one_time_and_expiry(self):
        now = [0.0]
        store = HandoffStore(clock=lambda: now[0])
        code = store.create({"session": {}})
        store.claim(code)
        with self.assertRaises(HandoffInvalid):
            store.claim(code)                  # 두 번째 사용 거부
        code2 = store.create({"session": {}})
        now[0] += 15 * 60 + 1
        with self.assertRaises(HandoffInvalid):
            store.claim(code2)                 # 15분 만료

    def test_mm2_duplicate_and_replace(self):
        a = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])], hid="A")
        b = handoff([rec("r9", "2026-11-20T09:00:00Z", [sym("발열", "present")])], hid="B")
        rx = HandoffReceiver()
        self.assertEqual(rx.receive(a), "NEW")
        self.assertEqual(rx.receive(a), "DUPLICATE")
        same_content_new_id = dict(a, handoffId="A2")
        self.assertEqual(rx.receive(same_content_new_id), "DUPLICATE")
        self.assertEqual(rx.receive(b), "REPLACED")

    def test_mm2_has_no_expiry_rule_only_report(self):
        from datetime import datetime, timezone
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])], created="2026-11-21T10:00:00Z")
        f = freshness(h, datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(f["age_s"], 2 * 86400)
        self.assertEqual(f["expiry_rule"], "NONE_IN_MM2_SPEC")
        self.assertTrue(freshness(h, datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc))["created_in_future"])


class S09QrDecodeErrorEndToEnd(unittest.TestCase):
    def test_corrupted_qr_never_reaches_engine(self):
        sealed = VECTORS["cases"]["full_qr"]["sealed"]
        with self.assertRaises(C.MMCryptoError):
            C.open_any(sealed[:-3] + "xyz", NUMBER)

    def test_mm1_is_text_only_not_convertible(self):
        kind, text = C.open_any(C.seal(C.MM1, "기본 정보: 70세 / 남성\n증상: 기침", NUMBER), NUMBER)
        self.assertEqual(kind, "summary_v1")
        with self.assertRaises(S.HandoffSchemaError):
            S.open_wire_json(text, kind)       # 요약 글은 구조화 변환 대상이 아님


class S10DoctorScreenConsistency(unittest.TestCase):
    def test_summary_buckets_equal_conversion(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("호흡곤란", "present"), sym("발열", "absent"),
                                                         sym("기침", "uncertain")], history=["만성 폐쇄성 폐질환"]),
                     rec("r2", "2026-11-21T09:00:00Z", [sym("부종", "present")])],
                    profile={"age": 72, "sex": "female", "smoking": "current"})
        out = view(h).json()
        m = mapped(convert(h).json())
        ps = out["doctor_view"]["patient_summary"]
        self.assertEqual(ps["age"], 72)
        self.assertEqual(ps["sex"], "F")
        self.assertEqual(evidence_ids(ps["confirmed_positive"]), {e for e, s in m.items() if s == "POSITIVE"})
        self.assertEqual(evidence_ids(ps["confirmed_negative"]), {e for e, s in m.items() if s == "NEGATIVE"})
        self.assertEqual(evidence_ids(ps["unknown"]), {e for e, s in m.items() if s == "UNKNOWN"})

    def test_symptom_changed_over_time_uses_latest_and_reports(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("발열", "present")]),
                     rec("r2", "2026-11-22T09:00:00Z", [sym("발열", "absent"), sym("기침", "present")])])
        conv = convert(h).json()
        self.assertEqual(mapped(conv)["E_91"], "NEGATIVE")
        self.assertEqual(conv["conflicts"][0]["kind"], "CHANGED_OVER_TIME")

    def test_no_transcript_or_source_text_in_responses(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present", source_text="ZZ근거ZZ")],
                         transcript="QQ원문QQ")])
        for r in (convert(h), view(h, WD_PE)):
            self.assertNotIn("QQ원문QQ", r.text)
            self.assertNotIn("ZZ근거ZZ", r.text)


class S11EngineInputConversionErrors(unittest.TestCase):
    def conv(self, symptom_map, h):
        from medmap.evidence import EvidenceCatalog
        c = MM2Converter(EvidenceCatalog(), symptom_map={"symptoms": symptom_map})
        return c.convert(h)

    def test_excluded_or_nonbinary_targets_abstain(self):
        bad = {"가짜1": {"evidence_id": "E_134", "many_to_one": False},       # 사전등록 제외 질문
               "가짜2": {"evidence_id": "E_55", "many_to_one": False},        # 범주형(통증 부위)
               "가짜3": {"evidence_id": "E_99999", "many_to_one": False}}     # 없는 ID
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("가짜1", "present"), sym("가짜2", "present"),
                                                         sym("가짜3", "present")])])
        res = self.conv(bad, h)
        self.assertEqual({a["evidence_id"] for a in res.abstained}, {"E_134", "E_55", "E_99999"})
        self.assertEqual(res.mapped, [])
        self.assertIsNotNone(res.session)      # 빈 관측이어도 제품 계약은 통과(age/sex 만)

    def test_invalid_initial_evidence_blocks(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])])
        r = convert(h, initial_evidence="E_91")
        self.assertIn("INITIAL_EVIDENCE_NOT_ELIGIBLE", r.json()["blocked"])

    def test_chosen_initial_evidence_used(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present"), sym("호흡곤란", "present")])])
        conv = convert(h).json()
        self.assertIn("E_201", conv["initial_eligible_candidates"])
        conv2 = convert(h, initial_evidence="E_201").json()
        self.assertEqual(conv2["session"]["patient_state"]["initial_evidence"], "E_201")

    def test_known_gap_imported_observations_count_as_questions(self):
        """알려진 계약 차이(승인 대상 PROPOSED_PATCHES/01): k 초과 관측을 제품 API 가 '이미 쓴 질문'으로 센다."""
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym(n, "present") for n in ("기침", "발열", "호흡곤란", "객혈", "부종", "식은땀")])])
        out = view(h, WD_PE).json()
        self.assertFalse(out["conversion"]["session_shape"]["model_context_match"])
        self.assertEqual(out["conversion"]["session_shape"]["n_additional"], 6)
        ni = out["doctor_view"]["next_information"]
        self.assertEqual(ni["status"], "BUDGET_REACHED")      # 엔진은 질문을 하나도 하지 않았는데
        self.assertEqual(ni["questions_used"], 3)               # 가져온 관측 6 − k3 = 3 을 '쓴 질문'으로 표시

    def test_bad_model_context(self):
        h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("기침", "present")])])
        self.assertEqual(convert(h, model_context="k7").status_code, 400)


class S12NoPersonalDataInLogs(unittest.TestCase):
    def test_logs_have_counts_only(self):
        buf = io.StringIO()
        handler = logging.StreamHandler(buf)
        handler.setLevel(logging.DEBUG)
        root = logging.getLogger()
        old = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        try:
            h = handoff([rec("r1", "2026-11-20T09:00:00Z", [sym("객혈", "present", source_text="PP근거PP")],
                             history=["만성 폐쇄성 폐질환"], meds=["MM약MM"], transcript="TT원문TT")],
                        hid="HID-SECRET-123")
            convert(h)
            view(h, WD_PE)
            bad = dict(h, contentDigest="0" * 64)
            convert(bad)
        finally:
            root.removeHandler(handler)
            root.setLevel(old)
        text = buf.getvalue()
        self.assertIn("mm2 convert", text)     # 로그가 실제로 잡혔는지(검사 자체 확인)
        for secret in ("객혈", "PP근거PP", "만성 폐쇄성", "MM약MM", "TT원문TT", "HID-SECRET-123", NUMBER, "E_45"):
            self.assertNotIn(secret, text, secret)


if __name__ == "__main__":
    unittest.main()

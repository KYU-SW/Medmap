"""MM1/MM2/MM2F 교차 구현(팀 TS 생성 벡터 ↔ Python) + 스키마 검사 + QR 해석 오류(시나리오 7·9 일부)."""
import json
import unittest

from helpers import NUMBER, VECTORS, handoff, rec, sym  # noqa: F401

from medmap_integration import mm_crypto as C
from medmap_integration import mm2_schema as S

MM1_DOC = ("MM1.ebXmsLz-b9SvjxLChiKxwdGuvM2CheJtor8WZf7bI9fneWHaj7zA-04rZpIllrvDM8qaIeXOO4U9vZWf8jedeWeB3qo1EcnxhQcdQrX9l"
           "ZHt6UB1U47wwrG02d5tCauooWLmv1tSORUPAwcVbrTWKKzNZVgck2c")


class CrossImplementationTest(unittest.TestCase):
    def test_mm1_doc_vector_opens(self):
        kind, text = C.open_any(MM1_DOC, NUMBER)
        self.assertEqual(kind, "summary_v1")
        self.assertEqual(text, "기본 정보: 34세 / 여성\n증상: 복통 · 어제부터 · 심함")

    def test_ts_vectors_open_and_match(self):
        for name, case in VECTORS["cases"].items():
            with self.subTest(name):
                kind, plain = C.open_any(case["sealed"], NUMBER)
                self.assertEqual(S.open_wire_json(plain, kind), case["handoff"])
                self.assertEqual(S.content_digest(case["handoff"]), case["handoff"]["contentDigest"])

    def test_python_seal_roundtrip_each_prefix(self):
        for prefix in (C.MM1, C.MM2, C.MM2F):
            self.assertEqual(C.unseal(prefix, C.seal(prefix, "합성 글", NUMBER), NUMBER), "합성 글")


class QrErrorTest(unittest.TestCase):
    sealed = VECTORS["cases"]["full_qr"]["sealed"]

    def code(self, text, number=NUMBER):
        with self.assertRaises(C.MMCryptoError) as ctx:
            C.open_any(text, number)
        return ctx.exception.code

    def test_wrong_number(self):
        self.assertEqual(self.code(self.sealed, "0000-0000-0000"), "WRONG_NUMBER_OR_TAMPERED")

    def test_short_number(self):
        self.assertEqual(self.code(self.sealed, "1234"), "KEY_NUMBER_LENGTH")

    def test_one_char_changed(self):
        i = len(self.sealed) // 2
        flipped = self.sealed[:i] + ("A" if self.sealed[i] != "A" else "B") + self.sealed[i + 1:]
        self.assertEqual(self.code(flipped), "WRONG_NUMBER_OR_TAMPERED")

    def test_truncated(self):
        self.assertIn(self.code(self.sealed[:30]), {"CORRUPT", "WRONG_NUMBER_OR_TAMPERED"})

    def test_prefix_swap_fails_aad(self):
        self.assertEqual(self.code("MM2F." + self.sealed[4:]), "WRONG_NUMBER_OR_TAMPERED")

    def test_invalid_characters(self):
        self.assertEqual(self.code("MM2.@@@@"), "CORRUPT")

    def test_unknown_versions(self):
        self.assertEqual(self.code("MM3.abc"), "UNSUPPORTED_VERSION")
        self.assertEqual(self.code("hello"), "NOT_MEDMAP")

    def test_error_messages_carry_no_content(self):
        try:
            C.open_any(self.sealed, "0000-0000-0000")
        except C.MMCryptoError as exc:
            self.assertNotIn("0000", str(exc))


class SchemaTest(unittest.TestCase):
    def base(self):
        return handoff([rec("r1", "2026-11-20T09:00:00.000Z", [sym("기침", "present")])])

    def test_valid(self):
        S.check_handoff(self.base())

    def bad(self, mutate, code):
        h = self.base()
        mutate(h)
        with self.assertRaises(S.HandoffSchemaError) as ctx:
            S.check_handoff(h)
        self.assertEqual(ctx.exception.code, code)

    def test_tampered_digest(self):
        self.bad(lambda h: h["records"][0]["intake"]["symptoms"][0].update(status="absent"), "counts")

    def test_tampered_name_digest(self):
        self.bad(lambda h: h["records"][0]["intake"]["symptoms"][0].update(name="발열"), "digest")

    def test_clinically_verified_refused(self):
        self.bad(lambda h: h["provenance"].update(clinicallyVerified=True), "provenance")

    def test_newer_version(self):
        self.bad(lambda h: h.update(version=3), "version.newer")

    def test_empty_records(self):
        self.bad(lambda h: h.update(records=[]), "records")

    def test_duplicate_record_ids(self):
        def m(h):
            h["records"].append(json.loads(json.dumps(h["records"][0])))
        self.bad(m, "records.duplicate")

    def test_profile_unknown_key(self):
        self.bad(lambda h: h["profile"].update(name="홍길동"), "profile.name")

    def test_transport_mismatch_on_open(self):
        case = VECTORS["cases"]["full_qr"]
        kind, plain = C.open_any(case["sealed"], NUMBER)
        with self.assertRaises(S.HandoffSchemaError) as ctx:
            S.open_wire_json(plain, "handoff_file")
        self.assertEqual(ctx.exception.code, "transport.mismatch")


if __name__ == "__main__":
    unittest.main()

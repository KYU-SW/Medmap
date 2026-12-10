"""Failures which would grant extra information or prematurely stop a case."""
import unittest

from active_smoke import build_messages, interpret_response


class ResponseContractTests(unittest.TestCase):
    def test_blank_or_multiple_final_does_not_stop(self):
        for raw in ("Diagnosis:\nReason: unsure", "Diagnosis: A\nDiagnosis: B"):
            self.assertFalse(interpret_response(raw, ["A", "B"], False)[3])

    def test_mixed_final_and_question_is_provisional(self):
        parsed, requested, action, stop = interpret_response(
            "Diagnosis: A\nTests should be performed: E_1", ["A"], False)
        self.assertEqual(parsed["state"], "PROVISIONAL")
        self.assertTrue(requested)
        self.assertEqual(action, "E_1")
        self.assertFalse(stop)

    def test_explicit_unknown_and_truncation(self):
        parsed, _, _, stop = interpret_response("Diagnosis: UNKNOWN", ["A"], False)
        self.assertEqual(parsed["state"], "ABSTAIN")
        self.assertTrue(stop)
        self.assertFalse(interpret_response("Diagnosis: A", ["A"], True)[3])

    def test_prompt_ignores_private_fields_and_removes_answered_actions(self):
        observed = {"age": 30, "sex": "F", "initial": {"code": "E_1"},
                    "history": [{"status": "ANSWERED", "code": "E_2"}], "remaining": 2}
        metadata = {f"E_{n}": {"question_en": f"QUESTION_{n}"} for n in (1, 2, 3)}
        allowed = set(metadata)
        prompt = build_messages(observed, ["A"], metadata, allowed, "SYSTEM", False)
        poisoned = dict(observed, H="PRIVATE_H", truth="PRIVATE_GOLD", _evidence_codes=["PRIVATE_FUTURE"])
        self.assertEqual(prompt, build_messages(poisoned, ["A"], metadata, allowed, "SYSTEM", False))
        self.assertIn("E_3: QUESTION_3", prompt[1]["content"])
        self.assertNotIn("E_2: QUESTION_2", prompt[1]["content"])


if __name__ == "__main__":
    unittest.main()

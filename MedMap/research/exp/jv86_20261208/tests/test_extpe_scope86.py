"""Synthetic tests only: no protected metadata or real-data execution."""
import hashlib
import inspect
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "real"))
import audit_extpe_scope86 as audit


class TestScope(unittest.TestCase):
    def test_sort_match_and_unique_subject(self):
        rows = [{"note_id": str(i), "subject_id": str(i // 2)} for i in range(140)]
        allowed = {str(i) for i in range(130)}
        ordered = sorted(rows, key=lambda x: hashlib.sha256(x["note_id"].encode()).hexdigest())
        seen, expected = set(), []
        for row in ordered:
            if row["note_id"] in allowed and row["subject_id"] not in seen:
                seen.add(row["subject_id"])
                expected.append(row["subject_id"])
                if len(expected) == 60:
                    break
        result = audit.summarize(rows, allowed)
        self.assertEqual(result["selected_count"], 60)
        self.assertEqual(result["potential_dev"], sum(hashlib.sha256(("EXTPE|" + x).encode()).hexdigest()[0] in "0123" for x in expected))
        self.assertEqual(result["unknown"], 0)

    def test_conflicting_notes_fail_closed(self):
        rows = [{"note_id": "a", "subject_id": "1"}, {"note_id": "a", "subject_id": "2"}]
        result = audit.summarize(rows, {"a"})
        self.assertEqual(result["unknown"], result["selected_count"])
        self.assertEqual(result["potential_dev"], 0)

    def test_invalid_subject_unknown(self):
        result = audit.summarize([{"note_id": "a", "subject_id": "invalid"}], {"a"})
        self.assertEqual(result["unknown"], 1)

    def test_projection_and_bucket_not_approval(self):
        src = inspect.getsource(audit.main)
        self.assertIn('columns=["note_id", "subject_id"]', src)
        self.assertIn('columns=["note_id"]', src)
        self.assertNotIn("Type_of_PE", src)
        self.assertIn("approval unverified", src)


if __name__ == "__main__":
    unittest.main()

"""Protocol tests with a fake core; clinical correctness is not evaluated."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

H = Path(__file__).resolve().parents[1]


class ServiceTests(unittest.TestCase):
    def invoke(self, requests, fail=False):
        calls = []

        def verify(case, **kwargs):
            calls.append(kwargs)
            if fail:
                raise ValueError("PRIVATE_PATIENT_SENTINEL /restricted/path")
            return {"result": "synthetic"}

        core = types.SimpleNamespace(VERSION2="test", verify_full=verify,
                                     public_view=lambda value: value)
        fake = types.ModuleType("jv")
        fake.pipeline = core
        spec = importlib.util.spec_from_file_location("service86", H / "tools/jv_service.py")
        module = importlib.util.module_from_spec(spec)
        output, error = io.StringIO(), io.StringIO()
        with patch.dict(sys.modules, {"jv": fake}), patch.object(sys, "path", list(sys.path)):
            spec.loader.exec_module(module)
            with patch.object(sys, "stdin", io.StringIO(requests)), patch.object(sys, "stdout", output), patch.object(sys, "stderr", error):
                module.main()
        return [json.loads(line) for line in output.getvalue().splitlines()], error.getvalue(), calls

    def test_default_and_explicit_policy(self):
        rows, error, calls = self.invoke('\n'.join(json.dumps(r) for r in [
            {"op": "verify", "case": {}},
            {"op": "update", "case": {}, "policy": "T3", "new_observations": [{"x": 1}], "review_at": "time"},
        ]))
        self.assertEqual([call["policy"] for call in calls], ["T2", "T3"])
        self.assertEqual(calls[1]["new_observations"], [{"x": 1}])
        self.assertTrue(all(row["ok"] for row in rows))
        self.assertEqual(error, "")

    def test_error_redaction_and_recovery(self):
        rows, error, _ = self.invoke('{"op":"verify","case":{}}\n{"op":"health"}\n', fail=True)
        self.assertEqual(rows[0], {"ok": False, "error": "JV_REQUEST_FAILED"})
        self.assertTrue(rows[1]["ok"])
        self.assertNotIn("PRIVATE_PATIENT_SENTINEL", json.dumps(rows) + error)
        self.assertNotIn("/restricted/path", json.dumps(rows) + error)
        self.assertEqual(error, "JV_REQUEST_FAILED\n")

    def test_invalid_policy_is_rejected_before_core(self):
        for policy in (None, "T0", "T1", "unknown", 3):
            rows, error, calls = self.invoke(json.dumps({"op": "verify", "case": {}, "policy": policy}))
            self.assertFalse(rows[0]["ok"])
            self.assertEqual(calls, [])

    def test_invalid_json_does_not_echo_payload(self):
        rows, error, _ = self.invoke('PRIVATE_PATIENT_SENTINEL\n{"op":"health"}\n')
        self.assertFalse(rows[0]["ok"])
        self.assertTrue(rows[1]["ok"])
        self.assertNotIn("PRIVATE_PATIENT_SENTINEL", str(rows) + error)


if __name__ == "__main__":
    unittest.main()

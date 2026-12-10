"""No raw child diagnostics may reach logs or propagated error messages."""
import io
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vcore import b10_adapter as adapter


class WorkerPrivacyTests(unittest.TestCase):
    def test_failure_does_not_echo_child_error_and_discards_stderr(self):
        fake = types.SimpleNamespace(poll=lambda: None, stdin=io.StringIO(),
                                     stdout=io.StringIO('{"ok":false,"error":"PRIVATE_PATIENT_SENTINEL"}\n'))
        bridge = types.SimpleNamespace(B10=Path("/tmp"))
        with patch.object(adapter, "_maps", return_value=(bridge, {}, {})), patch.dict(adapter._PROC85, {}, clear=True), patch("subprocess.Popen", return_value=fake) as spawn:
            with self.assertRaisesRegex(RuntimeError, "^JV_CRITERIA_WORKER_FAILED$"):
                adapter._review85({"synthetic": True})
            self.assertEqual(spawn.call_args.kwargs["stderr"], subprocess.DEVNULL)


    def test_run_does_not_echo_exception_or_invalid_response(self):
        for response in (ValueError("PRIVATE_PATIENT_SENTINEL"),
                         {"status": "ERROR", "reason": "PRIVATE_PATIENT_SENTINEL"}):
            with patch.object(adapter, "build_request", return_value=({"x": 1}, {})):
                if isinstance(response, Exception):
                    handler = patch.object(adapter, "_review85", side_effect=response)
                else:
                    handler = patch.object(adapter, "_review85", return_value=response)
                with handler:
                    result = adapter.run({}, [])
                self.assertEqual(result["status"], "ERROR")
                self.assertNotIn("PRIVATE_PATIENT_SENTINEL", str(result))


if __name__ == "__main__":
    unittest.main()

"""Synthetic public error boundary; no patient records or engine execution."""
import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request
from medmap import api


def request(path):
    return Request({"type": "http", "path": path, "method": "POST", "headers": [], "query_string": b"", "scheme": "http", "server": ("localhost", 8779)})


class ErrorPrivacyTests(unittest.TestCase):
    def test_jv_validation_redacts_dynamic_field_and_message(self):
        error = RequestValidationError([{"loc": ("body", "PRIVATE_SENTINEL"), "msg": "PRIVATE_SENTINEL", "type": "extra_forbidden", "input": "PRIVATE_SENTINEL"}])
        response = asyncio.run(api._request_invalid(request("/v1/integration/jv/verify"), error))
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(b"PRIVATE_SENTINEL", response.body)

    def test_jv_unexpected_value_error_does_not_log_exception(self):
        with self.assertLogs(api.LOG, level="WARNING") as captured:
            response = asyncio.run(api._value_error(request("/v1/integration/jv/verify"), ValueError("PRIVATE_SENTINEL")))
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("PRIVATE_SENTINEL", str(captured.output) + response.body.decode())


if __name__ == "__main__":
    unittest.main()

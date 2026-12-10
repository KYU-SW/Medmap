"""Local synthetic API flow; persist aggregate checks, never records or session IDs."""
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8779"
OUTPUT = Path(__file__).resolve().parents[2] / "runtime/product_smoke86_r1.json"


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    try:
        with urlopen(request) as response:
            return response.status, json.load(response), time.perf_counter() - start
    except HTTPError as error:
        return error.code, json.loads(error.read()), time.perf_counter() - start


def main():
    if OUTPUT.exists():
        raise RuntimeError("Refusing overwrite")
    while True:
        try:
            status, health, _ = call("/v1/integration/jv/health")
            if status == 200:
                break
        except (URLError, ConnectionError):
            pass
        time.sleep(1)
    body = {"judgment": {"disease_text": "type 2 diabetes mellitus", "stage": "CONFIRMED", "at": "2026-01-01T10:00:00+00:00",
                          "reasons": [{"text": "glucose", "value": 250, "unit": "mg/dL", "b09_test": "GLU"}]},
            "observations": [{"obs_type": "lab", "name": "glucose", "b09_test": "GLU", "value": 250, "unit": "mg/dL",
                              "observed_at": "2026-01-01T08:00:00+00:00", "available_at": "2026-01-01T09:00:00+00:00"}]}
    status, first, verify_seconds = call("/v1/integration/jv/verify", body)
    if status != 200:
        raise RuntimeError("Synthetic verify failed")
    sid = first["session_id"]
    before_states = list(first["result"]["run"]["states"])
    update = {"new_observations": [{"obs_type": "symptom_finding", "name": "hyperglycemia symptoms", "b09_code": "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS",
                                    "polarity": "PRESENT", "observed_at": "2026-01-01T10:30:00+00:00", "available_at": "2026-01-01T11:00:00+00:00"}],
              "review_at": "2026-01-01T12:00:00+00:00"}
    status_update, second, update_seconds = call(f"/v1/integration/jv/{sid}/update", update)
    status_history, history, _ = call(f"/v1/integration/jv/{sid}/history")
    malformed = dict(body, PRIVATE_SENTINEL="PRIVATE_SENTINEL")
    invalid_status, invalid, _ = call("/v1/integration/jv/verify", malformed)
    checks = {
        "health_core86": health.get("core") == "jv86",
        "default_T2": first["result"]["policy"] == "T2",
        "initial_partial": "PARTIAL" in before_states,
        "question_present": any("CLASSIC_HYPERGLYCEMIA_SYMPTOMS" in str(q.get("key")) for q in first["result"]["plan"]["questions"]),
        "update_ok": status_update == 200,
        "criteria_updated_to_met": second.get("result", {}).get("run", {}).get("sufficiency", {}).get("criteria_state") == "MET",
        "history_versions_preserved": status_history == 200 and [v["version"] for v in history["versions"]] == [1, 2] and history["versions"][0]["states"] == before_states,
        "validation_redacted": invalid_status == 422 and "PRIVATE_SENTINEL" not in json.dumps(invalid),
    }
    result = {"synthetic_only": True, "checks": checks, "all_checks": all(checks.values()),
              "verify_seconds": verify_seconds, "update_seconds": update_seconds,
              "note": "One synthetic development API flow; not clinical accuracy or a patient cohort latency estimate."}
    with OUTPUT.open("x") as output:
        json.dump(result, output, indent=2)
    print(json.dumps(result), flush=True)
    if not result["all_checks"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Synthetic full-output equivalence of update reuse; no clinical claim."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import cases84
from jv import pipeline


def main():
    target = ROOT / "outputs/compare_updates86_r1.json"
    if target.exists():
        raise RuntimeError("Refusing overwrite")
    source = ROOT / "jv/pipeline.py"
    digest = lambda: hashlib.sha256(source.read_bytes()).hexdigest()
    before = digest()
    rows = []
    for index, order in ((6, (False, True)), (14, (True, False))):
        item = cases84.full_cases()[index]
        case = copy.deepcopy(item["case"])
        original = copy.deepcopy(case)
        update = item["gold"]["update"]
        for reuse in order:
            start = time.perf_counter()
            with patch.object(pipeline, "run2", wraps=pipeline.run2) as calls:
                full = pipeline.verify_full(case, policy="T2", new_observations=update["obs"],
                                            review_at=update["review_at"], reuse_updated_run=reuse)
                count = calls.call_count
            seconds = time.perf_counter() - start
            public = pipeline.public_view(full)
            encoded = json.dumps(public, ensure_ascii=False, sort_keys=True, default=str)
            rows.append({"case_index": index, "reuse": reuse, "seconds": seconds,
                         "run2_calls": count, "input_unchanged": case == original,
                         "output_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
                         "initial_tests": public["previous"]["plan"]["tests"],
                         "updated_tests": public["plan"]["tests"],
                         "claim_errors": public["claim_errors"],
                         "contract_violations": public["contract_violations"]})
            print(index, reuse, count, round(seconds, 3), flush=True)
    same = all(len({r["output_sha256"] for r in rows if r["case_index"] == i}) == 1 for i in (6, 14))
    valid = same and digest() == before and all(r["input_unchanged"] and r["run2_calls"] == (2 if r["reuse"] else 3) for r in rows)
    with target.open("x") as stream:
        json.dump({"synthetic_only": True, "valid": valid, "outputs_equal": same,
                   "pipeline_sha256": before, "source_unchanged": digest() == before,
                   "backends": {key: os.environ.get(key) for key in ("MEDMAP_EXHAUSTIVE_BACKEND", "MEDMAP_SUFFICIENT_BACKEND")},
                   "rows": rows}, stream, ensure_ascii=False, indent=2)
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())

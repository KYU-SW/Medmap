"""Paired warm synthetic full-core oracle comparison; no clinical accuracy claim."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

H = Path(__file__).resolve().parents[1]
for path in (H, H / "tests"):
    sys.path.insert(0, str(path))
import cases84
from jv import pipeline


def execute(case, backend, sufficient_backend="reference"):
    os.environ["MEDMAP_EXHAUSTIVE_BACKEND"] = backend
    os.environ["MEDMAP_SUFFICIENT_BACKEND"] = sufficient_backend
    start = time.perf_counter()
    result = pipeline.public_view(pipeline.verify_full(case, policy="T2"))
    elapsed = time.perf_counter() - start
    data = json.dumps(result, ensure_ascii=False, sort_keys=True, default=str)
    return elapsed, hashlib.sha256(data.encode()).hexdigest(), len(result["claim_errors"]), len(result["contract_violations"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", choices=("r1", "r2"), default="r1")
    parser.add_argument("--worldmask", action="store_true")
    args = parser.parse_args()
    fast_sufficient = "worldmask" if args.worldmask else "reference"
    target = H / ("outputs/compare_backends86_" + args.tag + ".json")
    if target.exists():
        raise RuntimeError("Refusing overwrite")
    case = cases84.full_cases()[0]["case"]
    execute(case, "bitmask", fast_sufficient)  # untimed warm-up for both paths' shared assets
    rows = []
    for order in (("reference", "bitmask"), ("bitmask", "reference")):
        for backend in order:
            seconds, digest, claims, contract = execute(case, backend, fast_sufficient if backend == "bitmask" else "reference")
            rows.append({"backend": backend, "sufficient_backend": fast_sufficient if backend == "bitmask" else "reference", "seconds": seconds, "output_sha256": digest,
                         "claim_errors": claims, "contract_violations": contract})
            print(backend, round(seconds, 3), digest[:12], flush=True)
    result = {"synthetic_only": True, "n_cases": 1, "policy": "T2", "warmup": "bitmask",
              "rows": rows, "all_outputs_equal": len({row["output_sha256"] for row in rows}) == 1,
              "note": "Counterbalanced warm runs; concurrent local CPU tasks, not live product latency or clinical accuracy."}
    with target.open("x") as stream:
        json.dump(result, stream, indent=2)
    if not result["all_outputs_equal"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

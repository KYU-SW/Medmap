"""Profile one fixed synthetic full-core case and verify the X4 failure path."""
import cProfile
import json
from pathlib import Path
import pstats
import sys
import time

H = Path(__file__).resolve().parents[1]
for path in (H, H / "tests"):
    sys.path.insert(0, str(path))
from jv import pipeline
import cases84
import test_v03


def main():
    target = H / "outputs/profile86_r1.json"
    if target.exists():
        raise RuntimeError("Refusing overwrite")
    profiler = cProfile.Profile()
    start = time.perf_counter()
    result = profiler.runcall(pipeline.verify_full, cases84.full_cases()[0]["case"], policy="T2")
    elapsed = time.perf_counter() - start
    stats = pstats.Stats(profiler)
    rows = []
    for (filename, line, function), (primitive, calls, own, cumulative, _) in stats.stats.items():
        rows.append({"file": filename, "line": line, "function": function,
                     "calls": calls, "primitive_calls": primitive,
                     "own_seconds": own, "cumulative_seconds": cumulative})
    _, checks = test_v03.x4()
    output = {"synthetic_only": True, "policy": "T2", "seconds": elapsed,
              "claim_errors": len(result["claim_errors"]),
              "contract_violations": len(result["contract_violations"]),
              "x4_checks": [bool(x) for x in checks],
              "top_cumulative": sorted(rows, key=lambda row: row["cumulative_seconds"], reverse=True)[:35]}
    with target.open("x") as stream:
        json.dump(output, stream, indent=2)
    print("synthetic_profile_complete", "x4_pass", all(checks), flush=True)
    if not all(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Local exact-oracle microbenchmark. No clinical performance inference."""
import json
from pathlib import Path
import sys
import time

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore import mds, exhaustive86


def main():
    destination = H / "outputs/bench_exhaustive86_r1.json"
    if destination.exists():
        raise RuntimeError("Refusing overwrite")
    names = [f"x{i}" for i in range(8)]
    root = ("AND", [("OR", [("LEAF", name) for name in names[:4]]),
                     ("ATLEAST", 2, [("LEAF", name) for name in names[4:]])])
    leaves = {name: {"kind": "CODE", "name": name} for name in names}
    logic = mds.Logic(root, leaves, {})
    values, elapsed = {}, {}
    for backend, function in (("reference", mds.brute_force), ("bitmask", exhaustive86.brute_force)):
        start = time.perf_counter()
        values[backend] = {want: function(logic, want) for want in ("T", "F")}
        elapsed[backend] = time.perf_counter() - start
    equal = all(mds.same_sets(values["reference"][want], values["bitmask"][want]) for want in ("T", "F"))
    result = {"synthetic_only": True, "n_unknown": 8, "seconds": elapsed, "equivalent": equal,
              "path_counts": {want: len(values["reference"][want]) for want in ("T", "F")},
              "note": "Single synthetic formula, one measurement each, not product latency or medical accuracy."}
    with destination.open("x") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result), flush=True)
    if not equal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

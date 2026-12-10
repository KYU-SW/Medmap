"""시험 결과(outputs/test_v02.json)의 모든 장부에서 BASE-10B ↔ 계산층 대조 결과·완전 탐색 일치 집계 → outputs/consistency_summary.json"""
import json
from pathlib import Path
A = Path(__file__).resolve().parents[1]
R = json.loads((A / "outputs" / "test_v02.json").read_text())
n_cmp, diffs, ex_ok, ex_n, incomplete = 0, [], 0, 0, 0
def walk(L, tag):
    global n_cmp, ex_ok, ex_n, incomplete
    if isinstance(L, dict) and L.get("version"):
        for p in L.get("criteria") or []:
            c = p.get("base10b_consistency") or {}
            if c.get("compared"):
                n_cmp += 1
                diffs.extend({"test": tag, "label": p["label"], **d} for d in c.get("differences") or [])
            for k in ("criteria_eval", "refuting_eval"):
                e = (p.get(k) or {}).get("exhaustive_check")
                if e is not None:
                    ex_n += 1; ex_ok += bool(e["sat_equal"] and e["unsat_equal"])
                if p.get(k) and not p[k].get("complete", True):
                    incomplete += 1
    elif isinstance(L, dict):
        for k, v in L.items():
            walk(v, f"{tag}/{k}")
    elif isinstance(L, list):
        for i, v in enumerate(L):
            walk(v, f"{tag}[{i}]")
for r in R:
    walk(r["ledger"], f"{r['sec']}{r['no']}")
out = {"packs_compared": n_cmp, "differences": diffs, "exhaustive_checks": ex_n, "exhaustive_equal": ex_ok, "incomplete_paths": incomplete}
(A / "outputs" / "consistency_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False)[:1500])

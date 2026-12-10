"""성능 결과 집계(계산값만). 사용: python summarize_perf.py <perf 출력 폴더>"""
import json, sys, statistics
from collections import defaultdict
from pathlib import Path
D = Path(sys.argv[1])
rows = [json.loads(l) for l in open(D / "rows.jsonl")]
M = ("PERF-B0", "PERF-B1", "PERF-B2", "PERF-B3", "PERF-B4")
g = defaultdict(list)
for r in rows:
    g[(r["group"], r["size"], r["struct"], r["change"])].append(r)
out = []
for key, rs in g.items():
    d = {"group": key[0], "size": key[1], "struct": key[2], "change": key[3], "rules": rs[0]["total_rules"], "events": rs[0]["events"]}
    for m in M:
        x = [r for r in rs if r["method"] == m]
        if not x:
            continue
        upd = [r for r in x if r["step"] > 0]
        d[m] = {"timeout": any(r["status"] == "TIMEOUT" for r in x),
                "t0_s": statistics.median([r["t_median"] for r in x if r["step"] == 0 and r["status"] == "OK"] or [float("nan")]),
                "upd_s": statistics.median([r["t_median"] for r in upd if r["status"] == "OK"] or [float("nan")]),
                "upd_min_max": [min([r["t_min"] for r in upd if r["status"] == "OK"] or [float("nan")]), max([r["t_max"] for r in upd if r["status"] == "OK"] or [float("nan")])],
                "diff_vs_B6s": sum(bool(r.get("diff_vs_B6s")) for r in x if r["status"] == "OK" and m != "PERF-B0"),
                "diff_vs_B0": sum(bool(r.get("diff_vs_B0")) for r in x if r["status"] == "OK" and m != "PERF-B0"),
                "fallback": sum("FALLBACK" in (r.get("fallback") or "") for r in x)}
        if m in ("PERF-B2", "PERF-B3", "PERF-B4"):
            ok = [r for r in upd if r["status"] == "OK"]
            rec = [r["log"].get("recomputed_rules") or 0 for r in ok]
            sel = [r.get("selected") or 0 for r in ok]
            d[m]["recompute_per_selected"] = sum(rec) / max(1, sum(sel))
            d[m]["recompute_per_total"] = sum(rec) / max(1, sum(r["total_rules"] for r in ok))
            d[m]["changed_event_ratio"] = statistics.mean([r["changed_events"] / max(1, r["events"]) for r in ok]) if ok else None
            if m != "PERF-B2":
                d[m]["stages_ms"] = {k: 1000 * statistics.median([r["log"].get(k) or 0 for r in ok]) for k in ("t_select", "t_worklist", "t_signature", "t_component_loop", "t_merge_output", "t_safety_output")} if ok else {}
                d[m]["comps"] = [sum(r["log"].get("components_recomputed") or 0 for r in ok), sum(r["log"].get("components") or 0 for r in ok)]
                d[m]["cache_max"] = max([r["log"].get("cache_entries") or 0 for r in ok] or [0])
    b1 = [r for r in rs if r["method"] == "PERF-B1" and r["step"] > 0 and r["status"] == "OK"]
    if b1:
        d["B6s_stage_ms"] = {k: 1000 * statistics.median([r["engine_timings"].get(k) or 0 for r in b1]) for k in ("select", "simple", "argument", "output", "total_fix")}
    d["interpret_ms"] = 1000 * rs[0]["t_interpret_per_step"]
    out.append(d)
(D / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print("rows", len(rows), "configs", len(out))
for d in out:
    f = lambda m, k="upd_s": ("TO" if d.get(m, {}).get("timeout") else (f"{d[m][k]:.4f}" if m in d else "-"))  # noqa: E731
    print(d["group"], d["size"], d["struct"], d["change"], d["rules"], "| upd B0", f("PERF-B0"), "B6s", f("PERF-B1"), "FIX", f("PERF-B2"), "B3", f("PERF-B3"), "B4", f("PERF-B4"),
          "| t0 B6s", f("PERF-B1", "t0_s"), "B4", f("PERF-B4", "t0_s"), "| rec/sel B4", f"{d['PERF-B4']['recompute_per_selected']:.3f}" if "PERF-B4" in d else "-",
          "chg", f"{d['PERF-B4']['changed_event_ratio']:.3f}" if "PERF-B4" in d and d['PERF-B4']['changed_event_ratio'] is not None else "-",
          "| diffs", [d[m]["diff_vs_B6s"] + d[m]["diff_vs_B0"] for m in M if m in d and m != "PERF-B0"], "fb", [d[m]["fallback"] for m in M if m in d])

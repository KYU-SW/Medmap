"""v0.1(regress_v3) ↔ v0.2(regress_v02) 사례별 비교 + 지정 묶음 분석(141·1·17). 출력: outputs/regress_compare.json (사례 ID·개념 ID·숫자만)."""
import json, sys
from collections import Counter
from pathlib import Path
A = Path(__file__).resolve().parents[1]; EXP = A.parent
sys.path.insert(0, str(A)); sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
from vcore import core, kbx  # noqa: E402
import d2_judge as J  # noqa: E402
v1 = {r["id"]: r for r in map(json.loads, (EXP / "verify_core_20261206/outputs/regress_v3/rows.jsonl").read_text().splitlines())}
v2 = {r["id"]: r for r in map(json.loads, (A / "outputs" / __import__("os").environ.get("REG_V2", "regress_v02") / "rows.jsonl").read_text().splitlines())}
rv = {r["id"]: r for r in map(json.loads, (EXP / "b19_review_suff_20261206/outputs/RV_F0/rows.jsonl").read_text().splitlines())}
out = {"n_v1": len(v1), "n_v2": len(v2), "flag_changes": Counter(), "changed_cases": []}
for i in sorted(set(v1) & set(v2)):
    a, b = set(v1[i]["flags"]), set(v2[i]["flags"]) - {"TIME_UNVERIFIED"}
    if a != b:
        d = {"id": i, "removed": sorted(a - b), "added": sorted(b - a)}
        out["changed_cases"].append(d)
        for f in d["removed"]: out["flag_changes"][f"-{f}"] += 1
        for f in d["added"]: out["flag_changes"][f"+{f}"] += 1
raw = {}
for s in ("PMCOA", "MTSamples"):
    raw.update(json.loads((J.D1.RAW / f"DiagBench_{s}.json").read_text(encoding="utf-8")))
def run(nid):
    case = raw[nid]; steps = J.D1.steps_of(case); docs = [case.get("case_summary", "")] + [s["result"] for s in steps[:-1]]
    return core.verify({"case_id": nid, "judgment": {"disease_cid": rv[nid]["F0_rv"]["h"], "at": None}, "records": [{"record_id": f"d{k}", "text": t} for k, t in enumerate(docs)]}, use_criteria=False)
# 17: 기존 SUPPORTED·임상 지지 ≥1 인데 새 코어 SUPPORT_FOUND 아님 — 기존 지지 항목의 종류와 새 코어 분류 대조
grp17 = [i for i, r in v2.items() if r["old_state"] == "SUPPORTED" and r["old_n_clin"] >= 1 and "SUPPORT_FOUND" not in r["flags"]]
why = Counter(); det = []
for i in grp17:
    L = run(i)
    newcat = {}
    for c, es in L["C_independent_evidence"].items():
        for e in es:
            if e.get("concept"):
                for x in kbx.same(e["concept"]):
                    newcat[x] = c
    items = []
    for s in rv[i]["F0_rv"]["support"]:
        if s["m"] not in ("EXACT", "HIER", "DATA_CC"):
            continue
        nc = newcat.get(s["f"], "NOT_IN_NEW_LEDGER")
        excl = [x["reason"].split("(")[0] for x in L["C_kept_separately"]["excluded"] if x.get("name") and kbx.name(s["f"]) == x["name"]]
        key = f"{s['m']}→{nc}" + (f"({excl[0]})" if excl and nc == "NOT_IN_NEW_LEDGER" else "")
        why[key] += 1
        items.append({"f": s["f"], "old_m": s["m"], "old_grade": s["g"], "lab_derived": s.get("lab_derived"), "new": nc})
    det.append({"id": i, "items": items, "new_flags": L["status_flags"]})
out["group17"] = {"n": len(grp17), "old_support_type_to_new_category": dict(why), "cases": det}
# 1: 기존 임상 지지 0 → 새 코어 지지
grp1 = [i for i, r in v2.items() if r["old_state"] == "SUPPORTED" and r["old_n_clin"] == 0 and "SUPPORT_FOUND" in r["flags"]]
g1 = []
for i in grp1:
    L = run(i)
    g1.append({"id": i, "direct": [{"concept": e["concept"], "name": e["name"], "basis": [(r["kind"], r["origin"], r["match"]) for r in e["relations_basis"]],
                                    "observation_ids": e["observation_ids"], "extractor_sense": [o.get("extractor", {}).get("sense") for o in L["E_trace"]["observations"] if o["oid"] in e["observation_ids"]]}
                                   for e in L["C_independent_evidence"]["DIRECT_SUPPORT"]],
               "old_support": rv[i]["F0_rv"]["support"], "old_unexplained_contains": [u["f"] for u in rv[i]["F0_rv"].get("unexplained", [])][:20]})
out["group1"] = g1
# 141: 기존 임상 지지 0 SUPPORTED 의 새 플래그 분포
g141 = [r for r in v2.values() if r["old_state"] == "SUPPORTED" and r["old_n_clin"] == 0]
out["group141"] = {"n": len(g141), "flags": dict(Counter(f for r in g141 for f in r["flags"])), "support_found": sum("SUPPORT_FOUND" in r["flags"] for r in g141)}
out["flag_changes"] = dict(out["flag_changes"])
(A / "outputs" / f"regress_compare_{__import__('os').environ.get('REG_V2', 'regress_v02')}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: out[k] for k in ("n_v1", "n_v2", "flag_changes")}, ensure_ascii=False)); print("changed", len(out["changed_cases"]), out["changed_cases"][:8])
print("17:", out["group17"]["n"], out["group17"]["old_support_type_to_new_category"]); print("1:", json.dumps(g1, ensure_ascii=False, default=str)[:1500]); print("141:", out["group141"])

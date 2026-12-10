"""BASE-11 복합질환 검증 사례 실행 → outputs/scenarios_b11.json. 각 사례: F(복합질환 MedMap) 단계 vs 기대값, E(공통 결함 수정 BASE-10B — 맥락 없음)·D(BASE-10B 원본) 후보 여부."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import b11paths  # noqa: E402,F401
import scenarios_b11 as SC  # noqa: E402
import service_b11 as S  # noqa: E402
import suspicion_b11 as Q  # noqa: E402


def tier_of(combo, n):
    for x in combo["candidates"] + combo["not_candidates"]:
        if x["concept"] == n:
            return x["tier"]
    return "NONE"


def run_one(r):
    r = copy.deepcopy(r)
    r.pop("previous", None)
    susp, combo, blocked, ex = S.run(r)
    d_s, _, _, _ = S.run(r, fix=False, info=False)
    return susp, combo, ex, d_s


def main():
    rows, n_ok = [], 0
    for name, r in SC.S.items():
        e = SC.EXPECT[name]
        susp, combo, ex, d_s = run_one(r)
        t = tier_of(combo, e["new"])
        cands = [x["concept"] for x in combo["candidates"]]
        checks = {"tier": t in e["tier"], "candidate": (e["new"] in cands) == e["candidate"]}
        if e.get("existing_state"):
            checks["existing_state"] = any(x["concept"] == e["existing"] and x["current_state"] == e["existing_state"] for x in combo["existing"])
        if e.get("info_has"):
            checks["info_has"] = any(i["literal"] == e["info_has"] for i in combo.get("information") or [])
        if e.get("info_any"):
            checks["info_any"] = bool(combo.get("information")) or bool(next((x for x in combo["candidates"] if x["concept"] == e["new"]), {}).get("actions"))
        if e.get("prev_tier"):
            _, pc, _, _ = run_one(r["previous"])
            checks["prev_tier"] = tier_of(pc, e["new"]) == e["prev_tier"]
        ok = all(checks.values())
        n_ok += ok
        e_cands = [c["concept"] for c in Q.candidates(susp, ex) if c["concept"] not in {x["concept"] for x in combo["existing"]}]
        d_cands = [c["concept"] for c in Q.candidates(d_s, ex) if c["concept"] not in {x["concept"] for x in combo["existing"]}]
        rows.append({"case": name, "expected": sorted(e["tier"]), "observed_tier": t, "ok": ok, "checks": checks, "F_candidates": cands,
                     "E_candidates_no_context": e_cands, "D_candidates_b10b": d_cands, "new_in_E": e["new"] in e_cands, "new_in_D": e["new"] in d_cands,
                     "existing": [(x["concept"], x["current_state"]) for x in combo["existing"]],
                     "n_info": len(combo.get("information") or []), "info_changes": sum(i["changes_decision"] for i in combo.get("information") or [])})
        print(("PASS" if ok else "FAIL"), name, t, checks if not ok else "", "| F", cands, "| E", e_cands, "| D", d_cands)
    out = {"n": len(rows), "n_pass": n_ok, "rows": rows}
    (HERE / "outputs").mkdir(exist_ok=True)
    (HERE / "outputs" / "scenarios_b11.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(n_ok, "/", len(rows))
    sys.exit(0 if n_ok == len(rows) else 1)


if __name__ == "__main__":
    main()

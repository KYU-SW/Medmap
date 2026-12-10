"""회귀(BASE-06). 출력 outputs/regression_b06.json.
 R1 04A 합성 29사례: K_B05 대 K_B06 — 객관 근거 보기(가설 경로 @HYP·차단 literal 제외한 발화 규칙·모듈 결정·근거 행동)
 R2 BASE-05 사례 C01~C17: runner_b05(K_B05 검토) 대 runner_b06(K_B06 검토) — 존재·병기·범주·소견 범주·감별·안전성 요약"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import hyp_guard_b06 as G6  # noqa: E402
import lab_interp_b04 as LI  # noqa: E402
import renal_interp as RI  # noqa: E402
import runner_b05 as R5  # noqa: E402
import runner_b06 as R6  # noqa: E402
import timeline_b05 as TL  # noqa: E402
import cases_b05 as C5  # noqa: E402

OLD = ("copd", "pe", "t2d04a", "ckd04a", "aki_b03", "renal_safety_b03")


def ev_view(b, rules):
    fired = sorted(f"{k[0]}:{k[1]}" for k, e in (b.rule_evals or {}).items() if e.firing.startswith("FIRED") and k[0] in OLD and k in rules
                   and not rules[k].conclusion.endswith(G6.HYP) and not rules[k].conclusion.startswith("blocked:") and not k[1].endswith(G6.HYP))
    return {"fired": fired, "decisions": {m: d.status for m, d in b.decisions.items() if m in OLD},
            "actions": {a: s for a, s in (b.final_actions or {}).items() if not a.endswith(G6.HYP)}}


def main():
    cx = R6.cx_for(None)
    sys.path.insert(0, str(b06paths.EXP / "exp_do04a_knowledge_extension"))
    import cases_04a
    out = {}
    r1 = {"n": 0, "same": 0, "diffs": []}
    for cid, _cat, rec, _ck in cases_04a.cases():
        rv = cx.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events)), [])
        a3, _ = RI.interpret(rv, rec.as_of)
        a4, _ = LI.interpret(rv, rec.as_of, None)
        rv2 = cx.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events) + tuple(a3) + tuple(a4)), [])
        res = {}
        for kb in ("K_B05", "K_B06"):
            k, s = cx.K[kb]
            res[kb] = ev_view(cx.EF.evaluate(k, s, rv2, "04B-B0")[0], cx.rules_by_kb[kb])
        r1["n"] += 1
        r1["same"] += res["K_B05"] == res["K_B06"]
        if res["K_B05"] != res["K_B06"]:
            a, b = res["K_B05"], res["K_B06"]
            r1["diffs"].append({"case": cid, "fired_only_K_B05": sorted(set(a["fired"]) - set(b["fired"])), "fired_only_K_B06": sorted(set(b["fired"]) - set(a["fired"])),
                                "decision_diff": {m: (a["decisions"].get(m), b["decisions"].get(m)) for m in OLD if a["decisions"].get(m) != b["decisions"].get(m)},
                                "action_diff": sorted(set(a["actions"].items()) ^ set(b["actions"].items()))})
    out["R1_04A_cases_K_B05_vs_K_B06"] = r1
    r2 = {"n": 0, "same": 0, "diffs": []}
    for cid, case in C5.CASES.items():
        for T in R5.at_offsets(case):
            v5, _ = R5.run_case(case, T)
            v6, _ = R6.run_case(case, T)
            if v5["status"] != "OK" or v6["status"] != "OK":
                same = v5["status"] == v6["status"]
                a = b = v5["status"]
            else:
                a = dict(TL.summarize(v5), safety=sorted(x["action"] for x in v5["safety"]["items"]))
                b = dict(TL.summarize(v6), safety=sorted(x["action"] for x in v6["safety"]["items"]))
                same = a == b
            r2["n"] += 1
            r2["same"] += same
            if not same:
                r2["diffs"].append({"case": f"{cid}@{(T - C5.T0).total_seconds() / 3600:+g}h", "K_B05_review": a, "K_B06_review": b})
    out["R2_BASE05_cases_review"] = r2
    (HERE / "outputs" / "regression_b06.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("R1", r1["same"], "/", r1["n"], [d["case"] for d in r1["diffs"]], "R2", r2["same"], "/", r2["n"], [d["case"] for d in r2["diffs"]])


if __name__ == "__main__":
    main()

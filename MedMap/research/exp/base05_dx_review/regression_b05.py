"""회귀(BASE-05). 출력 outputs/regression_b05.json.
 R1 기존 모듈(copd·pe·t2d04a·ckd04a·aki_b03·renal_safety_b03): 04A 합성 29사례 — K_B04 대 K_B05(해석 포함) 판단·발화·행동
 R2 BASE-03 사례 A~J(12시점): engine_b04.run 대 engine_b05.run — AKI·CKD 판정·병기·범주
 R3 BASE-04 흐름 사례 형식(혼합 단위·딥스틱·중탄산·칼륨·조영 예정): 같은 비교"""
from __future__ import annotations

import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b05paths  # noqa: E402,F401
import engine_b04 as E4  # noqa: E402
import engine_b05 as E5  # noqa: E402
import lab_interp_b04 as LI  # noqa: E402
import renal_interp as RI  # noqa: E402

OLD = ("copd", "pe", "t2d04a", "ckd04a", "aki_b03", "renal_safety_b03")


def view(b, acts):
    return {"decisions": {m: d.status for m, d in b.decisions.items() if m in OLD},
            "fired": sorted(f"{k[0]}:{k[1]}" for k, e in (b.rule_evals or {}).items() if e.firing.startswith("FIRED") and k[0] in OLD),
            "actions": {a: v for a, v in (b.final_actions or {}).items() if a in acts}}


def key_out(r):
    a = r["assessment"]["diseases"]
    return {"AKI": a["MM:AKI"]["assessment"], "AKI_stage": a["MM:AKI"]["severity"]["stage_at_least"], "CKD": a["MM:CKD"]["assessment"],
            "G": a["MM:CKD"]["gfr_category"], "A": a["MM:CKD"]["albuminuria_category"], "decisions": r["decisions"]}


def main():
    cx5 = E5.context()
    out = {}
    acts = {r.conclusion for r in cx5.b03_rules.values() if r.conclusion.lstrip("-").startswith("do:")}
    sys.path.insert(0, str(b05paths.EXP / "exp_do04a_knowledge_extension"))
    import cases_04a
    k4, s4 = cx5.K["K_B04"]
    k5, s5 = cx5.K["K_B05"]
    r1 = {"n": 0, "same": 0, "diffs": []}
    for cid, _cat, rec, _ck in cases_04a.cases():
        raw = SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events))
        rv = cx5.P2.interpret(raw, [])
        add3, _ = RI.interpret(rv, rec.as_of)
        add4, _ = LI.interpret(rv, rec.as_of, None)
        rv2 = cx5.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events) + tuple(add3) + tuple(add4)), [])
        a = view(cx5.EF.evaluate(k4, s4, rv2, "04B-B0")[0], acts)
        b = view(cx5.EF.evaluate(k5, s5, rv2, "04B-B0")[0], acts)
        r1["n"] += 1
        r1["same"] += a == b
        if a != b:
            r1["diffs"].append({"case": cid, "fired_only_K_B04": sorted(set(a["fired"]) - set(b["fired"])), "fired_only_K_B05": sorted(set(b["fired"]) - set(a["fired"])),
                                "decision_diff": {m: (a["decisions"].get(m), b["decisions"].get(m)) for m in OLD if a["decisions"].get(m) != b["decisions"].get(m)}})
    out["R1_04A_cases_K_B04_vs_K_B05"] = r1
    import cases_b03 as C3
    cx4 = E4.context()
    r2 = {"n": 0, "same": 0, "diffs": []}
    for cid, case in C3.CASES.items():
        ev, labs, ws = C3.build(case, "P1", "E1")
        for h in case["T"]:
            T = C3.T0 - timedelta(hours=h)
            import labresult_b04 as LR
            saved = list(LR._OVERRIDE)
            LR._OVERRIDE.clear()                                    # BASE-04 경로는 b04 카탈로그로
            a = key_out(E4.run(cx4, patient_key="P1", T=T, evidences=ev, lab_events=labs, working_diagnoses=ws, demographics=case["demo"], encounter_key="E1"))
            LR._OVERRIDE.extend(saved)
            b = key_out(E5.run(cx5, patient_key="P1", T=T, evidences=ev, lab_events=labs, working_diagnoses=ws, demographics=case["demo"], encounter_key="E1"))
            r2["n"] += 1
            r2["same"] += a == b
            if a != b:
                r2["diffs"].append({"case": f"{cid}@{-h:+g}h", "K_B04_path": a, "K_B05_path": b})
    out["R2_BASE03_cases"] = r2
    sys.path.insert(0, str(b05paths.B04))
    (HERE / "outputs" / "regression_b05.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("R1", r1["same"], "/", r1["n"], [d["case"] for d in r1["diffs"]], "R2", r2["same"], "/", r2["n"], [d["case"] for d in r2["diffs"]])


if __name__ == "__main__":
    main()

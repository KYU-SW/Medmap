"""회귀(BASE-04). 출력 outputs/regression_b04.json.
 R1 기존 모듈(copd·pe·t2d04a·ckd04a 원 규칙 + BASE-03 aki_b03·renal_safety_b03 규칙): 04A 합성 29사례 — K_B03 대 K_B04(해석 확장 없이/포함) 판단·발화·행동 비교
 R2 의사 가설 시각 수정(G4)의 영향: 가설 시각 처리 끔(BASE-03 동작) 대 켬 — BASE-02 연결 사례(의사 PE 가설) + 합성 PE·COPD 악화 가설 사례에서 copd·pe 판단 변화
 R3 BASE-03 사례 A~J: engine_b03(BASE-03 경로, 결함 수정 코드) 대 engine_b04(계약·정규화·추가 규칙) 판정 차이 목록"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b04paths  # noqa: E402,F401
import engine_b03 as E3  # noqa: E402
import engine_b04 as E4  # noqa: E402
import hypothesis as H  # noqa: E402
import renal_interp as RI  # noqa: E402
import lab_interp_b04 as LI  # noqa: E402

OLD = ("copd", "pe", "t2d04a", "ckd04a", "aki_b03", "renal_safety_b03")


def view(b, keys, acts):
    return {"decisions": {m: d.status for m, d in b.decisions.items() if m in OLD},
            "fired": sorted(f"{k[0]}:{k[1]}" for k, e in (b.rule_evals or {}).items() if e.firing.startswith("FIRED") and k in keys),
            "actions": {a: v for a, v in (b.final_actions or {}).items() if a in acts}}


def main():
    cx = E4.context()
    out = {}
    keys = {(r.module_id, r.rule_id) for m in cx.b03_modules_list for r in m.rules} if hasattr(cx, "b03_modules_list") else set(cx.b03_rules_orig)
    acts = {r.conclusion for k, r in cx.b03_rules_orig.items() if r.conclusion.lstrip("-").startswith("do:")}
    sys.path.insert(0, str(b04paths.EXP / "exp_do04a_knowledge_extension"))
    import cases_04a
    k3, s3 = cx.K["K_B03"]
    k4, s4 = cx.K["K_B04"]
    r1 = {"n": 0, "same_without_interp": 0, "same_with_interp": 0, "diffs": []}
    for cid, _cat, rec, _ck in cases_04a.cases():
        raw = SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events))
        rv = cx.P2.interpret(raw, [])
        a = view(cx.EF.evaluate(k3, s3, rv, "04B-B0")[0], keys, acts)
        b = view(cx.EF.evaluate(k4, s4, rv, "04B-B0")[0], keys, acts)
        add3, _ = RI.interpret(rv, rec.as_of)
        add4, _ = LI.interpret(rv, rec.as_of, None)
        rv3 = cx.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events) + tuple(add3)), [])
        rv4 = cx.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events) + tuple(add3) + tuple(add4)), [])
        c3 = view(cx.EF.evaluate(k3, s3, rv3, "04B-B0")[0], keys, acts)
        c4 = view(cx.EF.evaluate(k4, s4, rv4, "04B-B0")[0], keys, acts)
        r1["n"] += 1
        r1["same_without_interp"] += a == b
        r1["same_with_interp"] += c3 == c4
        if a != b or c3 != c4:
            r1["diffs"].append({"case": cid, "K_B03": c3, "K_B04": c4})
    out["R1_existing_modules_04A_cases"] = r1
    # R2 가설 시각
    B02 = b04paths.EXP / "base02_integration"
    sys.path.insert(0, str(B02))
    import adapter_team as AT, adapter_product as AP, adapter_lab_b04 as AL  # noqa: E401
    F = B02 / "fixtures"
    T = datetime(2150, 3, 1, 10, tzinfo=timezone.utc)
    pk, enc = "synP1", "enc:synP1"
    team = AT.convert(json.loads((F / "team_records.json").read_text(encoding="utf-8"))[0])
    prod = AP.convert(json.loads((F / "product_sessions.json").read_text(encoding="utf-8"))["session_A"], patient_key=pk, encounter_key=enc, session_id="prod:s1",
                      received_at=datetime(2150, 3, 1, 8, 30, tzinfo=timezone.utc))
    labs = [AL.convert(d, patient_key=pk, encounter_key=enc, record_id=f"lab:{i}") for i, d in enumerate(json.loads((F / "lab_v0.json").read_text()))]
    look = {"폐색전증": "MM:PE", "copd 악화": "MM:COPD_EXACERBATION"}
    scen = {"BASE02_fixture_PE_WD": (team + prod + [e for e, _ in labs], [v for _, v in labs if v], [("w1", "폐색전증")]),
            "PE_WD_only": ([], [], [("w1", "폐색전증")]),
            "COPD_EXAC_WD_with_fixture": (team + prod, [], [("w2", "COPD 악화")]),
            "PE_and_COPD_WD_with_fixture": (team + prod + [e for e, _ in labs], [v for _, v in labs if v], [("w1", "폐색전증"), ("w2", "COPD 악화")])}
    r2 = {}
    for name, (evs, lev, ws) in scen.items():
        wds = [H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id=i, label=l, entered_at=T - timedelta(minutes=30), concept_lookup=look) for i, l in ws]
        res = {}
        for flag in (False, True):
            rr = E4.run(cx, patient_key=pk, T=T, evidences=evs, lab_events=lev, working_diagnoses=wds, demographics={"age": 72, "sex": "F"}, encounter_key=enc,
                        time_hypotheses=flag)
            b = rr["_result"]
            res[flag] = {"decisions": {m: d.status for m, d in b.decisions.items() if m in ("copd", "pe")},
                         "fired": sorted(f"{k[0]}:{k[1]}" for k, e in (b.rule_evals or {}).items() if e.firing.startswith("FIRED") and k[0] in ("copd", "pe")),
                         "hyp_facts": {c: rr["_record"].fact(c).value for c in ("hyp:MM:PE", "hyp:MM:COPD_EXACERBATION")}}
        r2[name] = {"hyp_time_off(BASE-03)": res[False], "hyp_time_on(BASE-04)": res[True],
                    "decision_changed": res[False]["decisions"] != res[True]["decisions"], "fired_added": sorted(set(res[True]["fired"]) - set(res[False]["fired"])),
                    "fired_removed": sorted(set(res[False]["fired"]) - set(res[True]["fired"]))}
    out["R2_hypothesis_timing_effect_on_copd_pe"] = r2
    # R3 BASE-03 사례
    import cases_b03 as C
    r3 = {}
    for key, case in C.CASES.items():
        evs, labs3, ws = C.build(case, "synCase", "enc:synCase")
        for off in case["T"]:
            Tc = C.T0 - timedelta(hours=off)
            a = E3.run(cx, patient_key="synCase", T=Tc, evidences=evs, lab_events=labs3, working_diagnoses=ws, demographics=case["demo"], encounter_key="enc:synCase")["assessment"]
            b = E4.run(cx, patient_key="synCase", T=Tc, evidences=evs, lab_events=labs3, working_diagnoses=ws, demographics=case["demo"], encounter_key="enc:synCase")["assessment"]
            fa = {k: (a["diseases"][k]["assessment"], a["diseases"][k].get("severity", {}).get("stage_at_least"), tuple(a["diseases"][k].get("gfr_category", ())),
                      tuple(a["diseases"][k].get("albuminuria_category", ()))) for k in ("MM:AKI", "MM:CKD")}
            fb = {k: (b["diseases"][k]["assessment"], b["diseases"][k].get("severity", {}).get("stage_at_least"), tuple(b["diseases"][k].get("gfr_category", ())),
                      tuple(b["diseases"][k].get("albuminuria_category", ()))) for k in ("MM:AKI", "MM:CKD")}
            r3[f"{key}@{-off:+}h"] = {"same": fa == fb, "engine_b03": fa, "engine_b04": fb,
                                     "actions_b03": sorted(a["diseases"]["MM:AKI"]["further_info"]), "actions_b04": sorted(b["diseases"]["MM:AKI"]["further_info"])}
    out["R3_base03_cases_b03_vs_b04"] = r3
    (HERE / "outputs" / "regression_b04.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("R1", {k: v for k, v in r1.items() if k != "diffs"}, "diffs", len(r1["diffs"]))
    print("R2", {k: (v["decision_changed"], v["fired_added"], v["fired_removed"]) for k, v in r2.items()})
    print("R3 same", sum(v["same"] for v in r3.values()), "/", len(r3), [k for k, v in r3.items() if not v["same"]])


if __name__ == "__main__":
    main()

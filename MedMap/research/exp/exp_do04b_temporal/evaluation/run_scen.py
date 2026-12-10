"""필수 반례 실행(합성): 단계마다 TEMP-B0(전체) 대 FIX 증분(B1)·TEMP-B2~B5 비교 + 고정 기대 확인."""
import json, sys
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _paths  # noqa: F401
from md04.patient import PatientRecord
from md04bfix import kb_fix as KF, engine_fix as EF
from mdtemp import scenarios_t as SC, pipeline_t as PT, inc_t as IT, compare_t as CT

def check(r, rec, exp):
    bad = []
    for k, v in exp.items():
        kind, key = k.split(":", 1)
        got = {"fact": lambda: rec.fact(key).value, "claim": lambda: r.claims.get(key), "final": lambda: r.final_actions.get(key),
               "safety": lambda: (r.action_safety.get(key) or (None,))[0]}[kind]()
        ok = (got != v[1:]) if isinstance(v, str) and v.startswith("!") else got == v
        if not ok: bad.append([k, v, got])
    return bad

def reuse_ok(log, want):
    rc, sel = log.get("recomputed_rules"), log.get("selected")
    return {"ALL": rc == 0, "PARTIAL": 0 < rc < sel, "NONE": log.get("reused_rules") == 0}[want]

rows, fails = [], []
stores = {k: KF.KnowledgeStore(m, {"time_spec": ts}) for k, (m, ts) in ((k, SC.kb_spec(k)) for k in ("main", "v2", "cond", "unsup"))}
kbs = {k: KF.build_kb(s) for k, s in stores.items()}
for c in SC.cases():
    states = {m: IT.TempState() for m in IT.MODES}; b1 = EF.IncFixState()
    for i, st in enumerate(c["steps"]):
        kb, store = kbs[st["kb"]], stores[st["kb"]]
        rec = PT.interpret(SimpleNamespace(patient_id=st["events"][0].patient_id, as_of=SC.t(st["at"]), events=tuple(st["events"])), SC.kb_spec(st["kb"])[1])
        b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
        row = {"case": c["id"], "step": i, "expect_B0": check(b0, rec, st["expect"])}
        x1 = EF.evaluate_inc(kb, store, rec, b1)[0]
        row["B1_diff"] = sorted(CT.compare(b0, x1)); row["B1_recomputed"] = b1.log.get("recomputed_rules")
        for m in IT.MODES:
            x = IT.evaluate(kb, store, rec, states[m], m, st["scope"])[0]
            row[f"{m}_diff"] = sorted(CT.compare(b0, x)); row[f"{m}_recomputed"] = states[m].log.get("recomputed_rules")
            row[f"{m}_selected"] = states[m].log.get("selected")
            want = st["reuse"].get(m) if isinstance(st["reuse"], dict) else st["reuse"]
            row[f"{m}_reuse_ok"] = None if want is None else reuse_ok(states[m].log, want)
            if row[f"{m}_diff"] or row[f"{m}_reuse_ok"] is False: fails.append((c["id"], i, m, row[f"{m}_diff"], states[m].log.get("recomputed_rules"), want))
        if row["expect_B0"]: fails.append((c["id"], i, "EXPECT", row["expect_B0"]))
        rows.append(row)
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=False)
(out / "scenarios.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str))
print("steps", len(rows), "fails", len(fails)); [print(f) for f in fails[:40]]
print("B1 recomputed on time-only S01 step1:", [r["B1_recomputed"] for r in rows if r["case"] == "S01"])

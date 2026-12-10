"""DiagBench DEV(공개) 535 사례: 의사 판단 연결 prefer_kb(수정 전) 대 prefer_kb2(수정 후) — 연결 수·바뀐 사례(79회차 4차 지시 4항)."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]; EXP = HERE.parent
for p in ("base19_engine", "base19_engine/extract", "base17_eval/tools"): sys.path.insert(0, str(EXP / p))
import d2_judge as J, engine_b19 as EN, knowledge_b19 as K
rows = [json.loads(l) for l in open(HERE / "outputs/s8_litdedup_dev/diagbench_rows.jsonl")]
raw = {}
for src in ("PMCOA", "MTSamples"): raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
eng = EN.MedMapEngine(use_criteria=False)
out = {"n": 0, "linked_kb": 0, "linked_kb2": 0, "only_kb": [], "only_kb2": [], "changed_concept": []}
for r in rows:
    steps = J.D1.steps_of(raw[r["id"]]); Dt = (steps[-2]["dx"] or "") if len(steps) >= 2 else ""
    res = {}
    for m in ("prefer_kb", "prefer_kb2"):
        eng.doctor_link = m
        res[m] = eng.prepare({"case_id": r["id"], "documents": [{"text": "x"}], "doctor": {"hypotheses": [{"text": Dt}]}, "setting": "INPT"})["doctor"] if Dt else []
    out["n"] += 1
    a, b = res["prefer_kb"], res["prefer_kb2"]
    out["linked_kb"] += bool(a); out["linked_kb2"] += bool(b)
    if a and not b: out["only_kb"].append((Dt[:70], [K.name(x)[:30] for x in a]))
    if b and not a: out["only_kb2"].append((Dt[:70], [K.name(x)[:30] for x in b]))
    if a and b and a != b: out["changed_concept"].append((Dt[:70], [K.name(x)[:30] for x in a], [K.name(x)[:30] for x in b]))
(HERE / "outputs/s8_litdedup_dev/doclink_compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()})
for x in out["only_kb"][:8]: print("ONLY_KB", x)
for x in out["changed_concept"][:12]: print("CHG", x)

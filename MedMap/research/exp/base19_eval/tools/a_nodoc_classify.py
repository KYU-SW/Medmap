"""DiagBench DEV(공개) '의사 판단 없음' 사례 원인 분류(79회차 4차 지시 4항). 연결 방식 prefer_kb(수정 전)·prefer_kb2(수정 후) 비교."""
import json, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]; EXP = HERE.parent
for p in ("base19_engine", "base19_engine/extract", "base17_eval/tools"): sys.path.insert(0, str(EXP / p))
import d2_judge as J, extractor_b19 as X, engine_b19 as EN, knowledge_b19 as K
rows = [json.loads(l) for l in open(HERE / "outputs/s8_litdedup_dev/diagbench_rows.jsonl")]
ids = [r["id"] for r in rows if r.get("L0_review") == "NO_DOCTOR_JUDGMENT"]
raw = {}
for src in ("PMCOA", "MTSamples"): raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
eng = EN.MedMapEngine(use_criteria=False)
res = {"n": len(ids), "cause": Counter(), "fixed_by_prefer_kb2": 0, "detail": []}
for i in ids:
    steps = J.D1.steps_of(raw[i]); Dt = (steps[-2]["dx"] or "").strip() if len(steps) >= 2 else ""
    if not Dt:
        cause = "NO_PHYSICIAN_JUDGMENT_TEXT"
    else:
        evs = X.extract(Dt, "", "doc")
        dz = [e for e in evs if e.concept_type in ("disease", "finding") and e.assertion_status != "ABSENT"]
        if not evs:
            cause = "EXTRACTION_FAILED(no_concept)"
        elif not dz:
            cause = "NO_DISEASE_OR_FINDING_CONCEPT(" + ",".join(sorted({e.concept_type for e in evs})) + ")"
        elif all(e.sense_status == "AMBIGUOUS" for e in dz):
            cause = "AMBIGUOUS_ONLY"
        elif all(e.assertion_status in ("UNCERTAIN",) for e in dz):
            cause = "UNCERTAIN_ONLY"
        else:
            cause = "OTHER"
    res["cause"][cause] += 1
    eng.doctor_link = "prefer_kb2"
    P = eng.prepare({"case_id": i, "documents": [{"text": "x"}], "doctor": {"hypotheses": [{"text": Dt}]}, "setting": "INPT"}) if Dt else {"doctor": []}
    linked = bool(P["doctor"])
    res["fixed_by_prefer_kb2"] += linked
    res["detail"].append({"id": i, "cause": cause, "dt_len": len(Dt), "linked_kb2": linked, "kb2_names": [K.name(d)[:40] for d in P["doctor"]], "dt": Dt[:80]})
res["cause"] = dict(res["cause"])
(HERE / "outputs/s8_litdedup_dev/nodoc_classify.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps({k: res[k] for k in ("n", "cause", "fixed_by_prefer_kb2")}, ensure_ascii=False))
for d in res["detail"]: print(d["cause"], d["linked_kb2"], "|", d["dt"], "→", d["kb2_names"])

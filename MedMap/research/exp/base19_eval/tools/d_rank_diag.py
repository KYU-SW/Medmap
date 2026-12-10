"""D 순위 원인 분리(DiagBench 공개 DEV 60 사례, 집계만): 정답 성분이 후보에 있으나 순위 밖인 사례에서 상위 10 후보 대 정답 후보의 특성 비교."""
import json, sys, statistics as S
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]; EXP = HERE.parent
for p in ("base19_engine", "base19_engine/extract", "base17_eval/tools"): sys.path.insert(0, str(EXP / p))
import engine_b19 as EN, knowledge_b19 as K, d2_judge as J
truth = [json.loads(x) for x in (EXP / "base18_eval/outputs/g/multidx_truth_public.jsonl").read_text().splitlines()]
raw = {}
for src in ("PMCOA", "MTSamples"): raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
eng = EN.MedMapEngine(use_criteria=False)
feat = {"top": [], "ans": []}; why = {"ans_not_in_strong": 0, "ans_no_support": 0, "ans_ranked_low": 0, "n": 0}
def f(c, P):
    cp = P["comp"].get(c) or {"support": [], "numeric": {}, "n_prof": len(K.disease_profile(c))}
    nv = eng.prior.count("MIMIC4_INPT", c)[0]
    return {"prior0": nv == 0, "log_nvis": round(__import__("math").log(nv + 0.5), 2), "n_prof": cp.get("n_prof", 0), "n_sup": len(cp["support"]),
            "sup_grade": sum(g for _, g, _, _ in cp["support"]), "n_num": len(cp["numeric"])}
for t in [x for x in truth if x["split"] == "DEV"][:80]:
    c = raw.get(t["note_id"]); steps = J.D1.steps_of(c) if c else []
    comps = [x for x in t["components"] if x["dis"]]
    if len(steps) < 2 or not comps: continue
    inp = {"case_id": "d", "documents": [{"text": c["case_summary"]}] + [{"text": s["result"]} for s in steps[:-1]], "doctor": {"hypotheses": []}, "setting": "INPT"}
    P = eng.prepare(inp); out = eng.finish(P, inp, rank_mode="prior_capped")
    ans = [a for a in P["routes"] if any(set(cc["dis"]) & set(K.equiv(a)) for cc in comps)]
    if not ans: continue
    why["n"] += 1
    rk = [out["ranked"].index(a) for a in ans if a in out["ranked"]]
    if rk and min(rk) < 10: continue
    strong = [a for a in ans if a in P["comp"]]
    if not strong: why["ans_not_in_strong"] += 1; continue
    if not any(P["comp"][a]["support"] for a in strong): why["ans_no_support"] += 1
    else: why["ans_ranked_low"] += 1
    feat["ans"] += [f(a, P) for a in strong[:1]]
    feat["top"] += [f(x, P) for x in out["ranked"][:10]]
def summ(L):
    return {k: (round(S.mean([x[k] for x in L]), 3) if L else None) for k in ("prior0", "log_nvis", "n_prof", "n_sup", "sup_grade", "n_num")}
res = {"cases_with_answer_in_candidates": why["n"], "answer_not_top10_breakdown": why, "top10_features": summ(feat["top"]), "answer_features": summ(feat["ans"])}
(HERE / "outputs/d_rank").mkdir(parents=True, exist_ok=True); (HERE / "outputs/d_rank/rank_diag_dev.json").write_text(json.dumps(res, indent=1)); print(json.dumps(res))

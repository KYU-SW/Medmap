"""BASE-19 S8-A — DiagBench 공개(PMC·MTSamples) 독립 MedMap 엔진 평가 (외부 모델 출력 미사용, 2026-12-04).

입력(사례마다, 마지막 진단 직전 단계 기준 — BASE-18 g1 과 같은 정보 시점):
  documents = 사례 요약 + 마지막 진단 직전까지 기록된 단계별 검사 결과 · doctor = 그 단계의 기록된 판단 D_t(재구성 경로 — 실제 실시간 의사 기록 아님)
  setting = INPT(사례 보고 — 환자군 불명, 기록 빈도는 MIMIC-IV 입원 '이식 추정'으로 표시)
정답 = 최종 진단(BASE-18 g0 r2 성분 분해: 성분별 CUI 는 d1 사전 연결 — 정답 쪽 연결 한계 있음) — 평가에만.
지표:
  C 후보 생성  성분 포함률(전체 후보·상위 1/3/5/10/20/50), 평균 후보 수 · 복합질환 빠진 성분(의사 판단에 없는 성분) 포함률
  F 판단 검토  D_t 가 최종과 불일치(v3 엄격 판정)인 사례를 NEEDS_CHECK/OPPOSE 로 표시했는가 — 민감도·표시율·정밀도 + 같은 표시율 단계 기준선
비교 기준선(같은 사례·같은 정보): OLD_G1 = BASE-18 g1 후보(양성 소견 → DisMech 표현형 일치 수, s0_reachability 와 같은 정의) · B19_NOPRIOR = 기록 빈도 끈 엔진.
출력: outputs/s8/diagbench_eval.json (집계) · local 아님(공개 자료), 사례별 행은 outputs/s8/diagbench_rows.jsonl(공개 사례 ID·숫자만)
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base19_engine"))
sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
TRUTH = EXP / "base18_eval" / "outputs" / "g" / "multidx_truth_public.jsonl"
KS = (1, 3, 5, 10, 20, 50)
_ENG = {}


import os
LAMS = [0.0, 0.1, 0.25, 0.5, 1.0]
VARIANTS = {f"w{l}": dict(use_prior=True, rank_mode="weighted", lam=l) for l in LAMS} if os.environ.get("B19_LAMBDA_GRID") else {"nf": dict(use_prior=True, rank_mode="numeric_first"), "ef": dict(use_prior=True, rank_mode="evidence_first"),
            "pc": dict(use_prior=True, rank_mode="prior_capped"), "off": dict(use_prior=False, rank_mode="numeric_first")}
TAGS = list(VARIANTS)


def _init():
    import engine_b19 as EN
    _ENG["eng"] = EN.MedMapEngine(cand_limit=60, use_prior=True)


def comp_hit(cids, comp, K, J):
    for i, c in enumerate(cids):
        eq = K.equiv(c)
        if set(comp["dis"]) & set(eq):
            return i
        if J.dx_match_v3(K.name(c), comp["text"]):
            return i
    return None


def one(args):
    try:
        return _one(args)
    except Exception as e:  # noqa: BLE001 — 공개 자료: 사례 ID 와 예외를 기록하고 계속(제한 자료 경로에는 쓰지 않음)
        import traceback
        return {"id": args[0], "split": args[1]["split"], "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-1500:]}


def _one(args):
    nid, t, case = args
    import d2_judge as J
    import knowledge_b19 as K
    steps = J.D1.steps_of(case)
    if len(steps) < 2:
        return None
    Dt = steps[-2]["dx"]
    docs = [{"text": case.get("case_summary", "")}] + [{"text": s["result"]} for s in steps[:-1]]
    inp = {"case_id": nid, "documents": docs, "doctor": {"hypotheses": [{"text": Dt}]}, "setting": "INPT"}
    row = {"id": nid, "split": t["split"], "multi": t["is_multi"], "consistent": bool(J.dx_match_v3(Dt, case.get("diagnosis_results", "")))}
    comps = [x for x in t["components"] if x["dis"]] or [{"text": t["final"], "dis": []}]
    t0 = time.time()
    prep = _ENG["eng"].prepare(inp)
    row["prep_sec"] = round(time.time() - t0, 2)
    for tag in TAGS:
        t0 = time.time()
        if "lam" in VARIANTS[tag]:
            _ENG["eng"].prior_lambda = VARIANTS[tag]["lam"]
        out = _ENG["eng"].finish(prep, inp, rank_mode=VARIANTS[tag]["rank_mode"], use_prior=VARIANTS[tag]["use_prior"])
        ranked = out["ranked"]
        row[f"{tag}_sec"] = round(time.time() - t0, 2)
        row[f"{tag}_n_cand_ranked"] = len(ranked)
        row[f"{tag}_n_cand_all"] = len(out["all_candidates"])
        row[f"{tag}_comp_rank"] = [comp_hit(ranked, c, K, J) for c in comps]
        row[f"{tag}_comp_in_all"] = [comp_hit(out["all_candidates"], c, K, J) is not None for c in comps]
        dset = out["doctor_cids"]
        row[f"{tag}_comp_in_doctor"] = [comp_hit(dset, c, K, J) is not None for c in comps]
        row[f"{tag}_review"] = out["review"].get("state")
        row[f"{tag}_doctor_rank"] = ranked.index(dset[0]) if dset and dset[0] in ranked else None
        row[f"{tag}_nq_numeric"] = sum(q["mode"] == "NUMERIC_MEDMAP" for q in out["questions"])
        row[f"{tag}_trace"] = [(s["step"], s["n_out"]) for s in out["trace"]]
    return row


def main(limit=None, workers=2):
    import d2_judge as J
    truth = [json.loads(x) for x in TRUTH.read_text().splitlines()]
    raw = {}
    for src in ("PMCOA", "MTSamples"):
        raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
    jobs = [(t["note_id"], t, raw[t["note_id"]]) for t in truth if t["note_id"] in raw and (not os.environ.get("B19_DEV_ONLY") or t["split"] == "DEV")]
    if limit:
        jobs = jobs[:limit]
    out_dir = HERE / "outputs" / (os.environ.get("B19_OUT") or "s8")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, errs = [], []
    import extractor_b19 as X  # 부모에서 용어 사전 1회 적재 → fork 후 자식 공유(메모리 절약)
    X.lexicon()
    import labs_b19 as LBm
    LBm.text_lexicon()
    with Pool(workers, initializer=_init) as pool, open(out_dir / "diagbench_rows.jsonl", "w") as fo:
        for i, r in enumerate(pool.imap_unordered(one, jobs, chunksize=2)):
            if r and "error" in r:
                errs.append(r)
                fo.write(json.dumps(r) + "\n")
            elif r:
                rows.append(r)
                fo.write(json.dumps(r) + "\n")
            if i % 50 == 0:
                print("done", i, time.strftime("%H:%M:%S"), flush=True)
    (out_dir / "errors.json").write_text(json.dumps({"n_errors": len(errs), "errors": errs[:20]}, ensure_ascii=False, indent=1))
    summarize(rows, out_dir)


def summarize(rows, out_dir):
    res = {"doc": __doc__.split("출력:")[0].strip(), "n_cases": len(rows), "splits": {}}
    for sp in ("DEV", "EVAL", "ALL"):
        R = [r for r in rows if sp == "ALL" or r["split"] == sp]
        if not R:
            continue
        S = {}
        for tag in TAGS:
            ranks = [x for r in R for x in r[f"{tag}_comp_rank"]]
            miss = [x for r in R if r["multi"] for x, indoc in zip(r[f"{tag}_comp_rank"], r[f"{tag}_comp_in_doctor"]) if not indoc]
            S[tag] = {"components": len(ranks), "recall@K": {k: round(float(np.mean([x is not None and x < k for x in ranks])), 4) for k in KS},
                      "recall_ranked_all": round(float(np.mean([x is not None for x in ranks])), 4),
                      "recall_all_candidates(incl. weak lit)": round(float(np.mean([x for r in R for x in r[f"{tag}_comp_in_all"]])), 4),
                      "mean_ranked": round(float(np.mean([r[f"{tag}_n_cand_ranked"] for r in R])), 1),
                      "mean_all_candidates": round(float(np.mean([r[f"{tag}_n_cand_all"] for r in R])), 1),
                      "multi_missing_components": len(miss),
                      "multi_missing_recall@K": {k: round(float(np.mean([x is not None and x < k for x in miss])), 4) if miss else None for k in KS},
                      "sec_mean": round(float(np.mean([r[f"{tag}_sec"] for r in R])), 2)}
            y = np.array([not r["consistent"] for r in R])
            fl = np.array([r[f"{tag}_review"] in ("NEEDS_CHECK", "OPPOSE") for r in R])
            S[tag]["review"] = {"inconsistent_rate": round(float(y.mean()), 4), "flag_rate": round(float(fl.mean()), 4),
                                "sensitivity": round(float(fl[y].mean()), 4) if y.any() else None,
                                "flag_on_consistent": round(float(fl[~y].mean()), 4) if (~y).any() else None,
                                "precision": round(float(y[fl].mean()), 4) if fl.any() else None,
                                "states": dict(Counter(r[f"{tag}_review"] for r in R))}
        res["splits"][sp] = S
    (out_dir / "diagbench_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({sp: {t: {k: v for k, v in s.items() if k in ("recall@K", "multi_missing_recall@K", "mean_ranked", "review")} for t, s in S_.items()}
                      for sp, S_ in res["splits"].items()}, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    lim = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "0" else None
    main(limit=lim, workers=int(sys.argv[2]) if len(sys.argv) > 2 else 2)

"""87회차 실제 자료 실행기. 사용: python real87/run_real87.py <split: dev|eval> <mode: FULL|LIMITED> <n_per_dz 또는 0=전체> <shard k> <shards K> <tag>
체류별 결과 → local_protected/real87_<tag>_<split>_<mode>_<k>.jsonl (코드·판정만, 원문 없음). 이어서 실행 가능(이미 끝난 체류는 건너뜀).
화면 출력 = 진행 숫자만."""
import json, os, sys, time, traceback
from pathlib import Path
for _k, _v in (("MEDMAP_EXHAUSTIVE_BACKEND", "off"), ("MEDMAP_SUFFICIENT_BACKEND", "vector"), ("MEDMAP_LOGIC_CACHE", "1"), ("MEDMAP_WORKER_LEAN", "1"),
               ("MEDMAP_WORKER_LEAN2", "1"), ("MEDMAP_WORKER_CACHE", "1"), ("MEDMAP_SPEECH_NLU", "0")):
    os.environ.setdefault(_k, _v)
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
import polars as pl  # noqa: E402
from real87 import build_cases87 as B  # noqa: E402
from jv import pipeline as P  # noqa: E402


def summarize(r):
    run, ax = r["run"], r["axes"]
    crit = (run.get("criteria") or [{}])[0] if isinstance(run.get("criteria"), list) else None
    return {"stage": ax["STAGE"].get("verdict"), "criteria_state": ax["STAGE"].get("criteria_state"), "support": ax["SUPPORT"].get("status"),
            "refuting": bool(ax["SUPPORT"].get("refuting_present")), "fact": ax["FACT"].get("status"),
            "alts": [a.get("disease") for a in (run.get("alternatives") or [])], "comorb": [a.get("disease") for a in (run.get("comorbidity") or [])],
            "states": run.get("states"), "n_questions": len(r["plan"].get("questions") or []), "n_tests": len(r["plan"].get("tests") or []),
            "claim_errors": len(r["claim_errors"]), "contract_violations": len(r["contract_violations"])}


def main():
    split, mode, n, k, K, tag = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    S = B.Store()
    co = S.co.filter(pl.col("eval87") == (split == "eval")).sort("stay_id")
    if n:
        co = pl.concat([g.head(n) for _, g in co.group_by("ed_dz", maintain_order=True)])
    rows = [r for i, r in enumerate(co.iter_rows(named=True)) if i % K == k]
    out = H / f"local_protected/real87_{tag}_{split}_{mode}_{k}.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(l)["stay_id"] for l in out.read_text().splitlines() if l.strip()}
    t0, n_ok, n_err = time.time(), 0, 0
    with out.open("a") as f:
        for i, r in enumerate(rows):
            if r["stay_id"] in done:
                continue
            rec = {"stay_id": r["stay_id"], "subject_id": r["subject_id"], "ed_dz": r["ed_dz"], "admitted": r["hadm_id"] is not None,
                   "final_dz": r["final_dz"], "final_dz_sens": r.get("final_dz_sens"), "n_dx_rows": r.get("n_dx_rows"), "mode": mode}
            try:
                case, info = B.build(S, r, mode)
                rec["inputs"] = info["n"]
                rec["input_codes"] = sorted({o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("vital") or o.get("disease_code") or "?" for o in case["observations"]})
                ts = time.perf_counter()
                res = P.verify_full(case, policy="T2")
                rec["ms"] = (time.perf_counter() - ts) * 1000
                rec.update(summarize(res))
                n_ok += 1
            except Exception as e:  # noqa: BLE001
                rec["error"] = type(e).__name__
                rec["error_where"] = traceback.extract_tb(e.__traceback__)[-1].name
                n_err += 1
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            f.flush()
            if (i + 1) % 50 == 0:
                print(f"{i+1}/{len(rows)} ok {n_ok} err {n_err} {time.time()-t0:.0f}s", flush=True)
    print(f"DONE {len(rows)} ok {n_ok} err {n_err} {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()

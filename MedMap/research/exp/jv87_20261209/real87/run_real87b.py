"""87회차 사후 실행기(FULL + derive87 사후 추가 관찰). 고정 파일(run_real87·build_cases87)은 수정하지 않고 가져다 씀.
사용: python real87/run_real87b.py <split> <n> <k> <K> <tag>  — 결과 local_protected/real87_<tag>_<split>_FULL2_<k>.jsonl"""
import json, sys, time, traceback
from datetime import datetime
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
import polars as pl  # noqa: E402
from real87 import run_real87 as R, build_cases87 as B, derive87 as D  # noqa: E402
from jv import pipeline as P  # noqa: E402


def main():
    split, n, k, K, tag = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    S = B.Store()
    pts = pl.read_csv(B.HOSP / "patients.csv.gz", infer_schema_length=0, columns=["subject_id", "anchor_age", "anchor_year"])
    age_of = {r["subject_id"]: (int(r["anchor_age"]), int(r["anchor_year"])) for r in pts.iter_rows(named=True)}
    co = S.co.filter(pl.col("eval87") == (split == "eval")).sort("stay_id")
    if n:
        co = pl.concat([g.head(n) for _, g in co.group_by("ed_dz", maintain_order=True)])
    rows = [r for i, r in enumerate(co.iter_rows(named=True)) if i % K == k]
    out = H / f"local_protected/real87_{tag}_{split}_FULL2_{k}.jsonl"
    done = {json.loads(l)["stay_id"] for l in out.read_text().splitlines() if l.strip()} if out.exists() else set()
    t0, ok, err = time.time(), 0, 0
    with out.open("a") as f:
        for i, r in enumerate(rows):
            if r["stay_id"] in done:
                continue
            rec = {"stay_id": r["stay_id"], "subject_id": r["subject_id"], "ed_dz": r["ed_dz"], "admitted": r["hadm_id"] is not None, "final_dz": r["final_dz"], "mode": "FULL2"}
            try:
                case, info = B.build(S, r, "FULL")
                a = age_of.get(r["subject_id"])
                age = a[0] + (datetime.fromisoformat(r["intime"]).year - a[1]) if a else None
                rec["derived"] = D.add_derived(case, age)
                rec["inputs"] = info["n"]
                ts = time.perf_counter()
                res = P.verify_full(case, policy="T2")
                rec["ms"] = (time.perf_counter() - ts) * 1000
                rec.update(R.summarize(res))
                ok += 1
            except Exception as e:  # noqa: BLE001
                rec["error"], rec["error_where"] = type(e).__name__, traceback.extract_tb(e.__traceback__)[-1].name
                err += 1
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n"); f.flush()
            if (i + 1) % 50 == 0:
                print(f"{i+1}/{len(rows)} ok {ok} err {err} {time.time()-t0:.0f}s", flush=True)
    print(f"DONE {len(rows)} ok {ok} err {err} {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()

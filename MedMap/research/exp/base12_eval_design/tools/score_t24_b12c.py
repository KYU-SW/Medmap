"""BASE-12C T24 채점(집계만 출력). ai_env python.
  score_t24_b12c.py --split DEV --part A --methods FLAT M10B [M12]
지표: 1차 집단(이전 CKD·HF, 이전 AKI 없음)의 새 AKI 후보 포함률·특이도·정밀도·100입원당 경고 수, M10A 확정도 따로.
CI = 환자 군집 붓스트랩 2,000(seed 20261203), 방법 간 차이는 같은 재표집에서 쌍 비교."""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected"


def m(rows, key):
    tp = sum(1 for r in rows if r[key] and r["y"])
    fp = sum(1 for r in rows if r[key] and not r["y"])
    pos = sum(r["y"] for r in rows)
    neg = len(rows) - pos
    return {"n": len(rows), "pos": pos, "tp": tp, "fp": fp, "sens": tp / pos if pos else None, "spec": (neg - fp) / neg if neg else None,
            "ppv": tp / (tp + fp) if tp + fp else None, "alerts_per_100": 100 * (tp + fp) / len(rows) if rows else None}


def boot(by_s, fn, n=2000, seed=20261203):
    rnd = random.Random(seed)
    subs = sorted(by_s)
    vals = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in by_s[s]]
        v = fn(smp)
        if v is not None:
            vals.append(v)
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)] if vals else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--part", default=None)
    ap.add_argument("--methods", nargs="+", required=True)
    a = ap.parse_args()
    ref = pl.read_parquet(LP / f"t24_{a.split}_ref.parquet")
    if a.part:
        ref = ref.filter(pl.col("part") == a.part)
    y = dict(zip(ref["hadm_id"], ref["aki_pos"]))
    grp = dict(zip(ref["hadm_id"], ref["prior_chronic"]))
    tag = f"{a.split}{'_' + a.part if a.part else ''}"
    P = {}
    for me in a.methods:
        P[me] = {json.loads(l)["hadm_id"]: json.loads(l) for l in (LP / f"pred_{tag}_{me}.jsonl").read_text(encoding="utf-8").splitlines()}
    hs = [h for h in y if all(h in P[me] for me in a.methods)]
    rows = []
    for h in hs:
        r = {"h": h, "s": P[a.methods[0]][h]["subject_id"], "y": bool(y[h]), "g": grp[h]}
        for me in a.methods:
            r[me] = bool(P[me][h]["aki_alert"])
            if me == "M10B":
                r["M10A"] = bool(P[me][h].get("aki_confirm"))
        rows.append(r)
    keys = [k for k in ("FLAT", "M10A", "M10B", "M12") if k in rows[0]]
    by_s = defaultdict(list)
    for r in rows:
        by_s[r["s"]].append(r)
    out = {"split": tag, "n_adm": len(rows), "n_subj": len(by_s), "methods": {}, "subgroups": {}, "paired_diff_sens": {}}
    for k in keys:
        out["methods"][k] = {**m(rows, k), "ci_sens": boot(by_s, lambda x, k=k: m(x, k)["sens"]), "ci_alerts_per_100": boot(by_s, lambda x, k=k: m(x, k)["alerts_per_100"])}
    for name, f in (("prior_CKD", lambda r: "CKD" in r["g"]), ("prior_HF", lambda r: "HF" in r["g"])):
        sub = [r for r in rows if f(r)]
        out["subgroups"][name] = {k: m(sub, k) for k in keys}
    for k1, k2 in (("M12", "M10B"), ("M12", "FLAT"), ("M10B", "FLAT"), ("M10B", "M10A")):
        if k1 in keys and k2 in keys:
            out["paired_diff_sens"][f"{k1}-{k2}"] = {"diff": m(rows, k1)["sens"] - m(rows, k2)["sens"],
                                                    "ci": boot(by_s, lambda x: (m(x, k1)["sens"] or 0) - (m(x, k2)["sens"] or 0))}
    p = HERE / "outputs" / f"score_t24_{tag}_{'_'.join(a.methods)}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out["methods"].items():
        print(k, {x: (round(v[x], 3) if isinstance(v[x], float) else v[x]) for x in ("n", "pos", "tp", "fp", "sens", "spec", "ppv", "alerts_per_100")}, v["ci_sens"])
    print(json.dumps(out["paired_diff_sens"], ensure_ascii=False))


if __name__ == "__main__":
    main()

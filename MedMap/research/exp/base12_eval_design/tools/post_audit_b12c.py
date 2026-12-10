"""BASE-12C 사후 감사 분석(읽기 전용, 사후 기술 분석 — 규칙·임계값 변경 없음, 시험군 재실행 없음).
저장된 예측 파일(m10b_aki_alert·m12.r1·m12.r2_excluded)로 다시 채점만 한다. 출력: outputs/post_audit_b12c.json(집계만)."""
from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected"
SEED = 20261203


def load(tag, method):
    return {json.loads(l)["hadm_id"]: json.loads(l) for l in (LP / f"pred_{tag}_{method}.jsonl").read_text(encoding="utf-8").splitlines()}


def met(rows, k):
    pos = sum(r["y"] for r in rows)
    al = [r for r in rows if r[k]]
    tp = sum(r["y"] for r in al)
    return {"n": len(rows), "pos": pos, "tp": tp, "fp": len(al) - tp, "sens": tp / pos if pos else None,
            "ppv": tp / len(al) if al else None, "alerts_per_100": 100 * len(al) / len(rows) if rows else None}


def boot_diff(rows, k1, k2, n=2000):
    by = defaultdict(list)
    for r in rows:
        by[r["s"]].append(r)
    subs = sorted(by)
    rnd = random.Random(SEED)
    v = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in by[s]]
        a, b = met(smp, k1)["sens"], met(smp, k2)["sens"]
        if a is not None and b is not None:
            v.append(a - b)
    v.sort()
    return [round(v[int(0.025 * len(v))], 4), round(v[int(0.975 * len(v)) - 1], 4)]


def rows_for(split, part):
    ref = pl.read_parquet(LP / f"t24_{split}_ref.parquet")
    if part:
        ref = ref.filter(pl.col("part") == part)
    tag = f"{split}{'_' + part if part else ''}"
    m12, fl = load(tag, "M12"), load(tag, "FLAT")
    prior = json.loads((LP / f"t24_{split}_prior.json").read_text(encoding="utf-8"))
    out = []
    for h, s, y, pc in ref.select("hadm_id", "subject_id", "aki_pos", "prior_chronic").iter_rows():
        p = m12[h]
        m10b, r1, r2 = bool(p["m10b_aki_alert"]), bool(p["m12"]["r1"]), bool(p["m12"]["r2_excluded"])
        out.append({"h": h, "s": s, "y": bool(y), "g": pc, "esrd": bool(prior.get(h)), "M10A": bool(p["aki_confirm"]), "M10B": m10b,
                    "R1only": m10b or r1, "R2only": m10b and not r2, "M12": bool(p["aki_alert"]), "FLAT": bool(fl[h]["aki_alert"]),
                    "flat_error": "flat_error" in fl[h], "r1_new": r1 and not m10b, "ratio": p["m12"]["r1_presumed_ratio"]})
    return out


def baseline_age(split, hs):
    """R1 로 새로 추가된 입원: 판단 창 안 최신 SCr 시점에서 본 '7일보다 오래된 최저값'의 경과 일수, 최근 7일보다 오래된 가장 최근 값 대비 비율(입력 파일에서)."""
    want = set(hs)
    ages, ratio_recent = [], []
    for ln in (LP / f"t24_{split}_req.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(ln)
        if x["hadm_id"] not in want:
            continue
        T = datetime.fromisoformat(x["req"]["as_of"])
        scr = sorted((datetime.fromisoformat(l["collected_at"]), l["value"]) for l in x["req"]["labs"]
                     if l["test"] == "SCR" and str(l.get("unit") or "").lower() == "mg/dl" and l["value"] > 0)
        idx = [v for t, v in scr if t >= T - timedelta(days=7)]
        if not idx:
            continue
        tmax = max(t for t, v in scr if t >= T - timedelta(days=7))
        older = [(t, v) for t, v in scr if tmax - t > timedelta(days=7)]
        if not older:
            continue
        tmin, vmin = min(older, key=lambda z: z[1])
        ages.append((tmax - tmin).days)
        tr, vr = max(older)
        ratio_recent.append(max(idx) / vr)
    ages.sort()
    q = lambda a, f: a[int(f * (len(a) - 1))] if a else None  # noqa: E731
    return {"n": len(ages), "baseline_age_days_p25_p50_p75": [q(ages, .25), q(ages, .5), q(ages, .75)],
            "pct_baseline_older_than_90d": sum(a > 90 for a in ages) / len(ages) if ages else None,
            "pct_baseline_older_than_365d": sum(a > 365 for a in ages) / len(ages) if ages else None,
            "pct_ratio_vs_most_recent_older_value_ge_1_5": sum(r >= 1.5 for r in ratio_recent) / len(ratio_recent) if ratio_recent else None}


def main():
    res = {"note": "사후 기술 분석 — 규칙·임계값 변경 없음. 시험군 재실행 없음(저장된 예측 재채점). 확인 실험이 아님."}
    for split, part in (("DEV", "A"), ("DEV", "B"), ("TEST", None)):
        tag = f"{split}{'_' + part if part else ''}"
        rows = rows_for(split, part)
        d = {k: met(rows, k) for k in ("FLAT", "M10A", "M10B", "R1only", "R2only", "M12")}
        d["diff_vs_M10B"] = {k: {"diff": met(rows, k)["sens"] - met(rows, "M10B")["sens"], "ci": boot_diff(rows, k, "M10B")} for k in ("R1only", "R2only", "M12")}
        es = [r for r in rows if r["esrd"]]
        d["r2_esrd"] = {"esrd_admissions": len(es), "esrd_aki_pos": sum(r["y"] for r in es), "m10b_alerts_removed": sum(r["M10B"] for r in es),
                        "m10b_tp_removed": sum(r["M10B"] and r["y"] for r in es), "r1_alerts_suppressed": sum(r["r1_new"] for r in es),
                        "r1_tp_suppressed": sum(r["r1_new"] and r["y"] for r in es)}
        new = [r for r in rows if r["r1_new"] and not r["esrd"]]
        d["r1_added"] = {"alerts": len(new), "tp": sum(r["y"] for r in new), "ppv": sum(r["y"] for r in new) / len(new) if new else None,
                         **baseline_age(split, [r["h"] for r in new])}
        d["flat_errors"] = {"n": sum(r["flat_error"] for r in rows), "of_which_aki_pos": sum(r["flat_error"] and r["y"] for r in rows)}
        res[tag] = d
    # DEV-A/B 환자 중복
    ref = pl.read_parquet(LP / "t24_DEV_ref.parquet")
    a = set(ref.filter(pl.col("part") == "A")["subject_id"])
    b = set(ref.filter(pl.col("part") == "B")["subject_id"])
    rb = [r for r in rows_for("DEV", "B") if r["s"] not in a]
    res["dev_overlap"] = {"devA_subjects": len(a), "devB_subjects": len(b), "overlap_subjects": len(a & b),
                          "devB_admissions_from_overlap": ref.filter((pl.col("part") == "B") & pl.col("subject_id").is_in(list(a & b))).height,
                          "devB_nonoverlap": {k: met(rb, k) for k in ("M10B", "M12")},
                          "devB_nonoverlap_diff": {"diff": met(rb, "M12")["sens"] - met(rb, "M10B")["sens"], "ci": boot_diff(rb, "M12", "M10B")}}
    # 새 시험군 후보(TEST2): DEV 중 이번에 쓰지 않은 환자
    adm = pl.read_parquet(LP / "admissions_b12c.parquet")
    used = set(ref["subject_id"])
    pool = adm.filter((pl.col("split") == "DEV") & ~pl.col("subject_id").is_in(list(used)) &
                      (pl.col("prior_chronic").str.contains("CKD") | pl.col("prior_chronic").str.contains("HF")))
    res["test2_candidate_pool"] = {"rule": "DEV 분할 중 BASE-12C DEV 표본(3,000입원)에 쓰인 환자를 뺀 환자 — 이전 CKD·HF 보유 입원(성인 필터·이전 AKI 제외 전)",
                                   "subjects": pool["subject_id"].n_unique(), "admissions": pool.height,
                                   "admissions_with_current_aki_code": pool.filter(pl.col("current_dx").str.contains("AKI")).height}
    (HERE / "outputs/post_audit_b12c.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for t in ("DEV_A", "DEV_B", "TEST"):
        print(t, {k: (round(v["sens"], 3), round(v["alerts_per_100"], 1)) for k, v in res[t].items() if isinstance(v, dict) and "sens" in v})
        print("  diff", {k: (round(v["diff"], 3), v["ci"]) for k, v in res[t]["diff_vs_M10B"].items()})
        print("  r2", res[t]["r2_esrd"]); print("  r1", res[t]["r1_added"]); print("  flat", res[t]["flat_errors"])
    print(json.dumps(res["dev_overlap"], ensure_ascii=False)[:600]); print(res["test2_candidate_pool"])


if __name__ == "__main__":
    main()

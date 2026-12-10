"""BASE-12F F2 채점(DEV2, ai_env). 입력: f1_{A,B}.jsonl(분해 예측) + BASE-12E req·ref(읽기 전용).
방법:
  M10B · KNOWN_NOSTRUCT(정보만) · B11F · B11F-<제거> · B11F-noknown
  G_CKD  = M10B ∪ (DERIVED:SCR_GE_1_5X_PRIOR_BASELINE PRESENT ∧ 기존 CKD)   — B11F 가 쓰는 같은 literal 을 CKD 환자에만 켠 단순 규칙
  G_ALL  = M10B ∪ (같은 literal PRESENT)                                     — 모든 환자
  NHS    = NHS England AKI 경고 알고리즘(부분 구현: UKKA Best Practice Guidance 2024 부록 A 흐름도 구조 + 2차 문헌 수치) — T 이전 결과만, 성인
  FLAT   = BASE-12E FLAT(θ1.5)
정답: kdigo_a(이미 있는 AKI, 탐지 과제 — 입력과 일부 순환) · kdigo_b(T 이후 발생, 예측 과제 — 입력과 독립) · icd · uo_a(ICU).
같은 경고량: B11F 와 각 대조군의 경고 집합 겹침·불일치 양성 수, 그리고 정의된 단계가 있는 방법은 B11F 경고량에 맞춘 동작점(DEV2-A 에서 결정)."""
from __future__ import annotations

import json
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
E = HERE.parent / "base12e_aki/local_protected"
LP = HERE / "local_protected"
SEED = 20261205
ABL = ("scope", "contra", "temporal", "relation", "refute")


def ts(s):
    return datetime.fromisoformat(s)


def nhs_alert(scr, es, T):
    """NHS: 각 지표 SCr(채취 ∈ [es, T]) 마다 RV1 = 이전 0–7일 최저, RV2 = 이전 8–365일 중앙값, 비 = 큰 쪽.
    비 ≥1.5 → 경고(단계 1/2/3, 성인 SCr > 354 µmol/L(4.0 mg/dL) 이면 3). 비 <1.5 이면 48시간 안 최저 대비 D > 26 µmol/L(0.294 mg/dL) → 1단계.
    1년 안 이전 결과 없음 → 경고 없음(표시만). 반환 (경고 여부, 최대 단계, 최대 비)."""
    best, rmax = 0, 0.0
    for t, v in scr:
        if t < es or t > T:
            continue
        prev = [(s, u) for s, u in scr if timedelta(0) < t - s <= timedelta(days=365)]
        if not prev:
            continue
        rv1 = [u for s, u in prev if t - s <= timedelta(days=7)]
        rv2 = [u for s, u in prev if timedelta(days=7) < t - s <= timedelta(days=365)]
        ratios = ([v / min(rv1)] if rv1 else []) + ([v / statistics.median(rv2)] if rv2 else [])
        r = max(ratios) if ratios else 0.0
        rmax = max(rmax, r)
        if r >= 1.5:
            st = 3 if (r >= 3 or v > 4.0) else 2 if r >= 2 else 1
        else:
            w48 = [u for s, u in prev if t - s <= timedelta(hours=48)]
            st = 1 if w48 and v - min(w48) > 0.294 else 0
        best = max(best, st)
    return best > 0, best, rmax


def load(part):
    f1 = {json.loads(l)["hadm_id"]: json.loads(l) for l in (LP / f"f1_{part}.jsonl").read_text(encoding="utf-8").splitlines()}
    meta = {r["hadm_id"]: r for r in pl.read_parquet(E / "ref_meta.parquet").filter(pl.col("part") == part).iter_rows(named=True)}
    kd = {r["hadm_id"]: r for r in pl.read_parquet(E / f"ref_kdigo_{part}.parquet").iter_rows(named=True)}
    rows = []
    for ln in (E / f"req_{part}.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(ln)
        h = x["hadm_id"]
        p, m, k = f1[h], meta[h], kd[h]
        if p.get("blocked"):
            continue
        T, adm, es = ts(x["req"]["as_of"]), ts(x["aux"]["admit"]), ts(x["req"]["encounter_start"])
        scr = sorted((ts(l["collected_at"]), l["value"]) for l in x["req"]["labs"] if l["test"] == "SCR" and str(l.get("unit") or "").lower() == "mg/dl")
        stay = [(t, v) for t, v in scr if t >= min(es, adm - timedelta(hours=24))]
        abs48 = any(timedelta(0) < t - s <= timedelta(hours=48) and v - u >= 0.3 - 1e-9 for t, v in stay for s, u in scr)
        fr = 0.0
        for t, v in stay:
            pv = [u for s, u in scr if timedelta(0) < t - s <= timedelta(days=7)]
            if pv:
                fr = max(fr, v / min(pv))
        na, nst, nr = nhs_alert(scr, min(es, adm - timedelta(hours=24)), T)
        dr = p.get("derived_ratio") == "PRESENT"
        ckd = m["known_ckd"]
        r = {"h": h, "s": x["subject_id"], "y": bool(k["kdigo_a"]), "y_b": bool(k["kdigo_b"]), "y_icd": bool(m["icd_aki"]), "uo_ev": bool(k["uo_evaluable"]), "y_uo": bool(k["uo_a"]),
             "ckd": ckd, "hf": m["known_hf"], "dial": m["dialysis_flag"],
             "M10B": p["M10B"], "KNOWN_NOSTRUCT": p["KNOWN_NOSTRUCT"], "B11F": p["B11F"], "B11F-noknown": p["B11F-noknown"],
             **{f"B11F-{a}": p[f"B11F-{a}"] for a in ABL},
             "G_CKD": p["M10B"] or (dr and ckd), "G_ALL": p["M10B"] or dr, "NHS": na, "NHS_ge2": nst >= 2, "FLAT": abs48 or fr >= 1.5,
             "b11f_tier": (p.get("b11f_aki") or {}).get("tier"), "b11f_contra": bool((p.get("b11f_aki") or {}).get("contradicts")),
             "b11f_shared_only": bool((p.get("b11f_aki") or {}).get("shared")) and not (p.get("b11f_aki") or {}).get("distinguishing")}
        rows.append(r)
    return rows


def met(rows, k, y="y"):
    pos = sum(r[y] for r in rows)
    al = [r for r in rows if r[k]]
    tp = sum(r[y] for r in al)
    return {"n": len(rows), "pos": pos, "tp": tp, "fp": len(al) - tp, "fn": pos - tp, "sens": tp / pos if pos else None,
            "ppv": tp / len(al) if al else None, "alerts_per_100": 100 * len(al) / len(rows) if rows else None}


def boot(rows, k1, k2, y="y", stat="sens", n=2000):
    by = defaultdict(list)
    for r in rows:
        by[r["s"]].append(r)
    subs = sorted(by)
    rnd = random.Random(SEED)
    v = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in by[s]]
        a, b = met(smp, k1, y)[stat], met(smp, k2, y)[stat]
        if a is not None and b is not None:
            v.append(a - b)
    v.sort()
    return [round(v[int(0.025 * len(v))], 4), round(v[int(0.975 * len(v)) - 1], 4)] if v else None


def overlap(rows, k1, k2):
    a, b = {r["h"] for r in rows if r[k1]}, {r["h"] for r in rows if r[k2]}
    y = {r["h"]: r for r in rows}
    only1, only2 = a - b, b - a
    return {"both": len(a & b), f"only_{k1}": len(only1), f"only_{k2}": len(only2),
            f"only_{k1}_pos_a": sum(y[h]["y"] for h in only1), f"only_{k2}_pos_a": sum(y[h]["y"] for h in only2),
            f"only_{k1}_pos_b": sum(y[h]["y_b"] for h in only1), f"only_{k2}_pos_b": sum(y[h]["y_b"] for h in only2)}


def main(part):
    rows = load(part)
    keys = ["FLAT", "NHS", "NHS_ge2", "M10B", "KNOWN_NOSTRUCT", "B11F-noknown", "G_ALL", "G_CKD", "B11F"] + [f"B11F-{a}" for a in ABL]
    out = {"part": part, "n": len(rows), "subjects": len({r["s"] for r in rows}), "methods": {}, "diffs": {}, "overlap": {}, "subgroups": {}}
    for k in keys:
        out["methods"][k] = {y: met(rows, k, y) for y in ("y", "y_b", "y_icd")} | {"y_uo_icu": met([r for r in rows if r["uo_ev"]], k, "y_uo")}
    for k1, k2 in (("B11F", "M10B"), ("B11F", "KNOWN_NOSTRUCT"), ("B11F", "G_CKD"), ("B11F", "G_ALL"), ("B11F", "NHS"), ("G_CKD", "M10B"), ("NHS", "M10B")):
        out["diffs"][f"{k1}-{k2}"] = {y: {"sens": met(rows, k1, y)["sens"] - met(rows, k2, y)["sens"], "ci": boot(rows, k1, k2, y),
                                          "alerts_diff": met(rows, k1, y)["alerts_per_100"] - met(rows, k2, y)["alerts_per_100"]} for y in ("y", "y_b")}
    for k2 in ("G_CKD", "G_ALL", "M10B", "NHS"):
        out["overlap"][f"B11F_vs_{k2}"] = overlap(rows, "B11F", k2)
    for name, f in (("known_CKD", lambda r: r["ckd"]), ("HF_only", lambda r: r["hf"] and not r["ckd"]), ("dialysis", lambda r: r["dial"])):
        sub = [r for r in rows if f(r)]
        out["subgroups"][name] = {k: {y: met(sub, k, y) for y in ("y", "y_b")} for k in ("M10B", "B11F", "G_CKD", "NHS")}
    t = defaultdict(int)
    for r in rows:
        if r["M10B"] and not r["B11F"]:
            t["m10b_cand_dropped_by_b11f"] += 1
            t["dropped_pos_a"] += r["y"]
            t["dropped_shared_only"] += r["b11f_shared_only"]
    out["suppression"] = dict(t)
    p = HERE / f"outputs/f2_score_{part}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in keys:
        a, b = out["methods"][k]["y"], out["methods"][k]["y_b"]
        print(f"{k:18s} a {a['sens']:.3f}/{a['ppv']:.3f} /100 {a['alerts_per_100']:5.1f} | b {b['sens']:.3f}")
    print(json.dumps(out["diffs"], ensure_ascii=False))
    print(json.dumps(out["overlap"], ensure_ascii=False))
    print(out["suppression"])


if __name__ == "__main__":
    main(sys.argv[1])

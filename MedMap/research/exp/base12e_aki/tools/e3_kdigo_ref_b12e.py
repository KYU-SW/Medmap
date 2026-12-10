"""E3 KDIGO 정답(입원 전체, 예측과 분리) — PREREG_B12E §4. 입력: local_protected/ref_scr_{A,B}.jsonl. 출력: local_protected/ref_kdigo_{A,B}.parquet.
R-KDIGO-SCr: 기저 B = min(입원 전 7–365일 SCr 중앙값, 입원 전체 최저 SCr(입원 24시간 전 ~ 퇴원)); 입원 중 각 측정 t 에서 ① 48시간 안 ≥0.3 mg/dL 상승 ② ≥1.5×B
  — 처음 충족 시각 = 발생 시각. (a) 발생 ≤ T, (b) 발생 > T. 평가 가능 = SCr 2개 이상(입원 전 365일 포함).
R-KDIGO-UO(보조): ICU 소변 기록 + omr 최근 외래 체중, (t−6h, t] 소변 합 < 0.5 ml/kg/h × 6h 이고 그 창 시작 전 기록 존재(관측 범위 확보)."""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected"
Q = {"KDIGO-AKI-2012 Rec 2.1.1": "Increase in SCr by X0.3 mg/dl (X26.5 lmol/l) within 48 hours; or K Increase in SCr to X1.5 times baseline, which is known or presumed to have occurred within the prior 7 days; or K Urine volume o0.5 ml/kg/h for 6 hours",
     "KDIGO-AKI-2012 Appendix(lowest in-hospital SCr)": "the lowest SCr obtained during a hospitalization is usually equal to or greater than the baseline. This SCr should be used to diagnose (and stage) AKI"}


def ts(s):
    return datetime.fromisoformat(s)


def scr_ref(x):
    a, T, d = ts(x["admit"]), ts(x["T"]), ts(x["disch"])
    pts = [(ts(t), v) for t, v in x["scr"]]
    pre = [v for t, v in pts if a - timedelta(days=365) <= t <= a - timedelta(days=7)]
    stay = [(t, v) for t, v in pts if t >= a - timedelta(hours=24)]
    if len(pts) < 2 or not stay:
        return {"evaluable": False, "onset": None, "basis": None}
    cands = [m for m in (statistics.median(pre) if pre else None, min(v for _, v in stay)) if m is not None]
    B = min(cands)
    for t, v in stay:
        c1 = any(timedelta(0) < t - s <= timedelta(hours=48) and v - u >= 0.3 - 1e-9 for s, u in pts)
        c2 = v >= 1.5 * B - 1e-9
        if c1 or c2:
            return {"evaluable": True, "onset": t, "basis": ("ABS48" if c1 else "") + ("RATIO" if c2 else ""), "B": B, "pre_n": len(pre)}
    return {"evaluable": True, "onset": None, "basis": None, "B": B, "pre_n": len(pre)}


def uo_ref(x):
    w = x.get("weight_kg")
    if not x["uo"] or not w:
        return {"uo_evaluable": False, "uo_onset": None}
    ev = [(ts(t), v) for t, v in x["uo"]]
    first = ev[0][0]
    for t, _ in ev:
        if t - first < timedelta(hours=6):
            continue
        s = sum(v for t2, v in ev if t - timedelta(hours=6) < t2 <= t)
        if s < 0.5 * w * 6:
            return {"uo_evaluable": True, "uo_onset": t}
    return {"uo_evaluable": True, "uo_onset": None}


def main():
    for p in ("A", "B"):
        out = LP / f"ref_kdigo_{p}.parquet"
        if out.exists():
            raise SystemExit("이미 있음")
        rows = []
        for ln in (LP / f"ref_scr_{p}.jsonl").read_text(encoding="utf-8").splitlines():
            x = json.loads(ln)
            r, u = scr_ref(x), uo_ref(x)
            T = ts(x["T"])
            rows.append({"hadm_id": x["hadm_id"], "scr_evaluable": r["evaluable"], "kdigo_any": r["onset"] is not None,
                         "kdigo_a": r["onset"] is not None and r["onset"] <= T, "kdigo_b": r["onset"] is not None and r["onset"] > T, "kdigo_basis": r["basis"],
                         "uo_evaluable": u["uo_evaluable"], "uo_a": u["uo_onset"] is not None and u["uo_onset"] <= T, "uo_b": u["uo_onset"] is not None and u["uo_onset"] > T})
        pl.DataFrame(rows).write_parquet(out)
        d = pl.DataFrame(rows)
        print(p, d.height, {c: int(d[c].sum()) for c in ("scr_evaluable", "kdigo_any", "kdigo_a", "kdigo_b", "uo_evaluable", "uo_a", "uo_b")})
    (HERE / "outputs/kdigo_quotes_b12e.json").write_text(json.dumps(Q, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

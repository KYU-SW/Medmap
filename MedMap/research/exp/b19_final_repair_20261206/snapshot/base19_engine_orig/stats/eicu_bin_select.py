"""BASE-19 A — eICU 수치 분포의 구간 수 K 와 평활 강도 k 를 개발 자료에서 선택 (79회차 2차 지시 2항 'B: 개발 자료로 구간·분포 추정 방식 결정').

후보: K ∈ {3, 5, 10}(build_eicu_lab 의 분위 구간, 모든 질환 같은 정의), k ∈ 격자.
기준: 환자 단위 5분할 교차 — 4분할로 P(구간 | 질환, 검사) = (n_b + k·a_b/A)/(n + k) 추정, 남은 분할 관측의 로그 우도에서
      같은 분할의 '환자군 전체 분포' 로그 우도를 뺀 값(질환 정보 이득, 관측당). K 가 달라도 비교 가능(같은 관측에 대한 상대 이득).
추정 분할 n ≥ 30(분모 기준) 인 (질환, 검사) 만. 구간 경계는 개발 자료 전체로 정했다(라벨 미사용 — 질환 정보 아님).
출력: base19_eval/outputs/s3_eicu/eicu_bin_select.json · stats/eicu_selected_dev.json(엔진·평가가 읽음, 평가 결과로 재조정 금지).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
DB = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "eicu_lab.sqlite"
OUTD = EXP / "base19_eval" / "outputs" / "s3_eicu"
GRID = [1, 2, 5, 10, 20, 50, 100, 200]


def cv(df: pl.DataFrame, K: int):
    res = {k: 0.0 for k in GRID}
    nobs = 0.0
    piv = df.pivot(on="bin", index=["cid", "test", "fold"], values="n", aggregate_function="sum").fill_null(0)
    bcols = [c for c in piv.columns if c not in ("cid", "test", "fold")]
    for b in range(K):
        if str(b) not in bcols:
            piv = piv.with_columns(pl.lit(0).alias(str(b)))
    bcols = [str(b) for b in range(K)]
    tot = piv.group_by(["cid", "test"]).agg([pl.col(c).sum().alias(c + "_T") for c in bcols])
    for f in range(5):
        te = piv.filter(pl.col("fold") == f).select(["cid", "test"] + [pl.col(c).alias(c + "_E") for c in bcols])
        d = tot.join(te, on=["cid", "test"], how="left").fill_null(0)
        d = d.with_columns([(pl.col(c + "_T") - pl.col(c + "_E")).alias(c) for c in bcols])
        alls = d.filter(pl.col("cid") == "ALL").select(["test"] + [pl.col(c).alias("a" + c) for c in bcols] + [pl.col(c + "_E").alias("ae" + c) for c in bcols])
        x = d.filter(pl.col("cid") != "ALL").join(alls, on="test")
        if x.is_empty():
            continue
        n_tr = x.select(bcols).to_numpy().astype(float)
        keep = n_tr.sum(1) >= 30
        if not keep.any():
            continue
        n_tr = n_tr[keep]
        te_c = x.select([c + "_E" for c in bcols]).to_numpy().astype(float)[keep]
        a = x.select(["a" + c for c in bcols]).to_numpy().astype(float)[keep] + 0.5
        a = a / a.sum(1, keepdims=True)
        n = n_tr.sum(1, keepdims=True)
        nobs += te_c.sum()
        for k in GRID:
            p = (n_tr + k * a) / (n + k)
            res[k] += float((te_c * (np.log(p) - np.log(a))).sum())
    return {"n_heldout_obs": int(nobs), "gain_per_obs": {str(k): (v / nobs if nobs else None) for k, v in res.items()}}


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    out, sel = {}, {"note": "eicu_bin_select.py — DEV 5분할 교차 정보 이득 최대 (K, k). 평가 결과로 재조정 금지."}
    for (cohort,) in db.execute("SELECT DISTINCT cohort FROM dist"):
        out[cohort] = {}
        best = None
        for (K,) in db.execute("SELECT DISTINCT nbins FROM dist WHERE cohort=? AND kind='first' ORDER BY nbins", (cohort,)):
            df = pl.read_database(f"SELECT cid, test, bin, fold, n FROM dist WHERE cohort='{cohort}' AND kind='first' AND nbins={K}", db)
            r = cv(df.with_columns(pl.col("bin").cast(pl.Utf8)), K)
            out[cohort][f"K{K}"] = r
            for k, g in r["gain_per_obs"].items():
                if g is not None and (best is None or g > best[2]):
                    best = (K, float(k), g)
        dfd = pl.read_database(f"SELECT cid, test, bin, fold, n FROM dist WHERE cohort='{cohort}' AND kind='delta'", db)
        if not dfd.is_empty():
            rd = cv(dfd.with_columns(pl.col("bin").cast(pl.Utf8)), 3)
            out[cohort]["delta_K3"] = rd
            kd = max(GRID, key=lambda k: rd["gain_per_obs"][str(k)] or -1e9)
            sel.setdefault("delta", {})[cohort] = {"K": 3, "k": kd}
        if best:
            sel.setdefault("first", {})[cohort] = {"K": best[0], "k": best[1], "gain_per_obs": best[2]}
    (OUTD / "eicu_bin_select.json").write_text(json.dumps(out, indent=1))
    (HERE / "eicu_selected_dev.json").write_text(json.dumps(sel, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

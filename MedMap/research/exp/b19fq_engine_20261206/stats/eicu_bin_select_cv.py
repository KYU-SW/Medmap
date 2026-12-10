"""BASE-19 A — eICU 구간 수 K·평활 k 선택 v2(79회차 3차 지시 5항): 환자 단위 교차 검증에서 '학습 분할 값으로만' 구간 경계를 계산.

입력: build_eicu_lab_v2 가 보호 폴더에 저장한 체류별 첫 값(local_protected/eicu_first/<cohort>.parquet) + 진단 개념(라벨).
분할 f 마다: 경계 = 나머지 4분할의 첫 값 분위수(라벨 미사용) → 학습 분할 질환별 구간 개수 → P(구간|질환) = (n_b + k·a_b/A)/(n + k)
  → 분할 f 관측의 로그 우도 − 같은 경계의 학습 분할 전체 분포 로그 우도(질환 정보 이득). K∈{3,5,10}, 변화량 K=3. 추정 분할 n ≥ 30 인 (질환, 검사)만.
평가 자료(EVAL 병원)는 읽지 않는다. 출력: base19_eval/outputs/s3_eicu/eicu_bin_select_cv.json · stats/eicu_selected_dev_cv.json(숫자·검사 수만).
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(HERE))
from build_eicu_lab import SPLIT, eicu_visit_concepts  # noqa: E402
from build_lablik_v3 import Concepts, KB  # noqa: E402

FIRSTD = EXP / "base19_eval" / "local_protected" / "eicu_first"
OUTD = EXP / "base19_eval" / "outputs" / "s3_eicu"
GRID = [1, 2, 5, 10, 20, 50, 100, 200]
KS = (3, 5, 10)


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    sp = pl.read_parquet(SPLIT).filter(pl.col("split") == "DEV")
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    vd = eicu_visit_concepts(Concepts(kb), set(sp["patientunitstayid"].cast(pl.Int64).to_list()))
    res, sel = {}, {"note": "eicu_bin_select_cv.py — 학습 분할 경계·DEV 5분할 교차 정보 이득 최대 (K, k). 평가 결과로 재조정 금지."}
    for f in sorted(FIRSTD.glob("EICU_ICU_T*.parquet")):
        cohort = f.stem
        fv = pl.read_parquet(f).with_columns((pl.col("v1") - pl.col("v0")).alias("dv"))
        tot = {("first", K): {k: 0.0 for k in GRID} for K in KS} | {("delta", 3): {k: 0.0 for k in GRID}}
        nob = {key: 0.0 for key in tot}
        for test in fv["test"].unique().to_list():
            sub = fv.filter(pl.col("test") == test)
            if sub.height < 30:
                continue
            j = sub.join(vd, on="vid")
            for kind, col, Ks, filt in (("first", "v0", KS, None), ("delta", "dv", (3,), pl.col("nv") >= 2)):
                jj = j.filter(filt) if filt is not None else j
                ss = sub.filter(filt) if filt is not None else sub
                if ss.height < 30:
                    continue
                for K in Ks:
                    for fo in range(5):
                        tr_all = ss.filter(pl.col("fold") != fo)[col].to_numpy()
                        if len(tr_all) < 30:
                            continue
                        edges_src = tr_all
                        jtr, jte = jj.filter(pl.col("fold") != fo), jj.filter(pl.col("fold") == fo)
                        if jte.is_empty():
                            continue
                        g, no = _gains_with_edges(edges_src, jtr, jte, col, K)
                        for k in GRID:
                            tot[(kind, K)][k] += g[k]
                        nob[(kind, K)] += no
        r = {f"{kind}_K{K}": {str(k): (v / nob[(kind, K)] if nob[(kind, K)] else None) for k, v in d.items()} for (kind, K), d in tot.items()}
        res[cohort] = {"gain_per_obs": r, "heldout_obs": {f"{kind}_K{K}": nob[(kind, K)] for (kind, K) in tot}}
        best = max(((K, k) for K in KS for k in GRID), key=lambda x: (tot[("first", x[0])][x[1]] / nob[("first", x[0])]) if nob[("first", x[0])] else -1e9)
        sel.setdefault("first", {})[cohort] = {"K": best[0], "k": best[1], "gain_per_obs": tot[("first", best[0])][best[1]] / nob[("first", best[0])]}
        kd = max(GRID, key=lambda k: tot[("delta", 3)][k])
        sel.setdefault("delta", {})[cohort] = {"K": 3, "k": kd}
    (OUTD / "eicu_bin_select_cv.json").write_text(json.dumps(res, indent=1))
    (HERE / "eicu_selected_dev_cv.json").write_text(json.dumps(sel, indent=1, ensure_ascii=False))


def _gains_with_edges(vals_tr_all, jtr, jte, col, K):
    """경계는 학습 분할 전체 체류 값(라벨 무관)으로, 질환별 개수는 학습 분할 (체류×질환) 결합으로."""
    edges = np.unique(np.quantile(vals_tr_all, np.linspace(0, 1, K + 1)[1:-1]))
    nb = len(edges) + 1
    a = np.bincount(np.searchsorted(edges, vals_tr_all, side="right"), minlength=nb).astype(float) + 0.5
    a = a / a.sum()
    btr = np.searchsorted(edges, jtr[col].to_numpy(), side="right")
    bte = np.searchsorted(edges, jte[col].to_numpy(), side="right")
    tr = pl.DataFrame({"cid": jtr["cid"], "b": btr}).group_by(["cid", "b"]).agg(pl.len().alias("n"))
    te = pl.DataFrame({"cid": jte["cid"], "b": bte}).group_by(["cid", "b"]).agg(pl.len().alias("n"))
    ntr_c = tr.group_by("cid").agg(pl.col("n").sum().alias("N")).filter(pl.col("N") >= 30)
    cids = sorted(set(ntr_c["cid"].to_list()) & set(te["cid"].to_list()))
    if not cids:
        return {k: 0.0 for k in GRID}, 0.0
    ci = {c: i for i, c in enumerate(cids)}
    Ntr = np.zeros((len(cids), nb))
    Nte = np.zeros((len(cids), nb))
    for c, b, n in tr.filter(pl.col("cid").is_in(cids)).iter_rows():
        Ntr[ci[c], b] = n
    for c, b, n in te.filter(pl.col("cid").is_in(cids)).iter_rows():
        Nte[ci[c], b] = n
    n = Ntr.sum(1, keepdims=True)
    out = {}
    for k in GRID:
        p = (Ntr + k * a) / (n + k)
        out[k] = float((Nte * (np.log(p) - np.log(a))).sum())
    return out, float(Nte.sum())


if __name__ == "__main__":
    main()

"""BASE-19 A — 검사 간 자료 상관(근거 의존성 ③, ADD 3-2, 2026-12-05 79회차 2차 지시 6항).

'서로 다른 검사이지만 같은 생리적 상태를 반영' 하는 경우를 자료로 찾는다: 같은 방문에서 두 검사 그룹이 모두 결과가 있을 때 '자료 이상 표지(flag=abnormal)' 의
동시 발생 φ 계수. MIMIC-IV 개발 허용 환자, 입원 + 24시간(그 시점까지 입원 중인 방문), 방문·검사 그룹당 첫 가용 결과(가용 시각 순).
수치·정성 모두 자료 표지만 사용(기준범위 재해석 없음). 두 검사 모두 결과가 있는 방문 n_both ≥ 30 쌍만 저장.
질환 내 조건부 상관(ADD 3-2 원문)은 질환 수 × 검사 쌍 표본이 부족해 우선 전체 방문 상관 — 엔진 묶음 문턱 φ ≥ 0.5(사전 고정), DEV 비교로 효과 확인.
출력: ~/medmap_ext_data/cache/b19_stats/labcorr.sqlite lab_corr(g1, g2, phi, n_both, n_g1, n_g2) · base19_eval/outputs/s3_lab_full/labcorr_summary.json(숫자만)
실행: tools/safe_run.py 경유.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import b19_guard as G  # noqa: E402
import labs_b19 as LB  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
H = Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp"
LABPQ = Path.home() / "medmap_ext_data" / "cache" / "b19_conv" / "mimic4_labevents_dev.parquet"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "labcorr.sqlite"
REP = EXP / "base19_eval" / "outputs" / "s3_lab_full" / "labcorr_summary.json"
MIN_G = 300     # 검사 그룹 최소 관측 방문(φ 추정 안정성 — 사전 고정)
NCHUNK = 8


def main():
    t0 = time.time()
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    item2g = {}
    for (code,) in kb.execute("SELECT DISTINCT code FROM lab_name WHERE dataset='MIMIC4'"):
        g = LB.lgid_of("MIMIC4", code)
        if g:
            item2g[int(code)] = g
    adm = pl.read_csv(H / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime"], infer_schema=False)
    adm = adm.with_columns([pl.col("subject_id").cast(pl.Int64), pl.col("hadm_id").cast(pl.Int64),
                            pl.col("admittime").str.to_datetime(strict=False), pl.col("dischtime").str.to_datetime(strict=False)])
    allowed = {s for s in adm["subject_id"].unique().to_list() if G.mimic4_allowed(int(s))}
    adm = adm.filter(pl.col("subject_id").is_in(list(allowed))).with_columns((pl.col("admittime") + pl.duration(hours=24)).alias("tau"))
    adm = adm.filter(pl.col("dischtime").is_null() | (pl.col("dischtime") > pl.col("tau")))
    parts = []
    for c in range(NCHUNK):
        lf = pl.scan_parquet(LABPQ).filter((pl.col("subject_id") % NCHUNK == c) & pl.col("hadm_id").is_not_null())
        lf = lf.join(adm.select(["hadm_id", "tau"]).lazy(), on="hadm_id")
        has_res = pl.col("valuenum").is_not_null() | (pl.col("value").fill_null("").str.strip_chars() != "")
        lf = lf.filter((pl.col("charttime") <= pl.col("tau")) & pl.col("storetime").is_not_null() & (pl.col("storetime") <= pl.col("tau")) & has_res)
        ev = lf.select(["hadm_id", "itemid", "storetime", "flag"]).collect(engine="streaming")
        ev = ev.with_columns(pl.col("itemid").replace_strict(item2g, default=None, return_dtype=pl.Utf8).alias("lgid")).filter(pl.col("lgid").is_not_null())
        ev = ev.with_columns((pl.col("flag").fill_null("").str.to_lowercase() == "abnormal").alias("ab"))
        parts.append(ev.group_by(["hadm_id", "lgid"]).agg(pl.col("ab").sort_by("storetime").first()))
    st = pl.concat(parts)
    gc = st.group_by("lgid").agg(pl.len().alias("n")).filter(pl.col("n") >= MIN_G)
    groups = sorted(gc["lgid"].to_list())
    st = st.filter(pl.col("lgid").is_in(groups))
    vids = st["hadm_id"].unique().sort().to_list()
    vi = {v: i for i, v in enumerate(vids)}
    gi = {g: i for i, g in enumerate(groups)}
    M = np.zeros((len(vids), len(groups)), dtype=np.float32)
    A = np.zeros_like(M)
    r = np.array([vi[v] for v in st["hadm_id"].to_list()])
    cidx = np.array([gi[g] for g in st["lgid"].to_list()])
    M[r, cidx] = 1.0
    A[r, cidx] = st["ab"].cast(pl.Float32).to_numpy()
    nb = M.T @ M          # 둘 다 결과 있음
    a11 = A.T @ A         # 둘 다 이상
    a1m = A.T @ M         # g1 이상 & g2 결과 있음
    n10 = a1m - a11       # g1 이상, g2 정상(결과 있음)
    n01 = a1m.T - a11
    n00 = nb - a11 - n10 - n01
    num = a11 * n00 - n10 * n01
    den = np.sqrt((a11 + n10) * (n01 + n00) * (a11 + n01) * (n10 + n00))
    with np.errstate(divide="ignore", invalid="ignore"):
        phi = np.where(den > 0, num / den, np.nan)
    rows = []
    ng = M.sum(0)
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            if nb[i, j] >= 30 and np.isfinite(phi[i, j]):
                rows.append((groups[i], groups[j], float(phi[i, j]), int(nb[i, j]), int(ng[i]), int(ng[j])))
    if OUT.exists():   # 이전 결과는 지우지 않고 시각 붙여 보존
        OUT.rename(OUT.with_name(f"labcorr_prev_{time.strftime('%Y%m%d_%H%M%S')}.sqlite"))
    db = sqlite3.connect(OUT)
    db.execute("CREATE TABLE lab_corr(g1 TEXT, g2 TEXT, phi REAL, n_both INT, n_g1 INT, n_g2 INT)")
    db.executemany("INSERT INTO lab_corr VALUES(?,?,?,?,?,?)", rows)
    db.execute("CREATE INDEX i_lc ON lab_corr(g1, g2)")
    db.commit()
    ph = np.array([x[2] for x in rows]) if rows else np.array([])
    REP.write_text(json.dumps({"visits": len(vids), "groups_ge_min": len(groups), "pairs_n_both_ge30": len(rows),
                               "pairs_phi_ge_0.5": int((ph >= 0.5).sum()), "pairs_phi_ge_0.3": int((ph >= 0.3).sum()),
                               "phi_quantiles": [float(np.quantile(ph, q)) for q in (0.5, 0.9, 0.99)] if len(ph) else None,
                               "sec": round(time.time() - t0)}, indent=1))


if __name__ == "__main__":
    main()

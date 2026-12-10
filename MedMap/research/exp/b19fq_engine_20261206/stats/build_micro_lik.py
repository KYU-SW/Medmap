"""BASE-19 A — MIMIC-IV 미생물 검사(microbiologyevents) 결과 분포 (79회차 4차 지시 2항, 2026-12-05).

MIMIC-IV 3.1 hosp 공식 표(이미 받은 자료, 기존 승인 범위). labevents 에 없는 배양·미생물 검사를 같은 통계 표(lab_lik5)에 'MICRO:<검체>|<검사>' 묶음으로 추가.
판단 시점 τ(입원 6·24·48h · 응급실 퇴실, 그 시점 입원 중인 환자만) 기준:
  주문 = 채취 시각(charttime) ≤ τ 인 검체 기록 · 결과 가용 = 저장 시각(storetime) ≤ τ.
  상태: 균 보고(org_name 있음, 가용) → QDET('검출 보고' — 감염·오염 여부 판정 아님) · 가용 결과가 있으나 균 보고 없음 → QNOTDET('미검출 보고') ·
        결과 미가용 → ORDERED(대기) · 'CANCEL' 표시 → CANCELLED. 감수성(ab_name) 은 쓰지 않음.
  방문 × 검사 묶음 단위(같은 묶음 여러 검체면 가용 결과 중 균 보고가 하나라도 있으면 QDET).
문장 연결: 검체 종류 문자열을 통합 사전에서 찾아 개념 ↔ 묶음 대응(micro_map, 가장 많은 검사 하나) — 찾지 못하면 연결 안 함(미확인).
lab_lik5 의 같은 환자군 행은 build_lablik_v5 가 지운 뒤 다시 쓰므로 반드시 그 뒤에 실행. 실행: tools/safe_run.py 경유, 출력 숫자만.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import build_lablik_v5 as B  # noqa: E402

MICRO = B.H / "microbiologyevents.csv.gz"
TABLE = "lab_lik5"


def main():
    t0 = time.time()
    kb = sqlite3.connect(f"file:{B.KB}?mode=ro", uri=True)
    conc = B.Concepts(kb)
    adm = pl.read_csv(B.H / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime", "edregtime", "edouttime"], infer_schema=False)
    adm = adm.with_columns([pl.col("subject_id").cast(pl.Int64), pl.col("hadm_id").cast(pl.Int64)])
    allowed = {s for s in adm["subject_id"].unique().to_list() if B.G.mimic4_allowed(int(s))}
    adm = adm.filter(pl.col("subject_id").is_in(list(allowed))).with_columns(
        [pl.col(c).str.to_datetime(strict=False) for c in ("admittime", "dischtime", "edregtime", "edouttime")])
    dx = pl.read_csv(B.H / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code", "icd_version"], infer_schema=False).with_columns(
        pl.col("hadm_id").cast(pl.Int64)).filter(pl.col("hadm_id").is_in(adm["hadm_id"].to_list()))
    codes = dx.select(["icd_code", "icd_version"]).unique()
    cc, vv, kk = [], [], []
    for code, ver in codes.iter_rows():
        for c in conc("ICD9CM" if ver == "9" else "ICD10CM", code):
            cc.append(code)
            vv.append(ver)
            kk.append(c)
    vd_all = dx.join(pl.DataFrame({"icd_code": cc, "icd_version": vv, "cid": kk}), on=["icd_code", "icd_version"]).select(
        [pl.col("hadm_id").alias("vid"), "cid"]).unique()
    mi = pl.read_csv(MICRO, columns=["subject_id", "hadm_id", "charttime", "chartdate", "storetime", "spec_type_desc", "test_name", "org_name"], infer_schema=False)
    mi = mi.with_columns([pl.col("subject_id").cast(pl.Int64), pl.col("hadm_id").cast(pl.Int64, strict=False)]).filter(
        pl.col("subject_id").is_in(list(allowed)) & pl.col("hadm_id").is_not_null())
    mi = mi.with_columns([pl.coalesce([pl.col("charttime"), pl.col("chartdate")]).str.to_datetime(strict=False).alias("t_ord"),
                          pl.col("storetime").str.to_datetime(strict=False).alias("t_avail"),
                          ("MICRO:" + pl.col("spec_type_desc").fill_null("?").str.strip_chars().str.to_uppercase() + "|" +
                           pl.col("test_name").fill_null("?").str.strip_chars().str.to_uppercase()).alias("lgid")])
    org = pl.col("org_name").fill_null("").str.strip_chars()
    mi = mi.with_columns(pl.when(org.str.to_uppercase().str.contains("CANCEL")).then(pl.lit("CANCELLED"))
                         .when(org != "").then(pl.lit("QDET")).otherwise(pl.lit("QNOTDET")).alias("st_raw"))
    rep = {"rows_allowed": mi.height, "groups": mi["lgid"].n_unique(), "cohorts": {}}
    db = sqlite3.connect(B.OUT)
    B.ensure_tables(db)
    for cohort, texpr in {"MIMIC4_INPT_T06": pl.col("admittime") + pl.duration(hours=6), "MIMIC4_INPT_T24": pl.col("admittime") + pl.duration(hours=24),
                          "MIMIC4_INPT_T48": pl.col("admittime") + pl.duration(hours=48), "MIMIC4_INPT_EDOUT": pl.col("edouttime")}.items():
        a = adm.with_columns(texpr.alias("tau")).filter(pl.col("tau").is_not_null())
        if cohort != "MIMIC4_INPT_EDOUT":
            a = a.filter(pl.col("dischtime").is_null() | (pl.col("dischtime") > pl.col("tau")))
        vs = a.select([pl.col("hadm_id").alias("vid"), pl.col("subject_id").cast(pl.Utf8).alias("pid")]).with_columns(
            pl.col("pid").map_elements(B.fold_of, return_dtype=pl.Int8).alias("fold"))
        ev = mi.join(a.select(["hadm_id", "tau"]), on="hadm_id").filter(pl.col("t_ord") <= pl.col("tau"))
        ev = ev.with_columns(((pl.col("t_avail").is_not_null()) & (pl.col("t_avail") <= pl.col("tau"))).alias("avail"))
        per = ev.group_by(["hadm_id", "lgid"]).agg([
            (pl.col("avail") & (pl.col("st_raw") == "QDET")).any().alias("det"),
            (pl.col("avail") & (pl.col("st_raw") == "QNOTDET")).any().alias("nd"),
            (pl.col("avail") & (pl.col("st_raw") == "CANCELLED")).any().alias("ca")])
        st = per.select([pl.col("hadm_id").alias("vid"), "lgid", pl.when(pl.col("det")).then(pl.lit("QDET")).when(pl.col("nd")).then(pl.lit("QNOTDET"))
                         .when(pl.col("ca")).then(pl.lit("CANCELLED")).otherwise(pl.lit("ORDERED")).alias("st")])
        # lab_lik5 의 기존 MICRO 행만 지우고 추가(검사실 행은 그대로)
        db.execute(f"DELETE FROM {TABLE} WHERE cohort=? AND lgid LIKE 'MICRO:%'", (cohort,))
        db.execute(f"DELETE FROM {TABLE}_fold WHERE cohort=? AND lgid LIKE 'MICRO:%'", (cohort,))
        r = {}
        _agg_append(db, cohort, vs, vd_all.join(vs.select("vid"), on="vid"), st, r)
        r["states"] = {k: int(n) for k, n in st.group_by("st").agg(pl.len()).iter_rows()}
        rep["cohorts"][cohort] = r
    # 문장 개념 ↔ 묶음 대응(검체 종류 문자열을 통합 사전에서 정확히 찾을 때만)
    import extractor_b19 as X
    lex, _ = X.lexicon()
    spec_n = mi.group_by(["spec_type_desc", "lgid"]).agg(pl.len().alias("n")).sort("n", descending=True)
    rows, seen = [], set()
    for spec, lg, n in spec_n.iter_rows():
        key = " ".join(X.TOKRX.findall(str(spec or "").lower()))
        senses = lex.get(key, ())
        cids = sorted({s_[0] for s_ in senses})
        if len(cids) == 1 and cids[0] not in seen:
            rows.append((cids[0], lg, int(n)))
            seen.add(cids[0])
    db.execute("CREATE TABLE IF NOT EXISTS micro_map(cid TEXT, lgid TEXT, n INT)")
    db.execute("DELETE FROM micro_map")
    db.executemany("INSERT INTO micro_map VALUES(?,?,?)", rows)
    db.commit()
    rep["micro_map_rows"] = len(rows)
    rep["sec"] = round(time.time() - t0)
    (B.REPD / "micro_lik_summary.json").write_text(json.dumps(rep, indent=1))


def _agg_append(db, cohort, vs, vd, st, rep):
    """build_lablik_v5.aggregate_write 와 같은 집계를 '삭제 없이' 추가(MICRO 행만)."""
    orig_exec = db.execute

    class _NoDelete:
        def __init__(self, d):
            self.d = d

        def execute(self, q, *a):
            if q.strip().upper().startswith("DELETE"):
                return None
            return self.d.execute(q, *a)

        def __getattr__(self, n):
            return getattr(self.d, n)
    B.aggregate_write(_NoDelete(db), cohort, vs, vd, st, rep)


if __name__ == "__main__":
    main()

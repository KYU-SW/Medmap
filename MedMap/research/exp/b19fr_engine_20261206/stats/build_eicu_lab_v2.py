"""BASE-19 A — eICU 검사·활력징후 통계 v2(79회차 3차 지시 5항: 다른 단위는 버리지 않고 '검사명 [단위]' 별도 통계 · 체류별 첫 값을 보호 폴더에 저장해 구간 선택 교차 검증이 학습 분할로 경계를 계산하게 함, 표 접미 _v2) ← v1 설명: (79회차 사용자 2차 지시 2항: 방법 A 관측 기준선 + 방법 B 실제 수치 분포, 2026-12-05).

eICU 검사에는 검사실 기준범위·이상 표지가 없다. MIMIC 기준범위를 가져오지 않는다(지시). 정상/비정상 판정을 하지 않는다.
환자군: eICU 병원 해시 DEV 체류(base16 eicu_split), 판단 시점 τ = ICU 입실 + 6·24시간(그 시점에 아직 ICU 에 있는 체류만 — unitdischargeoffset > τ).
질환 = 퇴원 시 진단 코드(라벨에만, build_prior 와 같은 규칙). 검사 단위 = eICU 검사 이름(labname — 검체·방법이 이름에 구분돼 있어 이름 단위로 분리),
  개념 연결 = 통합 지식 lab_name(EICU) → 공통 검사 그룹(연결 못 하면 NO_GROUP 로 따로 집계, 분포는 이름 단위로 그대로 계산).
  활력징후 = vitalAperiodic 비침습 혈압(수축기·이완기·평균) — 이름 'VITAL:…'.
A 관측(기준선·보조): n_obs = τ 이전 결과가 기록된 체류 수(실제 주문·시행 자료 없음 → '결과 관측'으로만 표현, 기록 없음 ≠ 미시행), 첫 관측 시각 중앙값.
B 수치 분포: 가용 시각(labresultrevisedoffset, 없으면 labresultoffset) ≤ τ 인 첫 결과의 구간.
  구간 = 검사·단위별로 개발 자료 '전체 체류' 첫 결과 분포의 분위수(모든 질환에 같은 정의). 구간 수 K ∈ {3, 5, 10} 을 저장하고 DEV 교차 검증으로 선택(eicu_k_select).
  단위: 검사 이름별 가장 많은 단위만 사용, 다른 단위 결과는 UNIT_MISMATCH 로 제외·집계(변환 근거 없는 환산 안 함).
  변화량: τ 이전 결과 ≥ 2개면 (마지막 − 처음) 을 같은 방식의 분위 구간(3 구간)으로.
  환자 단위 5분할(fold = md5('B19K|'+uniquepid)) 별 집계 저장.
분포는 '결과가 관측된 환자'의 분포(관측 조건부) — 모든 환자에게 검사했을 때의 분포가 아님. 표본 기준(분모 30 체류·10 환자) 미달은 자료 부족으로 표시.
출력(집계만): ~/medmap_ext_data/cache/b19_stats/eicu_lab.sqlite · base19_eval/outputs/s3_eicu/eicu_lab_<cohort>.json. 실행은 tools/safe_run.py 경유.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import polars as pl
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pv
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
sys.path.insert(0, str(HERE))
import labs_b19 as LB  # noqa: E402
from build_lablik_v3 import Concepts, KB  # noqa: E402

E = Path.home() / "medmap_ext_data" / "eicu_crd_2.0"
SPLIT = EXP / "base16_eval" / "local_protected" / "eicu_split.parquet"
CONV = Path.home() / "medmap_ext_data" / "cache" / "b19_conv"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "eicu_lab_v2.sqlite"
FIRSTD = EXP / "base19_eval" / "local_protected" / "eicu_first"   # 체류 단위 값 = 보호 폴더(세션·보고서로 내보내지 않음)
REPD = EXP / "base19_eval" / "outputs" / "s3_eicu"
KS = (3, 5, 10)
MIN_VIS, MIN_PAT = 30, 10


def fold_of(pid) -> int:
    return int(hashlib.md5(f"B19K|{pid}".encode()).hexdigest()[:8], 16) % 5


def conv_dev(name, cols, types, dev):
    """eICU 원본 gz → DEV 체류 행·필요 열만 parquet(1회, 디스크 기반). 원본은 읽기만."""
    out = CONV / f"eicu_{name}_dev.parquet"
    if out.exists():
        return out
    tmp = out.with_suffix(".part")
    w = None
    with gzip.open(E / f"{name}.csv.gz", "rb") as f:
        rd = pv.open_csv(f, read_options=pv.ReadOptions(block_size=64 << 20), convert_options=pv.ConvertOptions(include_columns=cols, column_types=types))
        for b in rd:
            t = pa.Table.from_batches([b]).select(cols)
            t = t.filter(pc.is_in(t["patientunitstayid"], value_set=dev))
            if w is None:
                w = pq.ParquetWriter(tmp, t.schema, compression="zstd")
            w.write_table(t)
    w.close()
    tmp.rename(out)
    return out


def quantile_bins(vals: np.ndarray, k: int) -> list:
    qs = np.unique(np.quantile(vals, np.linspace(0, 1, k + 1)[1:-1]))
    return [float(x) for x in qs]


def eicu_visit_concepts(conc, stays: set) -> pl.DataFrame:
    """체류 × 질환 개념(라벨). 79회차 메모리 수정(커널 OOM 14.7GB): 체류마다 상위 개념을 파이썬 리스트로 펼치지 않고
    (체류, 코드) 고유 표 × (코드, 개념) 대응 표를 polars 로 결합."""
    dx = pl.read_csv(E / "diagnosis.csv.gz", columns=["patientunitstayid", "icd9code"], infer_schema=False).with_columns(
        pl.col("patientunitstayid").cast(pl.Int64)).filter(pl.col("patientunitstayid").is_in(list(stays)) & pl.col("icd9code").is_not_null())
    sc = dx.with_columns(pl.col("icd9code").str.split(",")).explode("icd9code").with_columns(
        pl.col("icd9code").str.strip_chars().str.replace_all(r"\.", "").str.to_uppercase().alias("code")).filter(pl.col("code") != "").select(
        [pl.col("patientunitstayid").alias("vid"), "code"]).unique()
    codes = sc["code"].unique().to_list()
    rows_c, rows_k = [], []
    for code in codes:
        for c in conc("ICD10CM" if code[0].isalpha() and code[0] not in "EV" else "ICD9CM", code):
            rows_c.append(code)
            rows_k.append(c)
    cmap = pl.DataFrame({"code": rows_c, "cid": rows_k}, schema={"code": pl.Utf8, "cid": pl.Utf8})
    return sc.join(cmap, on="code").select(["vid", "cid"]).unique()


_MT = []


def mt(stage):
    """B19_MEMTRACE=1 이면 단계별 최대 메모리(GB)를 숫자로만 기록(79회차 메모리 원인 추적)."""
    import os, resource
    if os.environ.get("B19_MEMTRACE"):
        _MT.append([stage, round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2)])
        (REPD / "memtrace.json").write_text(json.dumps(_MT))


def main():
    t0 = time.time()
    REPD.mkdir(parents=True, exist_ok=True)
    CONV.mkdir(parents=True, exist_ok=True)
    sp = pl.read_parquet(SPLIT).filter(pl.col("split") == "DEV")
    dev = pa.array(sp["patientunitstayid"].cast(pl.Int64).to_list(), type=pa.int64())
    pid_of = dict(zip(sp["patientunitstayid"].cast(pl.Int64).to_list(), sp["uniquepid"].cast(pl.Utf8).to_list()))
    pat = pl.read_csv(E / "patient.csv.gz", columns=["patientunitstayid", "unitdischargeoffset"], infer_schema=False).with_columns(
        [pl.col("patientunitstayid").cast(pl.Int64), pl.col("unitdischargeoffset").cast(pl.Int64, strict=False)]).filter(pl.col("patientunitstayid").is_in(list(pid_of)))
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    conc = Concepts(kb)
    mt("after_pat")
    vd = eicu_visit_concepts(conc, set(pid_of))
    mt("after_vd")
    labp = conv_dev("lab", ["patientunitstayid", "labresultoffset", "labname", "labresult", "labmeasurenamesystem", "labresultrevisedoffset"],
                    {"patientunitstayid": pa.int64(), "labresultoffset": pa.int64(), "labname": pa.string(), "labresult": pa.float64(),
                     "labmeasurenamesystem": pa.string(), "labresultrevisedoffset": pa.int64()}, dev)
    vitp = conv_dev("vitalAperiodic", ["patientunitstayid", "observationoffset", "noninvasivesystolic", "noninvasivediastolic", "noninvasivemean"],
                    {"patientunitstayid": pa.int64(), "observationoffset": pa.int64(), "noninvasivesystolic": pa.float64(),
                     "noninvasivediastolic": pa.float64(), "noninvasivemean": pa.float64()}, dev)
    # 79회차 메모리 수정(첫 실행 10.3GB 로 감시 종료): 가장 늦은 판단 시점(24시간) 이전 행만 지연 읽기로 거름(디스크 기반)
    TMAX = 24 * 60
    lab = (pl.scan_parquet(labp).filter(pl.col("labresultoffset") <= TMAX)
           .rename({"patientunitstayid": "vid", "labname": "test", "labresult": "v", "labmeasurenamesystem": "unit"})
           .with_columns([pl.col("labresultoffset").alias("t_obs"), pl.coalesce(["labresultrevisedoffset", "labresultoffset"]).alias("t_avail")])
           .select(["vid", "test", "v", "unit", "t_obs", "t_avail"]))
    vparts = [pl.scan_parquet(vitp).filter(pl.col("observationoffset") <= TMAX).select(
        [pl.col("patientunitstayid").alias("vid"), pl.lit(f"VITAL:{c}").alias("test"), pl.col(c).alias("v"), pl.lit("mmHg").alias("unit"),
         pl.col("observationoffset").alias("t_obs"), pl.col("observationoffset").alias("t_avail")]) for c in
              ("noninvasivesystolic", "noninvasivediastolic", "noninvasivemean")]
    allm = pl.concat([lab] + vparts, how="vertical_relaxed")
    mt("after_allm_lazy")
   # 지연(LazyFrame) — 판단 시점별로 필요한 집계만 계산(2차 메모리 수정, 9.3GB 감시 종료)
    gmap = {}
    for (name,) in kb.execute("SELECT DISTINCT code FROM lab_name WHERE dataset='EICU'"):
        g = LB.lgid_of("EICU", name)
        if g:
            gmap[name] = g
    db = sqlite3.connect(OUT)
    db.execute("CREATE TABLE IF NOT EXISTS obs(cohort TEXT, cid TEXT, test TEXT, fold INT, n_vis_d INT, n_obs INT)")
    db.execute("CREATE TABLE IF NOT EXISTS dist(cohort TEXT, cid TEXT, test TEXT, kind TEXT, nbins INT, bin INT, fold INT, n INT)")
    db.execute("CREATE TABLE IF NOT EXISTS bins(cohort TEXT, test TEXT, kind TEXT, nbins INT, edges TEXT, unit TEXT, lgid TEXT, n_ref INT)")
    db.execute("CREATE TABLE IF NOT EXISTS dstat(cohort TEXT, cid TEXT, n_vis_d INT, n_pat_d INT)")
    for tau_h in (6, 24):
        cohort = f"EICU_ICU_T{tau_h:02d}"
        for tb in ("obs", "dist", "bins", "dstat"):
            db.execute(f"DELETE FROM {tb} WHERE cohort=?", (cohort,))
        tau = tau_h * 60
        present = pat.filter(pl.col("unitdischargeoffset").is_null() | (pl.col("unitdischargeoffset") > tau))["patientunitstayid"].to_list()
        vs = pl.DataFrame({"vid": present}, schema={"vid": pl.Int64}).with_columns(
            pl.col("vid").map_elements(lambda v: pid_of[v], return_dtype=pl.Utf8).alias("pid")).with_columns(
            pl.col("pid").map_elements(fold_of, return_dtype=pl.Int8).alias("fold"))
        dstat = vd.join(vs, on="vid").group_by("cid").agg([pl.len().alias("n_vis_d"), pl.col("pid").n_unique().alias("n_pat_d")])
        keep = dstat.filter((pl.col("n_vis_d") >= MIN_VIS) & (pl.col("n_pat_d") >= MIN_PAT))
        db.executemany("INSERT INTO dstat VALUES(?,?,?,?)", [(cohort, *r) for r in keep.iter_rows()])
        vdk = vd.join(keep.select("cid"), on="cid").join(vs.select(["vid", "fold"]), on="vid")
        dfold = vdk.group_by(["cid", "fold"]).agg(pl.len().alias("n_vis_d"))
        mt("after_dfold")
        m = allm.join(vs.select("vid").lazy(), on="vid").filter((pl.col("t_obs") <= tau) & pl.col("v").is_not_null())
        cnt = m.select([pl.len().alias("a"), (pl.col("t_avail") > tau).sum().alias("b")]).collect(engine="streaming").row(0)
        reasons = {"rows_observed_before_tau": int(cnt[0]), "PENDING_rows(avail>tau)": int(cnt[1])}
        mt("after_cnt")
        m = m.filter(pl.col("t_avail") <= tau)
        umode = m.group_by(["test", "unit"]).agg(pl.len().alias("n")).collect(engine="streaming").sort("n", descending=True).unique("test", keep="first")
        m = m.join(umode.select(["test", "unit"]).with_columns(pl.lit(True).alias("u_ok")).lazy(), on=["test", "unit"], how="left")
        reasons["NON_DOMINANT_UNIT_rows(kept_separately)"] = int(m.filter(pl.col("u_ok").is_null()).select(pl.len()).collect(engine="streaming").item())
        # 다른 단위: 검증된 환산 관계 없음 → 버리지 않고 별도 검사로('검사명 [단위]'). 단위가 같다고 같은 검사로 합치는 일도 없음(이름 단위 유지)
        m = m.with_columns(pl.when(pl.col("u_ok").is_null()).then(pl.col("test") + " [" + pl.col("unit").fill_null("?") + "]").otherwise(pl.col("test")).alias("test"))
        umode = pl.concat([umode.select(["test", "unit"]),
                           m.filter(pl.col("u_ok").is_null()).select(["test", "unit"]).unique().collect(engine="streaming")], how="vertical_relaxed")
        mt("after_umode")
        first = m.group_by(["vid", "test"]).agg([pl.col("v").sort_by(["t_avail", "t_obs"]).first().alias("v0"), pl.col("v").sort_by(["t_avail", "t_obs"]).last().alias("v1"),
                                                 pl.len().alias("nv"), pl.col("t_obs").min().alias("t_first")]).collect(engine="streaming")
        mt("after_first")
        FIRSTD.mkdir(parents=True, exist_ok=True)
        first.join(vs.select(["vid", "fold"]), on="vid").select(["vid", "fold", "test", "v0", "v1", "nv"]).write_parquet(FIRSTD / f"{cohort}.parquet")
        # A 관측
        # 검사별로 나눠 결합(한 번에 결합하면 체류마다 검사 수 × 개념 수 행 → 13GB, 79회차 메모리 수정)
        oc_parts = []
        for tn in first["test"].unique().to_list():
            oc_parts.append(first.filter(pl.col("test") == tn).select(["vid", "test"]).join(vdk, on="vid").group_by(["cid", "test", "fold"]).agg(pl.len().alias("n_obs")))
        oc = pl.concat(oc_parts).join(dfold, on=["cid", "fold"]) if oc_parts else pl.DataFrame(schema={"cid": pl.Utf8, "test": pl.Utf8, "fold": pl.Int8, "n_obs": pl.UInt32, "n_vis_d": pl.UInt32})
        oa = first.join(vs.select(["vid", "fold"]), on="vid").group_by(["test", "fold"]).agg(pl.len().alias("n_obs")).join(
            vs.group_by("fold").agg(pl.len().alias("n_vis_d")), on="fold").with_columns(pl.lit("ALL").alias("cid"))
        db.executemany("INSERT INTO obs VALUES(?,?,?,?,?,?)", [(cohort, r[0], r[1], r[2], r[4], r[3]) for r in
                                                               pl.concat([oc.select(["cid", "test", "fold", "n_obs", "n_vis_d"]), oa.select(["cid", "test", "fold", "n_obs", "n_vis_d"])]).iter_rows()])
        # B 분포(첫 값·변화량)
        tests = first.group_by("test").agg(pl.len().alias("n")).filter(pl.col("n") >= MIN_VIS)["test"].to_list()
        nb_rows = 0
        for kind, col, ks in (("first", "v0", KS), ("delta", "dv", (3,))):
            f2 = first.with_columns((pl.col("v1") - pl.col("v0")).alias("dv"))
            if kind == "delta":
                f2 = f2.filter(pl.col("nv") >= 2)
            for k in ks:
                rows, brow = [], []
                for tname in tests:
                    sub = f2.filter(pl.col("test") == tname)
                    if sub.height < MIN_VIS:
                        continue
                    edges = quantile_bins(sub[col].to_numpy(), k)
                    unit = umode.filter(pl.col("test") == tname)["unit"][0]
                    brow.append((cohort, tname, kind, k, json.dumps(edges), unit, gmap.get(tname.split("VITAL:")[-1]) if not tname.startswith("VITAL:") else None, sub.height))
                    sub = sub.with_columns(pl.col(col).map_batches(lambda s, e=edges: pl.Series(np.searchsorted(np.array(e), s.to_numpy(), side="right")),
                                                                   return_dtype=pl.Int64).alias("bin"))
                    jd = sub.join(vdk, on="vid").group_by(["cid", "bin", "fold"]).agg(pl.len().alias("n"))
                    ja = sub.join(vs.select(["vid", "fold"]), on="vid").group_by(["bin", "fold"]).agg(pl.len().alias("n")).with_columns(pl.lit("ALL").alias("cid"))
                    rows += [(cohort, c, tname, kind, k, b, fo, n) for c, b, fo, n in pl.concat([jd.select(["cid", "bin", "fold", "n"]), ja.select(["cid", "bin", "fold", "n"])]).iter_rows()]
                db.executemany("INSERT INTO bins VALUES(?,?,?,?,?,?,?,?)", brow)
                db.executemany("INSERT INTO dist VALUES(?,?,?,?,?,?,?,?)", rows)
                db.commit()
                nb_rows += len(rows)
        rep = {"cohort": cohort, "stays_present_at_tau": vs.height, "stays_left_icu_before_tau_excluded": pat.height - vs.height,
               "disease_concepts_kept": keep.height, "tests_with_ge30": len(tests), "tests_mapped_to_group": sum(1 for t in tests if gmap.get(t)),
               "tests_not_mapped_NO_GROUP": sum(1 for t in tests if not t.startswith("VITAL:") and not gmap.get(t)), "reasons": reasons,
               "dist_rows": nb_rows, "sec": round(time.time() - t0)}
        (REPD / f"eicu_lab_{cohort}.json").write_text(json.dumps(rep, indent=1))
        print(cohort, "done", flush=True)
    db.execute("CREATE INDEX IF NOT EXISTS i_ed ON dist(cohort, test, kind, nbins, cid)")
    db.execute("CREATE INDEX IF NOT EXISTS i_eo ON obs(cohort, test, cid)")
    db.commit()


if __name__ == "__main__":
    main()

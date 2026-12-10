"""1단계 추출: 원본(읽기 전용) → 봉인 parquet. 환자 행은 봉인 폴더 밖으로 내보내지 않는다.

단계(인자로 선택): ed · ecgext · cardiac · rad · labs
- ed      : MIMIC-IV-ED edstays·diagnosis·triage(주호소 원문 제외, 유무만)
- ecgext  : ECG 확장 자료의 진단 열(ICD-10 변환 목록) — ED 체류·입원 단위 중복 제거
- cardiac : 심장질환 확장 자료의 seq_num 있는 퇴원 진단(목록 순서 검증용)
- rad     : 영상 판독문 전체 메타 + (AR·그 부모·Ext-PE 대상) 본문
- labs    : labevents 중 ED 체류 시작 후 72시간 이내 채취분(체류에 연결)
gz 는 스트리밍으로만 읽는다(전체를 메모리에 올리지 않음).
"""
from __future__ import annotations

import gzip
import io
import sys
import time
import zipfile

import polars as pl
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from pilot_common import CARDIAC_ZIP, ECG_EXT_ZIP, ED_ZIP, EXT_PE, HOSP, NOTE, SEALED

TS = "%Y-%m-%d %H:%M:%S"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def _zip_csv(zpath, suffix) -> pl.DataFrame:
    with zipfile.ZipFile(zpath) as z:
        name = [n for n in z.namelist() if n.endswith(suffix)]
        assert len(name) == 1, name
        raw = z.read(name[0])
    if suffix.endswith(".gz"):
        raw = gzip.decompress(raw)
    return pl.read_csv(io.BytesIO(raw), infer_schema_length=0)


def do_ed():
    st = _zip_csv(ED_ZIP, "ed/edstays.csv.gz").with_columns(
        pl.col("intime").str.strptime(pl.Datetime, TS), pl.col("outtime").str.strptime(pl.Datetime, TS),
        pl.col("subject_id").cast(pl.Int64), pl.col("stay_id").cast(pl.Int64), pl.col("hadm_id").cast(pl.Int64))
    dx = _zip_csv(ED_ZIP, "ed/diagnosis.csv.gz").with_columns(
        pl.col("subject_id").cast(pl.Int64), pl.col("stay_id").cast(pl.Int64), pl.col("seq_num").cast(pl.Int32),
        pl.col("icd_version").cast(pl.Int32), pl.col("icd_code").str.strip_chars())
    tr = _zip_csv(ED_ZIP, "ed/triage.csv.gz").select(
        pl.col("stay_id").cast(pl.Int64), pl.col("acuity"),
        (pl.col("chiefcomplaint").fill_null("").str.strip_chars().str.len_chars() > 0).alias("has_cc"))
    st.write_parquet(SEALED / "edstays.parquet")
    dx.write_parquet(SEALED / "ed_diagnosis.parquet")
    tr.write_parquet(SEALED / "ed_triage_min.parquet")
    log("ed", st.height, dx.height, tr.height)


def do_ecgext():
    with zipfile.ZipFile(ECG_EXT_ZIP) as z:
        name = [n for n in z.namelist() if n.endswith("records_w_diag_icd10.csv")][0]
        with z.open(name) as f:
            df = pl.read_csv(f.read(), infer_schema_length=0,
                             columns=["subject_id", "ecg_time", "ed_stay_id", "ed_hadm_id", "hosp_hadm_id", "ed_diag_ed", "ed_diag_hosp",
                                      "hosp_diag_hosp", "all_diag_hosp", "ecg_taken_in_ed", "ecg_taken_in_hosp"])
    log("ecgext rows", df.height)
    df.write_parquet(SEALED / "ecgext_records.parquet")


def do_cardiac():
    with zipfile.ZipFile(CARDIAC_ZIP) as z:
        for suf, out in (("heart_diagnoses_all.csv", "cardiac_dx_all.parquet"), ("heart_diagnoses_all_true.csv", "cardiac_dx_all_true.parquet")):
            name = [n for n in z.namelist() if n.endswith("/" + suf)][0]
            df = pl.read_csv(z.read(name), infer_schema_length=0).select("subject_id", "hadm_id", "seq_num", "icd_code")
            df.write_parquet(SEALED / out)
            log("cardiac", suf, df.height)


def do_rad():
    det = pl.read_csv(NOTE / "radiology_detail.csv.gz", infer_schema_length=0)
    det.write_parquet(SEALED / "radiology_detail.parquet")
    par = det.filter(pl.col("field_name") == "parent_note_id")
    want = set(par["note_id"].to_list()) | set(par["field_value"].to_list())
    pe = pl.read_csv(EXT_PE, infer_schema_length=0, columns=["note_id", "subject_id", "hadm_id", "Type_of_PE", "charttime", "storetime"])
    pe.write_parquet(SEALED / "ext_pe_labels.parquet")
    want |= set(pe["note_id"].to_list())
    log("rad want text for", len(want))
    want_arr = pa.array(sorted(want))
    rd = pacsv.open_csv(NOTE / "radiology.csv.gz", read_options=pacsv.ReadOptions(block_size=256 << 20),
                        parse_options=pacsv.ParseOptions(newlines_in_values=True),
                        convert_options=pacsv.ConvertOptions(column_types={c: pa.string() for c in
                                                                           ("note_id", "subject_id", "hadm_id", "note_type", "note_seq", "charttime", "storetime", "text")}))
    meta_w = text_w = None
    n = 0
    for b in rd:
        t = pa.Table.from_batches([b])
        n += t.num_rows
        meta = t.drop(["text"]).append_column("text_len", pa.compute.utf8_length(t["text"]))
        meta_w = meta_w or pq.ParquetWriter(SEALED / "radiology_meta.parquet", meta.schema)
        meta_w.write_table(meta)
        sub = t.filter(pa.compute.is_in(t["note_id"], value_set=want_arr))
        text_w = text_w or pq.ParquetWriter(SEALED / "radiology_text_subset.parquet", sub.schema)
        text_w.write_table(sub)
        log("rad", n)
    meta_w.close()
    text_w.close()


LAB_COLS = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "value", "valuenum", "ref_range_lower",
            "ref_range_upper", "flag", "priority"]


def do_labs():
    st = pl.read_parquet(SEALED / "edstays.parquet").select("subject_id", "stay_id", pl.col("hadm_id").alias("ed_hadm_id"), "intime", "outtime").sort("intime")
    rd = pacsv.open_csv(HOSP / "labevents.csv.gz", read_options=pacsv.ReadOptions(block_size=256 << 20),
                        convert_options=pacsv.ConvertOptions(include_columns=LAB_COLS, column_types={c: pa.string() for c in LAB_COLS}))
    w, n, kept = None, 0, 0
    for b in rd:
        df = pl.from_arrow(pa.Table.from_batches([b]))
        n += df.height
        df = df.with_columns(pl.col("subject_id").cast(pl.Int64), pl.col("charttime").str.strptime(pl.Datetime, TS, strict=False),
                             pl.col("storetime").str.strptime(pl.Datetime, TS, strict=False))
        df = df.filter(pl.col("charttime").is_not_null()).sort("charttime")
        j = df.join_asof(st, left_on="charttime", right_on="intime", by="subject_id", strategy="backward")
        j = j.filter(pl.col("stay_id").is_not_null() & (pl.col("charttime") <= pl.col("intime") + pl.duration(hours=72)))
        kept += j.height
        t = j.to_arrow()
        w = w or pq.ParquetWriter(SEALED / "labs_ed72h.parquet", t.schema)
        w.write_table(t.cast(w.schema))
        log("labs", n, "kept", kept)
    w.close()


if __name__ == "__main__":
    SEALED.mkdir(mode=0o700, exist_ok=True)
    for step in sys.argv[1:]:
        t0 = time.time()
        {"ed": do_ed, "ecgext": do_ecgext, "cardiac": do_cardiac, "rad": do_rad, "labs": do_labs}[step]()
        log("DONE", step, round(time.time() - t0, 1), "s")

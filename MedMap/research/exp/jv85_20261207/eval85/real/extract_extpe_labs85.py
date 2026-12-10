"""85회차: Ext-PE 환자의 D-dimer(50915·51196·52551)·NT-proBNP(50963)·트로포닌 T(51003, 기존 방식 — 추출만, 입력 안 함)·크레아티닌(50912)·백혈구(51301) 행만 원본 labevents.csv.gz 에서 스트리밍 추출 → local_protected/extpe_labs.parquet (세션 출력 없음, 건수만 outputs/real)."""
import json
from pathlib import Path
import pyarrow as pa, pyarrow.csv as pc, pyarrow.compute as C, pyarrow.parquet as pq
import polars as pl
A = Path(__file__).resolve().parents[2]
subs = pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv"), columns=["subject_id"], infer_schema_length=0)["subject_id"].unique().cast(pl.Int64).to_list()
S = pa.array(subs, pa.int64())
ITEMS = pa.array([50915, 51196, 52551, 50963, 51003, 50912, 51301], pa.int64())
cols = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "value", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "flag"]
ct = {"labevent_id": pa.int64(), "subject_id": pa.int64(), "hadm_id": pa.float64(), "specimen_id": pa.int64(), "itemid": pa.int64(), "charttime": pa.string(), "storetime": pa.string(),
      "value": pa.string(), "valuenum": pa.float64(), "valueuom": pa.string(), "ref_range_lower": pa.float64(), "ref_range_upper": pa.float64(), "flag": pa.string()}
rd = pc.open_csv(pa.input_stream(__import__("os").path.expanduser("~/medmap_ext_data/mimic4/mimiciv_3.1/hosp/labevents.csv.gz"), compression="gzip"),
                 read_options=pc.ReadOptions(block_size=1 << 26), convert_options=pc.ConvertOptions(include_columns=cols, column_types=ct))
parts, n_rows = [], 0
for b in rd:
    n_rows += b.num_rows
    m = C.and_(C.is_in(b.column("itemid"), value_set=ITEMS), C.is_in(b.column("subject_id"), value_set=S))
    t = pa.Table.from_batches([b]).filter(m)
    if t.num_rows:
        parts.append(t)
tab = pa.concat_tables(parts) if parts else None
out = A / "local_protected" / "extpe_labs85.parquet"
if tab is not None:
    pq.write_table(tab, out)
(A / "outputs/real/extract_extpe_labs85.json").write_text(json.dumps({"labevents_rows_scanned": n_rows, "rows_extpe_subjects": 0 if tab is None else tab.num_rows,
                                                                      "n_subjects_extpe": len(subs)}, indent=1))
print("done")

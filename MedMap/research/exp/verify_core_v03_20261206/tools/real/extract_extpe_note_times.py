"""Ext-PE note_id 의 원본 판독 시각(radiology.csv.gz charttime·storetime, 4자리 연도)만 추출 → local_protected/extpe_note_times.parquet. 본문 열은 저장하지 않음."""
import json
from pathlib import Path
import polars as pl, pyarrow as pa, pyarrow.csv as pc, pyarrow.compute as C, pyarrow.parquet as pq
A = Path(__file__).resolve().parents[2]
ids = pa.array(pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv"), columns=["note_id"], infer_schema_length=0)["note_id"].unique().to_list(), pa.string())
rd = pc.open_csv(pa.input_stream(__import__("os").path.expanduser("~/medmap_ext_data/mimic4/mimic-iv-note_2.2/note/radiology.csv.gz"), compression="gzip"),
                 read_options=pc.ReadOptions(block_size=1 << 26), parse_options=pc.ParseOptions(newlines_in_values=True), convert_options=pc.ConvertOptions(include_columns=["note_id", "subject_id", "charttime", "storetime"],
                                                                                                     column_types={"note_id": pa.string(), "subject_id": pa.string(), "charttime": pa.string(), "storetime": pa.string()}))
parts, n = [], 0
for b in rd:
    n += b.num_rows
    t = pa.Table.from_batches([b]).filter(C.is_in(b.column("note_id"), value_set=ids))
    if t.num_rows:
        parts.append(t)
tab = pa.concat_tables(parts)
pq.write_table(tab, A / "local_protected/extpe_note_times.parquet")
(A / "outputs/real/extract_extpe_note_times.json").write_text(json.dumps({"radiology_rows_scanned": n, "matched_notes": tab.num_rows, "extpe_note_ids": len(ids),
                                                                          "storetime_null": int(C.sum(C.is_null(tab.column("storetime"))).as_py() or 0)}, indent=1))
print("ok")

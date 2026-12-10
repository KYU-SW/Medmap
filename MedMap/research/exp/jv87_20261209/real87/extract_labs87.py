"""87회차: 코호트 환자의 관심 검사 행만 labevents.csv.gz(2.6GB)에서 스트리밍 추출 → local_protected/labs87.parquet. 출력은 건수만."""
import json, sys
from pathlib import Path
import pyarrow as pa, pyarrow.csv as pc, pyarrow.compute as C, pyarrow.parquet as pq
import polars as pl
H = Path(__file__).resolve().parents[1]
ITEMS = {50809: "GLUCOSE", 50931: "GLUCOSE", 52569: "GLUCOSE", 52027: "GLUCOSE", 50811: "HEMOGLOBIN", 51222: "HEMOGLOBIN", 51640: "HEMOGLOBIN",
         50813: "LACTATE", 52442: "LACTATE", 53154: "LACTATE", 50818: "PCO2", 50821: "PO2", 50852: "HBA1C", 50889: "CRP", 50912: "CREATININE", 52546: "CREATININE",
         52024: "CREATININE", 50915: "DDIMER", 51196: "DDIMER", 52551: "DDIMER", 50924: "FERRITIN", 50963: "NTPROBNP", 51002: "TROPONIN_I", 52642: "TROPONIN_I",
         51003: "TROPONIN_T", 51301: "WBC", 51755: "WBC", 51756: "WBC", 50910: "CK", 50954: "LDH"}
SRC = Path.home() / "medmap_ext_data/mimic4/mimiciv_3.1/hosp/labevents.csv.gz"
OUT = H / "local_protected/labs87.parquet"


def main():
    subj = pl.read_parquet(H / "local_protected/cohort87.parquet", columns=["subject_id"])["subject_id"].unique().cast(pl.Int64).to_list()
    cols = ["subject_id", "hadm_id", "itemid", "charttime", "storetime", "value", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "flag"]
    ct = {c: pa.string() for c in cols}
    ct.update(subject_id=pa.int64(), itemid=pa.int64())
    rd = pc.open_csv(pa.input_stream(str(SRC), compression="gzip"), read_options=pc.ReadOptions(block_size=1 << 26),
                     convert_options=pc.ConvertOptions(include_columns=cols, column_types=ct))
    sset, iset = pa.array(sorted(subj), type=pa.int64()), pa.array(sorted(ITEMS), type=pa.int64())
    w, n_in, n_out = None, 0, 0
    for b in rd:
        t = pa.Table.from_batches([b])
        n_in += t.num_rows
        t = t.filter(C.and_(C.is_in(t["subject_id"], value_set=sset), C.is_in(t["itemid"], value_set=iset)))
        if t.num_rows:
            if w is None:
                w = pq.ParquetWriter(str(OUT), t.schema)
            w.write_table(t)
            n_out += t.num_rows
    if w:
        w.close()
    rep = {"rows_scanned": n_in, "rows_kept": n_out, "subjects": len(subj)}
    (H / "outputs/real87/labs87_counts.json").write_text(json.dumps(rep))
    print(json.dumps(rep))


if __name__ == "__main__":
    main()

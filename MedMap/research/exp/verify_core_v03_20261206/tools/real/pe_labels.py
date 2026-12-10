"""Ext-PE 라벨 범주·시각 결측 집계(숫자·범주명만). 출력 outputs/real/extpe_labels.json"""
import json
from pathlib import Path
import polars as pl
A = Path(__file__).resolve().parents[2]
d = pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv"), columns=["note_id", "subject_id", "hadm_id", "Type_of_PE", "charttime", "storetime"], infer_schema_length=0)
out = {"n_rows": d.height, "n_subjects": d["subject_id"].n_unique(), "n_hadm_null": d["hadm_id"].is_null().sum() + (d["hadm_id"] == "").sum(),
       "charttime_null": d["charttime"].is_null().sum(), "storetime_null": d["storetime"].is_null().sum(),
       "type_counts": {str(k): v for k, v in d.group_by("Type_of_PE").len().iter_rows()}}
(A / "outputs/real/extpe_labels.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("ok")

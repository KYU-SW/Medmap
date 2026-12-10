"""Ext-PE 시각 문자열 형식 패턴 집계(숫자→d, 값 없음)."""
import json, re
from collections import Counter
from pathlib import Path
import polars as pl
A = Path(__file__).resolve().parents[2]
d = pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv"), columns=["charttime", "storetime"], infer_schema_length=0)
lab = pl.read_parquet(A / "local_protected/extpe_labs.parquet", columns=["charttime", "storetime"])
out = {k: dict(Counter(re.sub(r"\d", "d", str(x)) for x in d[k].to_list()).most_common(5)) for k in ("charttime", "storetime")}
out["lab_schema"] = {k: str(v) for k, v in lab.schema.items()}
out["lab_charttime"] = dict(Counter(re.sub(r"\d", "d", str(x)) for x in lab["charttime"].head(2000).to_list()).most_common(3))
(A / "outputs/real/pe_timefmt.json").write_text(json.dumps(out, indent=1)); print("ok")

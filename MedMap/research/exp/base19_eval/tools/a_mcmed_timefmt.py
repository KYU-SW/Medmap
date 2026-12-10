"""MC-MED 시각 열 형식 패턴 개수(값 미출력, 79회차)."""
import json, re
from pathlib import Path
import polars as pl
MC = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mc-med"))
P = {"iso_space": r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", "iso_space_frac": r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+$", "iso_T": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}",
     "iso_min": r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$", "iso_tz": r"[+-]\d{2}:?\d{2}$|Z$", "us_slash": r"^\d{1,2}/\d{1,2}/\d{2,4}", "empty": r"^$"}
out = {}
for f, cols in (("visits.csv", ["Arrival_time", "Dispo_time"]), ("labs.csv", ["Order_time", "Result_time"])):
    df = pl.scan_csv(MC / f, infer_schema=False).select(cols).head(200000).collect()
    for c in cols:
        s = df[c].fill_null("")
        out[f"{f}:{c}"] = {k: int(s.str.contains(rx).sum()) for k, rx in P.items()} | {"n": len(s), "len_mode": int(s.str.len_chars().mode()[0])}
Path("outputs/s3_lab_full/mcmed_timefmt.json").write_text(json.dumps(out, indent=1))

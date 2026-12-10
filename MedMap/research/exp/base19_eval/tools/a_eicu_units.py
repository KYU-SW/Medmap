"""eICU 검사 이름별 단위 수(값·이름 미출력, 숫자만, 79회차)."""
import json
from pathlib import Path
import polars as pl
lab = pl.scan_parquet(Path.home() / "medmap_ext_data/cache/b19_conv/eicu_lab_dev.parquet")
u = lab.group_by(["labname", "labmeasurenamesystem"]).agg(pl.len().alias("n")).collect()
per = u.group_by("labname").agg([pl.len().alias("n_units"), pl.col("labmeasurenamesystem").is_null().sum().alias("has_null"), pl.col("n").sum().alias("rows"),
                                 pl.col("n").max().alias("top")])
out = {"labnames": per.height, "labnames_multi_unit": int((per["n_units"] > 1).sum()), "labnames_with_null_unit": int((per["has_null"] > 0).sum()),
       "rows_total": int(per["rows"].sum()), "rows_not_in_top_unit": int((per["rows"] - per["top"]).sum()),
       "unit_null_rows": int(u.filter(pl.col("labmeasurenamesystem").is_null())["n"].sum())}
Path("outputs/s3_eicu/units_summary.json").write_text(json.dumps(out))

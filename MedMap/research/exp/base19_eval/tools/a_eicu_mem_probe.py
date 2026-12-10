"""eICU 진단 개념 표 메모리 실측(79회차, 숫자만)."""
import json, resource, sqlite3, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "base19_engine" / "stats"))
import polars as pl
import build_eicu_lab as B
t = time.time()
sp = pl.read_parquet(B.SPLIT).filter(pl.col("split") == "DEV")
kb = sqlite3.connect(f"file:{B.KB}?mode=ro", uri=True)
vd = B.eicu_visit_concepts(B.Concepts(kb), set(sp["patientunitstayid"].cast(pl.Int64).to_list()))
Path("outputs/s3_eicu").mkdir(parents=True, exist_ok=True)
Path("outputs/s3_eicu/mem_probe.json").write_text(json.dumps({"vd_rows": vd.height, "vd_mb": round(vd.estimated_size() / 1e6, 1),
    "peak_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2), "sec": round(time.time() - t)}))

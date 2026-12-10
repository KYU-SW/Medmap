"""정성 결과(수치 없음) 미해석 문자열의 '모양' 분포(값 자체는 저장·출력 안 함, 79회차). 제한 자료 → safe_run 경유, 출력은 숫자 JSON."""
import json, re, sys
from pathlib import Path
import polars as pl
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "base19_engine" / "stats"))
import build_lablik_v2 as B
pq = Path.home() / "medmap_ext_data/cache/b19_conv/mimic4_labevents_dev.parquet"
vc = (pl.scan_parquet(pq).filter(pl.col("valuenum").is_null() & pl.col("value").is_not_null()).group_by("value").agg(pl.len().alias("n")).collect(engine="streaming"))
qm = B.qual_map(vc["value"].to_list())
SH = [("UNDERSCORE_MASK", r"^_+$"), ("NUM_RANGE", r"^\d+(\.\d+)?\s*-\s*\d+(\.\d+)?$"), ("NUM_WITH_UNIT_OR_TEXT", r"^\d"), ("PLUS_GRADE", r"^\+|\+$"),
      ("WORD_1", r"^[A-Za-z]+$"), ("WORDS_2_3", r"^[A-Za-z]+( [A-Za-z]+){1,2}$"), ("LONG_TEXT_GT30", r"^.{31,}$")]
out = {"distinct": 0, "rows": 0, "shapes_rows": {}, "shapes_distinct": {}}
for v, n in vc.iter_rows():
    if qm.get(v) != "UNKNOWN":
        continue
    t = str(v).strip(); out["distinct"] += 1; out["rows"] += n
    s = "EMPTY_OR_SPACE" if t == "" else next((k for k, rx in SH if re.search(rx, t)), None)
    if s is None and not re.search(r"[A-Za-z0-9]", t):
        s = "NO_ALNUM:" + "".join(sorted({"sym" if not c.isspace() else "sp" for c in t}))
    if s is None:
        feats = [("lt_gt", "[<>]"), ("digit", r"\d"), ("slash", "/"), ("dot", r"\."), ("hyphen", "-"), ("colon", ":"), ("paren", r"[()]"), ("space", " "), ("comma", ","), ("eq", "="), ("pct", "%")]
        s = "OTHER:" + "+".join(k for k, rx in feats if re.search(rx, t)) + f":len{min(len(t)//5*5, 30)}"
    out["shapes_rows"][s] = out["shapes_rows"].get(s, 0) + n; out["shapes_distinct"][s] = out["shapes_distinct"].get(s, 0) + 1
Path(Path(__file__).resolve().parents[1] / "outputs/s3_lab_full/qual_unrecognized_shapes.json").write_text(json.dumps(out, indent=1))

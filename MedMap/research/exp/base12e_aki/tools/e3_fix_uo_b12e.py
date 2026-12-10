"""E3 오류 수정: e123_build 의 소변량 읽기에서 polars 열 순서(파일 순서: hadm_id, charttime, itemid, value)를 (hadm_id, itemid, charttime, value)로 가정 → 시각에 itemid 가 들어감(1970 시각).
SCr 정답·입력 파일은 영향 없음. ref_scr_{p}_bugUO.jsonl 을 읽어 uo 만 열 이름으로 다시 만들어 ref_scr_{p}.jsonl 로 쓴다(bug 판 보존)."""
import json
from collections import defaultdict
from pathlib import Path
import pandas as pd
import polars as pl
HERE = Path(__file__).resolve().parents[1]; LP = HERE / "local_protected"
UO = [226557, 226558, 226559, 226560, 226561, 226563, 226564, 226565, 226566, 226567, 226584, 226627, 226631, 226713, 227489]
hs = set()
for p in ("A", "B"):
    for ln in (LP / f"ref_scr_{p}_bugUO.jsonl").read_text(encoding="utf-8").splitlines():
        hs.add(json.loads(ln)["hadm_id"])
oe = pl.read_csv("<WINDOWS_HOME>/Downloads/mimic_raw/mimiciv_3.1/icu/outputevents.csv.gz", columns=["hadm_id", "itemid", "charttime", "value"],
                 schema_overrides={"hadm_id": pl.Utf8, "value": pl.Float64}).filter(pl.col("itemid").is_in(UO) & pl.col("hadm_id").is_in(list(hs)))
uo = defaultdict(list)
for h, t, v in oe.select("hadm_id", "charttime", "value").iter_rows():
    if v is not None and v >= 0:
        uo[h].append((pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%S") + "+00:00", float(v)))
for p in ("A", "B"):
    out = LP / f"ref_scr_{p}.jsonl"
    assert not out.exists()
    with open(out, "w", encoding="utf-8") as f:
        for ln in (LP / f"ref_scr_{p}_bugUO.jsonl").read_text(encoding="utf-8").splitlines():
            x = json.loads(ln); x["uo"] = sorted(uo.get(x["hadm_id"], [])); f.write(json.dumps(x) + "\n")
print("fixed", sum(len(v) for v in uo.values()))

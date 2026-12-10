"""MIMIC-IV labevents 원본에서 T2D·철결핍 평가 검사 5종만 검체 번호(specimen_id) 포함 추출(3-4 재평가용). 제한 자료 — safe_run 으로만 실행.
대상 환자 = v0.3 run_mimic 과 같은 DEV2(BASE-12C DEV − TEST2). 줄 단위 스트리밍(전체 압축 해제를 메모리에 올리지 않음).
출력: local_protected/t2d_id_labs_raw.parquet(환자 단위 — 세션에서 읽지 않음) · outputs/extract_specimen.json(집계 숫자만).
대조: 기존 변환본(mimic4_labevents_dev.parquet)의 같은 검사·같은 환자 행 수와 비교(같은 원천인지 확인)."""
import csv
import gzip
import json
import sys
import time
from pathlib import Path

import polars as pl

H = Path(__file__).resolve().parents[1]
EXP = H.parent
SRC = Path.home() / "medmap_ext_data/mimic4/mimiciv_3.1/hosp/labevents.csv.gz"
CONV = Path.home() / "medmap_ext_data/cache/b19_conv/mimic4_labevents_dev.parquet"
ITEMS = {"50852", "50931", "52569", "50924", "50889"}


def dev2_subjects():
    d = pl.read_parquet(EXP / "base12_eval_design/local_protected/split_b12c.parquet")
    t2 = set(pl.read_parquet(EXP / "base12_eval_design/local_protected/split_test2.parquet")["subject_id"].cast(pl.Utf8))
    return {s for s, sp in zip(d["subject_id"].cast(pl.Utf8), d["split"]) if sp == "DEV" and s not in t2}


def main():
    t0 = time.time()
    dev = dev2_subjects()
    rows, n = [], 0
    with gzip.open(SRC, "rt", newline="") as f:
        r = csv.reader(f)
        head = next(r)
        ix = {k: i for i, k in enumerate(head)}
        for rec in r:
            n += 1
            if rec[ix["itemid"]] not in ITEMS or rec[ix["subject_id"]] not in dev:
                continue
            rows.append({k: rec[ix[k]] for k in ("labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "valuenum", "valueuom",
                                                 "ref_range_lower", "ref_range_upper", "flag")})
    df = pl.DataFrame(rows).with_columns(
        pl.col("itemid").cast(pl.Int64), pl.col("valuenum").cast(pl.Float64, strict=False),
        pl.col("ref_range_lower").cast(pl.Float64, strict=False), pl.col("ref_range_upper").cast(pl.Float64, strict=False),
        pl.col("charttime").str.to_datetime(strict=False), pl.col("storetime").str.to_datetime(strict=False))
    df.write_parquet(H / "local_protected/t2d_id_labs_raw.parquet")
    conv = (pl.scan_parquet(CONV).filter(pl.col("itemid").is_in([int(x) for x in ITEMS])).select(["subject_id", "itemid"]).collect()
            .with_columns(pl.col("subject_id").cast(pl.Utf8)).filter(pl.col("subject_id").is_in(list(dev))))
    stats = {"lines_scanned": n, "rows_extracted": df.height, "rows_by_item": {str(k): v for k, v in zip(*df.group_by("itemid").len().sort("itemid").to_dict(as_series=False).values())},
             "conv_rows_same_items_dev2": conv.height, "specimen_null": int(df["specimen_id"].is_in(["", None]).sum()),
             "storetime_null": int(df["storetime"].is_null().sum()), "charttime_null": int(df["charttime"].is_null().sum()),
             "store_before_chart": int(((df["storetime"] < df["charttime"]) & df["storetime"].is_not_null()).sum()), "sec": round(time.time() - t0, 1)}
    (H / "outputs/extract_specimen.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
    print("done", stats["rows_extracted"], stats["sec"])


if __name__ == "__main__":
    sys.exit(main())

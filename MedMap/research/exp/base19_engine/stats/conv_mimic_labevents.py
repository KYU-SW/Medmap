"""BASE-19 A — MIMIC-IV labevents 1회 변환(2026-12-05, 79회차): 개발 허용 환자 행만, 필요한 열만 parquet 로.

목적: 검사 통계(build_lablik_mimic_full.py)가 2.6GB gz 원본을 τ 변형마다 다시 풀지 않도록 디스크 기반 중간 산출물을 만든다.
- 허용 환자 = b19_guard.mimic4_allowed (DEV2·EXTPE_DEV·DEMO). 봉인·시험 환자 행은 변환 파일에 넣지 않는다.
- 열: subject_id, hadm_id(없을 수 있음), itemid, charttime, storetime, value, valuenum, valueuom, ref_range_lower, ref_range_upper, flag
- 원본은 읽기만(삭제·수정 없음). 출력: ~/medmap_ext_data/cache/b19_conv/mimic4_labevents_dev.parquet (재배포 금지 경로)
- 집계 숫자만 outputs/s3_lab_full/conv_mimic_labevents.json 에 남긴다. 실행은 tools/safe_run.py 경유.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pv
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
import b19_guard as G  # noqa: E402

H = Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp"
OUTD = Path.home() / "medmap_ext_data" / "cache" / "b19_conv"
OUT = OUTD / "mimic4_labevents_dev.parquet"
REP = EXP / "base19_eval" / "outputs" / "s3_lab_full" / "conv_mimic_labevents.json"
COLS = ["subject_id", "hadm_id", "itemid", "charttime", "storetime", "value", "valuenum", "valueuom",
        "ref_range_lower", "ref_range_upper", "flag"]
TYPES = {"subject_id": pa.int64(), "hadm_id": pa.int64(), "itemid": pa.int64(), "charttime": pa.timestamp("s"),
         "storetime": pa.timestamp("s"), "value": pa.string(), "valuenum": pa.float64(), "valueuom": pa.string(),
         "ref_range_lower": pa.float64(), "ref_range_upper": pa.float64(), "flag": pa.string()}


def main():
    t0 = time.time()
    OUTD.mkdir(parents=True, exist_ok=True)
    REP.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        raise SystemExit("output exists — 덮어쓰기 금지(새 이름 사용)")
    with gzip.open(H / "patients.csv.gz", "rb") as f:
        subj = pv.read_csv(f, convert_options=pv.ConvertOptions(include_columns=["subject_id"]))["subject_id"].to_pylist()
    allowed = pa.array(sorted(s for s in subj if G.mimic4_allowed(int(s))), type=pa.int64())
    tmp = OUT.with_suffix(".parquet.part")
    n_in = n_out = n_nohadm = n_nostore = 0
    with gzip.open(H / "labevents.csv.gz", "rb") as f:
        rd = pv.open_csv(f, read_options=pv.ReadOptions(block_size=64 << 20),
                         convert_options=pv.ConvertOptions(include_columns=COLS, column_types=TYPES,
                                                           timestamp_parsers=["%Y-%m-%d %H:%M:%S"]))
        w = None
        for b in rd:
            t = pa.Table.from_batches([b]).select(COLS)
            n_in += t.num_rows
            t = t.filter(pc.is_in(t["subject_id"], value_set=allowed))
            n_out += t.num_rows
            n_nohadm += t.num_rows - pc.sum(pc.is_valid(t["hadm_id"])).as_py() if t.num_rows else 0
            n_nostore += t.num_rows - pc.sum(pc.is_valid(t["storetime"])).as_py() if t.num_rows else 0
            if w is None:
                w = pq.ParquetWriter(tmp, t.schema, compression="zstd")
            w.write_table(t)
        if w is not None:
            w.close()
    tmp.rename(OUT)
    REP.write_text(json.dumps({"rows_source": n_in, "rows_dev_allowed": n_out, "subjects_allowed": len(allowed),
                               "rows_no_hadm": n_nohadm, "rows_no_storetime": n_nostore,
                               "bytes_out": OUT.stat().st_size, "sec": round(time.time() - t0)}, indent=1))


if __name__ == "__main__":
    main()

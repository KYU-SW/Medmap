"""체류별 흉부 영상 판독문 본문(판단 시점까지 저장된 것만) → local_protected/radtext90.jsonl. 화면 = 개수만, 원문 출력 없음.
시간 기준 = build_cases87 과 같음: 촬영 charttime ≥ 응급실 도착 − 6시간, 판독 storetime ≤ 응급실 퇴실. 대상 판독 = rad87.parquet(흉부 영상) 의 note_id."""
import csv, gzip, json, sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import polars as pl

csv.field_size_limit(sys.maxsize)
H90 = Path(__file__).resolve().parents[1]
H87 = H90.parent / "jv87_20261209"
NOTE = Path.home() / "medmap_ext_data/mimic4/mimic-iv-note_2.2/note/radiology.csv.gz"


def main():
    co = pl.read_parquet(H87 / "local_protected/cohort87.parquet").select(["subject_id", "stay_id", "intime", "outtime"])
    co = co.with_columns([pl.col("subject_id").cast(pl.Utf8), pl.col("stay_id").cast(pl.Utf8),
                          pl.col("intime").cast(pl.Utf8).str.to_datetime(strict=False), pl.col("outtime").cast(pl.Utf8).str.to_datetime(strict=False)])
    rad = pl.read_parquet(H87 / "local_protected/rad87.parquet").select(["note_id", "subject_id", "charttime", "storetime"])
    rad = rad.with_columns([pl.col("subject_id").cast(pl.Utf8), pl.col("charttime").cast(pl.Utf8).str.to_datetime(strict=False),
                            pl.col("storetime").cast(pl.Utf8).str.to_datetime(strict=False)])
    stays_by_subj = defaultdict(list)
    for r in co.iter_rows(named=True):
        stays_by_subj[r["subject_id"]].append(r)
    note_to_stays = defaultdict(list)
    for r in rad.iter_rows(named=True):
        if r["storetime"] is None or r["charttime"] is None:
            continue
        for s in stays_by_subj.get(r["subject_id"], []):
            if s["intime"] is None or s["outtime"] is None:
                continue
            if r["charttime"] >= s["intime"] - timedelta(hours=6) and r["storetime"] <= s["outtime"]:
                note_to_stays[r["note_id"]].append((s["stay_id"], r["storetime"]))
    texts = defaultdict(list)
    with gzip.open(NOTE, "rt", newline="") as fh:
        for row in csv.DictReader(fh):
            hit = note_to_stays.get(row["note_id"])
            if hit:
                for sid, st in hit:
                    texts[sid].append((st, row["text"] or ""))
    out = H90 / "local_protected/radtext90.jsonl"
    with out.open("w") as fo:
        for sid, xs in texts.items():
            xs.sort(key=lambda t: t[0])
            fo.write(json.dumps({"stay_id": sid, "text": "\n".join(t for _, t in xs)}) + "\n")
    print(f"RADTEXT_DONE stays_with_text {len(texts)} of {co.height} notes_matched {len(note_to_stays)}")


if __name__ == "__main__":
    main()

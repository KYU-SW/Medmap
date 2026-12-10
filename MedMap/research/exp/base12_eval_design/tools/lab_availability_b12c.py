"""BASE-12C 검사 가용성 집계 — 기존 만성질환 보유 성인 입원에서 입원 후 24시간(T24) 안에 채취·저장(storetime ≤ T24)된 검사 유무.
입력만 본다(정답·예측과 연결하지 않음). TEST 는 집계 개수만, DEV 도 집계만. 환자별 값은 저장하지 않는다.
labevents 2.6GB gz → pandas 청크(usecols) 스트리밍."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

import pandas as pd
import polars as pl

R = Path("<WINDOWS_HOME>/Downloads/mimic_raw/mimiciv_3.1/hosp")
OUT = Path(__file__).resolve().parents[1]
ITEMS = {"SCR": [50912, 52546], "HB": [51222, 50811, 51640], "FERRITIN": [50924], "IRON": [50952], "TRANSFERRIN_TIBC": [50998, 50953],
         "MCV": [51250], "TNT": [51003], "TNI": [51002, 52642], "NTPROBNP": [50963], "HBA1C": [50852], "DDIMER": [50915, 51196, 52551],
         "UACR": [51070], "GLU": [50931, 50809], "BUN": [51006], "K": [50971], "LACTATE": [50813], "WBC": [51301], "CRP": [50889]}
IT2 = {i: k for k, v in ITEMS.items() for i in v}


def main():
    adm = pl.read_parquet(OUT / "local_protected/admissions_b12c.parquet").filter((pl.col("split") != "EXCLUDED") & (pl.col("prior_chronic") != ""))
    ad = pl.read_csv(R / "admissions.csv.gz", columns=["hadm_id", "admittime"], schema_overrides={"hadm_id": pl.Utf8})
    adm = adm.join(ad, on="hadm_id", how="left")
    win = defaultdict(list)
    for s, h, g, pc, cur, at in adm.select("subject_id", "hadm_id", "split", "prior_chronic", "current_dx", "admittime").iter_rows():
        t0 = pd.Timestamp(at)
        win[int(s)].append((t0, t0 + timedelta(hours=24), h, g))
    have = defaultdict(set)
    n = 0
    for ch in pd.read_csv(R / "labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime"], chunksize=2_000_000):
        ch = ch[ch.itemid.isin(IT2.keys()) & ch.subject_id.isin(win.keys())]
        if ch.empty:
            n += 1
            continue
        ct, st = pd.to_datetime(ch.charttime), pd.to_datetime(ch.storetime)
        for s, it, c, a in zip(ch.subject_id, ch.itemid, ct, st):
            if pd.isna(a):
                continue
            for t0, t1, h, g in win[s]:
                if t0 - timedelta(hours=6) <= c <= t1 and a <= t1:      # ED 체류 중 채취(입원 6시간 전부터) 포함, 결과 저장이 T24 이전
                    have[h].add(IT2[it])
        n += 1
        print("chunk", n, flush=True)
    res = defaultdict(lambda: Counter())
    tot = Counter()
    for s, h, g, pc, cur in adm.select("subject_id", "hadm_id", "split", "prior_chronic", "current_dx").iter_rows():
        for c in pc.split(","):
            key = f"{g}|prior:{c}"
            tot[key] += 1
            for k in have.get(h, ()):
                res[key][k] += 1
    out = {"window": "입원 6시간 전 ~ 입원 후 24시간 채취 · 결과 저장 ≤ 입원 후 24시간", "items": ITEMS,
           "by_group": {k: {"admissions": tot[k], "pct_with": {i: round(res[k][i] / tot[k], 3) for i in ITEMS}} for k in sorted(tot)}}
    (OUT / "outputs/lab_availability_t24_b12c.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()

"""BASE-12C T24 입력 생성(PREREG v1 + 변경 1·2). 입력 파일과 정답 파일을 따로 쓴다(예측 단계는 정답 파일을 읽지 않음).

  --split DEV  : 1차 집단 DEV 해시 표본 3,000(A 2,000 + B 1,000)
  --split TEST : M12 동결 파일(outputs/freeze_m12_b12c.json)이 있어야만 실행 — 1차 집단 시험군 전체
요청 형식 = BASE-10B eval_mimic_demo_b10b.build_requests 와 같음(검사 8종·단위 원본·가용 시각·참고범위·12개 고정 working_diagnoses).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import pandas as pd
import polars as pl

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import split_guard_b12c as SG  # noqa: E402

R = Path("<WINDOWS_HOME>/Downloads/mimic_raw/mimiciv_3.1/hosp")
LP = HERE / "local_protected"
LABMAP = {50912: "SCR", 50852: "HBA1C", 50931: "GLU", 50924: "FERRITIN", 51222: "HB", 51003: "TNT", 50963: "NTPROBNP", 50889: "CRP"}
LABELS = ["급성 신손상", "만성 신장병", "제2형 당뇨병", "철결핍", "철결핍성 빈혈", "심부전", "급성 심근경색", "폐색전증", "폐렴", "COPD", "COPD 급성 악화", "폐암"]
UTC = "+00:00"


def iso(t: pd.Timestamp) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S") + UTC


def population(split: str) -> pl.DataFrame:
    a = pl.read_parquet(LP / "admissions_b12c.parquet")          # 입원 시각 순(환자별)
    a = a.with_columns(pl.int_range(pl.len()).alias("_ord"))
    prev_aki = []
    seen = defaultdict(bool)
    for s, cur in a.select("subject_id", "current_dx").iter_rows():
        prev_aki.append(seen[s])
        if "AKI" in (cur or "").split(","):
            seen[s] = True
    a = a.with_columns(pl.Series("prior_aki", prev_aki))
    a = a.filter((pl.col("split") == split) & ~pl.col("prior_aki") &
                 (pl.col("prior_chronic").str.contains("CKD") | pl.col("prior_chronic").str.contains("HF")))
    ad = pl.read_csv(R / "admissions.csv.gz", columns=["hadm_id", "admittime", "dischtime", "edregtime"], schema_overrides={"hadm_id": pl.Utf8})
    pt = pl.read_csv(R / "patients.csv.gz", columns=["subject_id", "gender", "anchor_age", "anchor_year"], schema_overrides={"subject_id": pl.Utf8})
    return a.join(ad, on="hadm_id", how="left").join(pt, on="subject_id", how="left").filter(pl.col("anchor_age") >= 18)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["DEV", "TEST"], required=True)
    a = ap.parse_args()
    if a.split == "TEST" and not (HERE / "outputs/freeze_m12_b12c.json").exists():
        raise SystemExit("M12 동결 전 시험군 입력 생성 금지")
    pop = population(a.split)
    if a.split == "DEV":
        SG.assert_dev_only(pop["subject_id"].unique().to_list())
        pop = pop.with_columns(pl.col("hadm_id").map_elements(lambda h: hashlib.sha256(("B12C-DEV|" + h).encode()).hexdigest(), return_dtype=pl.Utf8).alias("_k")).sort("_k").head(3000)
        pop = pop.with_columns(pl.Series("dev_part", ["A"] * min(2000, pop.height) + ["B"] * max(0, pop.height - 2000)))
    else:
        pop = pop.with_columns(pl.lit("TEST").alias("dev_part"))
    rows = list(pop.select("subject_id", "hadm_id", "admittime", "dischtime", "edregtime", "gender", "anchor_age", "anchor_year", "prior_chronic", "current_dx", "dev_part").iter_rows())
    win = defaultdict(list)
    meta = {}
    for s, h, at, dt, er, g, aa, ay, pc, cur, part in rows:
        t0 = pd.Timestamp(at)
        T = min(t0 + timedelta(hours=24), pd.Timestamp(dt))
        es = pd.Timestamp(er) if er and pd.Timestamp(er) < t0 else t0
        meta[h] = (s, T, es, g, aa, ay, pc, cur, part)
        win[int(s)].append((h, T))
    labs = defaultdict(list)
    for ch in pd.read_csv(R / "labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper"], chunksize=2_000_000):
        ch = ch[ch.itemid.isin(LABMAP.keys()) & ch.subject_id.isin(win.keys()) & ch.valuenum.notna() & ch.storetime.notna()]
        if ch.empty:
            continue
        ct, st = pd.to_datetime(ch.charttime), pd.to_datetime(ch.storetime)
        for s, it, c, sto, v, u, lo, hi in zip(ch.subject_id, ch.itemid, ct, st, ch.valuenum, ch.valueuom, ch.ref_range_lower, ch.ref_range_upper):
            for h, T in win[s]:
                if sto <= T and c <= T and c >= T - timedelta(days=730):
                    x = {"test": LABMAP[it], "value": float(v), "unit": u if isinstance(u, str) and u.strip() else None, "collected_at": iso(c), "available_at": iso(sto)}
                    if not (pd.isna(lo) or pd.isna(hi)):
                        x["ref"] = [float(lo), float(hi)]
                    if x["test"] == "TNT":
                        x["method"] = "cTnT(MIMIC 51003 — 고감도 여부 미확인)"
                    labs[h].append(x)
    req_out = LP / f"t24_{a.split}_req.jsonl"
    ref_out = LP / f"t24_{a.split}_ref.parquet"
    if req_out.exists() or ref_out.exists():
        raise SystemExit(f"이미 있음(덮어쓰지 않음): {req_out}")
    refs = []
    with open(req_out, "w", encoding="utf-8") as f:
        for h, (s, T, es, g, aa, ay, pc, cur, part) in meta.items():
            L = sorted(labs.get(h, []), key=lambda x: (x["collected_at"], x["test"], x["value"]))
            req = {"patient_id": f"S{s}", "as_of": iso(T), "encounter_start": iso(es),
                   "demographics": {"age": int(min(aa + (T.year - ay), 120)), "sex": "M" if g == "M" else "F"},
                   "labs": L, "working_diagnoses": [{"label": v, "entered_at": iso(T)} for v in LABELS]}
            f.write(json.dumps({"hadm_id": h, "subject_id": s, "part": part, "req": req}, ensure_ascii=False) + "\n")
            refs.append((h, s, part, "AKI" in (cur or "").split(","), "CKD" in pc, "HF" in pc, pc))
    pl.DataFrame(refs, schema=["hadm_id", "subject_id", "part", "aki_pos", "prior_ckd", "prior_hf", "prior_chronic"], orient="row").write_parquet(ref_out)
    print(json.dumps({"split": a.split, "n_adm": len(meta), "n_subj": len({m[0] for m in meta.values()}), "n_with_scr": sum(any(x["test"] == "SCR" for x in labs.get(h, [])) for h in meta),
                      "aki_pos": sum(r[3] for r in refs)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

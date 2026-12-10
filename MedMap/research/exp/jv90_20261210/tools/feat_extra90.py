"""추가 특징(판단 시점 = 응급실 퇴실까지 알 수 있던 것만) → local_protected/feat_extra90.jsonl. 화면 출력 = 개수만.
- 응급실 진단 목록: 1순위 외 진단의 ICD 앞 3자리·장(첫 글자), 진단 수
- 응급실 투약(pyxis, charttime ≤ 퇴실): 약 이름 첫 단어(소문자), 투약 수
- 집에서 먹던 약(medrecon, 응급실 기록): 약 분류(etcdescription)
- 나이(anchor_age + 도착 연도 − anchor_year), 이 체류 전 입원 수(1년·전체)
"""
import json
from collections import defaultdict
from pathlib import Path

import polars as pl

H90 = Path(__file__).resolve().parents[1]
H87 = H90.parent / "jv87_20261209"
ED = Path.home() / "medmap_ext_data/mimic4/mimic-iv-ed-2.2/ed"
HOSP = Path.home() / "medmap_ext_data/mimic4/mimiciv_3.1/hosp"
OUT = H90 / "local_protected/feat_extra90.jsonl"


def main():
    co = pl.read_parquet(H87 / "local_protected/cohort87.parquet").select(["subject_id", "stay_id", "intime", "outtime"])
    co = co.with_columns([pl.col("subject_id").cast(pl.Utf8), pl.col("stay_id").cast(pl.Utf8),
                          pl.col("intime").cast(pl.Utf8).str.to_datetime(strict=False), pl.col("outtime").cast(pl.Utf8).str.to_datetime(strict=False)])
    stays = set(co["stay_id"].to_list())
    subj = set(co["subject_id"].to_list())
    f = defaultdict(dict)
    # 응급실 진단 목록
    dx = pl.read_csv(ED / "diagnosis.csv.gz", infer_schema_length=0).filter(pl.col("stay_id").is_in(stays))
    for r in dx.iter_rows(named=True):
        d = f[r["stay_id"]]
        d["eddx|n"] = d.get("eddx|n", 0) + 1
        if r["seq_num"] != "1":
            code = (r["icd_code"] or "").strip()
            d[f"eddx2|{r['icd_version']}|{code[:3]}"] = 1.0
            d[f"eddx2ch|{r['icd_version']}|{code[:1]}"] = 1.0
    # 응급실 투약(퇴실 전)
    out_t = {r["stay_id"]: r["outtime"] for r in co.iter_rows(named=True)}
    px = pl.read_csv(ED / "pyxis.csv.gz", infer_schema_length=0).filter(pl.col("stay_id").is_in(stays))
    px = px.with_columns(pl.col("charttime").str.to_datetime(strict=False))
    for r in px.iter_rows(named=True):
        t = out_t.get(r["stay_id"])
        if t is None or r["charttime"] is None or r["charttime"] > t:
            continue
        d = f[r["stay_id"]]
        d["edmed|n"] = d.get("edmed|n", 0) + 1
        name = (r["name"] or "").strip().lower().split(" ")[0]
        if name:
            d[f"edmed|{name}"] = 1.0
    # 집에서 먹던 약 분류
    mr = pl.read_csv(ED / "medrecon.csv.gz", infer_schema_length=0, columns=["stay_id", "etcdescription"]).filter(pl.col("stay_id").is_in(stays))
    for r in mr.iter_rows(named=True):
        c = (r["etcdescription"] or "").strip()
        if c:
            d = f[r["stay_id"]]
            d[f"homemed|{c}"] = 1.0
            d["homemed|n"] = d.get("homemed|n", 0) + 1
    # 나이·이전 입원
    pt = pl.read_csv(HOSP / "patients.csv.gz", infer_schema_length=0, columns=["subject_id", "anchor_age", "anchor_year"]).filter(pl.col("subject_id").is_in(subj))
    age = {r["subject_id"]: (int(r["anchor_age"]), int(r["anchor_year"])) for r in pt.iter_rows(named=True)}
    adm = pl.read_csv(HOSP / "admissions.csv.gz", infer_schema_length=0, columns=["subject_id", "admittime"]).filter(pl.col("subject_id").is_in(subj))
    adm = adm.with_columns(pl.col("admittime").str.to_datetime(strict=False))
    by = defaultdict(list)
    for r in adm.iter_rows(named=True):
        if r["admittime"] is not None:
            by[r["subject_id"]].append(r["admittime"])
    for r in co.iter_rows(named=True):
        d = f[r["stay_id"]]
        a = age.get(r["subject_id"])
        if a and r["intime"] is not None:
            d["age"] = float(a[0] + r["intime"].year - a[1])
        prev = [t for t in by.get(r["subject_id"], []) if r["intime"] is not None and t < r["intime"]]
        d["prev_adm|all"] = float(len(prev))
        d["prev_adm|1y"] = float(sum(1 for t in prev if (r["intime"] - t).days <= 365))
    with OUT.open("w") as fo:
        for sid in co["stay_id"].to_list():
            fo.write(json.dumps({"stay_id": sid, "x": f.get(sid, {})}) + "\n")
    n = [len(f.get(s, {})) for s in co["stay_id"].to_list()]
    print(f"EXTRA_DONE stays {len(n)} mean_features {sum(n)/len(n):.1f}")


if __name__ == "__main__":
    main()

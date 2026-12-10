"""BASE-12C 입력 보조: 현재 입원 시작 전(이전 입원)의 진단 코드로 만든 기존 상태 표지(입력 — 정답 아님).
ESRD_DIALYSIS = 이전 입원 진단에 말기 신부전·투석 의존 코드(아래 정규식) — M12 적용 제외 조건(운영 정의)."""
from __future__ import annotations
import re, sys
from collections import defaultdict
from pathlib import Path
import polars as pl
HERE = Path(__file__).resolve().parents[1]
H = Path("<WINDOWS_HOME>/Downloads/mimic_raw/mimiciv_3.1/hosp")
ESRD = r"^(N186|Z992|Z49|5856|V4511|V560|V561|V562|V568)"


def main(split):
    req = HERE / f"local_protected/t24_{split}_req.jsonl"
    import json
    want = {json.loads(l)["hadm_id"]: json.loads(l)["subject_id"] for l in req.read_text(encoding="utf-8").splitlines()}
    subs = set(want.values())
    ad = pl.read_csv(H / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime"], schema_overrides={"subject_id": pl.Utf8, "hadm_id": pl.Utf8}).filter(pl.col("subject_id").is_in(list(subs))).sort(["subject_id", "admittime"])
    dx = pl.read_csv(H / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code"], schema_overrides={"hadm_id": pl.Utf8, "icd_code": pl.Utf8}).filter(pl.col("hadm_id").is_in(ad["hadm_id"].to_list()))
    es = set(dx.filter(pl.col("icd_code").str.contains(ESRD))["hadm_id"])
    seen = defaultdict(bool)
    out = []
    for s, h, at, dt in ad.iter_rows():
        if h in want:
            out.append((h, seen[s]))
        if h in es:
            seen[s] = True                     # 이전 입원 퇴원 이후에만 가용 — 다음 입원부터 반영
    p = HERE / f"local_protected/t24_{split}_prior.parquet"
    if p.exists():
        raise SystemExit("이미 있음")
    pl.DataFrame(out, schema=["hadm_id", "prior_esrd_dialysis"], orient="row").write_parquet(p)
    print(split, len(out), sum(x[1] for x in out))


if __name__ == "__main__":
    main(sys.argv[1])

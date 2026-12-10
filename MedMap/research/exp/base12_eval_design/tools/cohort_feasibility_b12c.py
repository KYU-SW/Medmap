"""BASE-12C 코호트 적합성 집계(읽기 전용 원자료 → 집계 JSON + 로컬 보호 분할표).

분할(환자 단위, 사전 규칙 — 결과 보기 전 고정):
  TEST 후보 = RENAL07 보류 해시(sha256("RENAL07|"+subject_id)[0] ∈ c–f, BASE-07A 에서 정의·이후 미사용)
  제외(개발 노출, 환자 단위 사용 이력): ① MIMIC Demo 100명 ② MIMIC-IV-Ext-PE 전체(DEV 사례 개발·TEST 1회 평가 소모)
                                     ③ NBI B0~B1S 코호트 기준(ED 진단 ACS·PE·PERI 코드, NBI b0a_availability.CODES 그대로) — B1/B1S 학습 포함
  DEV = 나머지(제외 아님 · 보류 아님)
정답(참조) = 입원 단위 퇴원 진단 ICD(행정 기록 — 시점 없음). 기존 질환 = 현재 입원 시작 전 이전 입원의 진단 기록.
출력: outputs/cohort_counts_b12c.json(집계, 10 미만 칸은 '<10') · local_protected/split_b12c.parquet(subject_id·분할·제외 사유, 외부 반출 금지)
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl

R = Path("<WINDOWS_HOME>/Downloads")
HOSP = R / "mimic_raw/mimiciv_3.1/hosp"
ED_ZIP = R / "mimic-iv-ed-2.2.zip"
EXTPE = R / "MIMIC-IV-Ext-PE.csv"
DEMO = Path.home() / "medmap_b10a_data/mimic_demo_hosp/patients.csv.gz"
OUT = Path(__file__).resolve().parents[1]

ICD = {  # BASE-10A/10B 사전 고정 표 그대로
    "AKI": ["N17", "584"], "CKD": ["N18", "585"], "T2D": ["E11", "T2D9"], "HF": ["I50", "428"],
    "PNEUMONIA": ["J12", "J13", "J14", "J15", "J16", "J18", "480", "481", "482", "483", "485", "486"], "PE": ["I26", "4151"],
    "MI": ["I21", "I22", "410"], "COPD": ["J44", "4912", "492", "496"], "COPD_EXAC": ["J440", "J441", "49121", "49122"],
    "IRON_DEF": ["D50", "E611", "280"], "IDA": ["D50", "280"], "LUNG_CANCER": ["C34", "1622", "1623", "1624", "1625", "1628", "1629"]}
CHRONIC = ("COPD", "CKD", "T2D", "HF")
NEW = ("PE", "PNEUMONIA", "MI", "AKI", "HF", "COPD_EXAC", "LUNG_CANCER", "IDA")
NBI = {"ACS": {"10": [r"^I21[0-2]", r"^I213$", r"^I214$", r"^I219$", r"^I22", r"^I200$", r"^I25110$", r"^I25700$", r"^I25710$", r"^I25720$",
                      r"^I25730$", r"^I25750$", r"^I25760$", r"^I25790$"], "9": [r"^410\d[01]$", r"^4111$"]},
       "PE": {"10": [r"^I26"], "9": [r"^4151"]},
       "PERI": {"10": [r"^I30", r"^I32$", r"^B3323$", r"^M3212$"], "9": [r"^420", r"^07421$"]}}


def hold(s: str) -> bool:
    return hashlib.sha256(("RENAL07|" + s).encode()).hexdigest()[0] in "cdef"


def mask(n: int):
    return n if n >= 10 else "<10"


def codes_of(c: str, v: str) -> set:
    out = {c}
    if v == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
        out.add("T2D9")
    return out


def dz_of(codes: set) -> set:
    return {d for d, ps in ICD.items() if any(x.startswith(p) for x in codes for p in ps)}


def main():
    demo = set(pl.read_csv(DEMO, columns=["subject_id"])["subject_id"].cast(pl.Utf8))
    ext = set(pl.read_csv(EXTPE, columns=["subject_id"])["subject_id"].cast(pl.Utf8))
    nbi = set()
    with zipfile.ZipFile(ED_ZIP) as z:
        with z.open("mimic-iv-ed-2.2/ed/diagnosis.csv.gz") as fh:
            dg = pl.read_csv(io.BytesIO(gzip.decompress(fh.read())), columns=["subject_id", "icd_code", "icd_version"], schema_overrides={"icd_code": pl.Utf8, "icd_version": pl.Utf8, "subject_id": pl.Utf8})
        for s, c, v in dg.iter_rows():
            c = (c or "").replace(".", "").strip()
            if any(re.match(p, c) for cl in NBI.values() for p in cl.get(str(v), [])):
                nbi.add(s)
        with z.open("mimic-iv-ed-2.2/ed/edstays.csv.gz") as fh:
            ed = pl.read_csv(io.BytesIO(gzip.decompress(fh.read())), columns=["subject_id", "hadm_id"], schema_overrides={"subject_id": pl.Utf8, "hadm_id": pl.Utf8})
    ed_hadm = set(x for x in ed["hadm_id"].drop_nulls())
    pt = pl.read_csv(HOSP / "patients.csv.gz", columns=["subject_id", "anchor_age"], schema_overrides={"subject_id": pl.Utf8})
    ad = pl.read_csv(HOSP / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime", "edregtime"],
                     schema_overrides={"subject_id": pl.Utf8, "hadm_id": pl.Utf8}).sort(["subject_id", "admittime"])
    dx = pl.read_csv(HOSP / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code", "icd_version"], schema_overrides={"hadm_id": pl.Utf8, "icd_code": pl.Utf8, "icd_version": pl.Utf8})
    hcodes = defaultdict(set)
    for h, c, v in dx.iter_rows():
        hcodes[h] |= codes_of(c, v)
    split = {}
    for s in pt["subject_id"]:
        if s in demo:
            split[s] = ("EXCLUDED", "DEMO")
        elif s in ext:
            split[s] = ("EXCLUDED", "EXTPE")
        elif s in nbi:
            split[s] = ("EXCLUDED", "NBI_COHORT")
        elif hold(s):
            split[s] = ("TEST", "")
        else:
            split[s] = ("DEV", "")
    # 겹침(같은 환자가 여러 제외 사유) 집계
    excl_overlap = Counter()
    for s in pt["subject_id"]:
        excl_overlap[(s in demo, s in ext, s in nbi, hold(s))] += 1
    res = {"n_subjects_total": pt.height, "n_admissions_total": ad.height,
           "split_subjects": dict(Counter(v[0] for v in split.values())), "excluded_by_reason": dict(Counter(v[1] for v in split.values() if v[0] == "EXCLUDED")),
           "excluded_inside_renal07_holdout": {k: sum(1 for s, v in split.items() if v[1] == k and hold(s)) for k in ("DEMO", "EXTPE", "NBI_COHORT")},
           "demo_in_mimic31": len(demo & set(pt["subject_id"])), "extpe_subjects": len(ext), "nbi_subjects": len(nbi)}
    age = dict(zip(pt["subject_id"], pt["anchor_age"]))
    # 입원 단위: 기존 질환(이전 입원 진단) × 이번 입원 진단
    prev = defaultdict(set)
    per = defaultdict(lambda: Counter())
    combo = defaultdict(lambda: Counter())
    combo_subj = defaultdict(lambda: defaultdict(set))
    adm_rows = []
    for s, h, at, dt, er in ad.iter_rows():
        grp = split.get(s, ("EXCLUDED", "NO_PATIENT"))[0]
        cur = dz_of(hcodes.get(h, set()))
        prior = {d for d in prev[s] if d in CHRONIC}
        adult = (age.get(s) or 0) >= 18
        if adult:
            per[grp]["admissions"] += 1
            per[grp]["admissions_via_ed"] += (h in ed_hadm) or (er is not None)
            per[grp]["admissions_with_prior_admission"] += "_seen" in prev[s]
            for d in cur:
                per[grp][f"dx:{d}"] += 1
            for c in prior:
                per[grp][f"prior:{c}"] += 1
                for n in NEW:
                    if n in cur and n not in prev[s] and n != c:
                        combo[grp][f"{c}->{n}"] += 1
                        combo_subj[grp][f"{c}->{n}"].add(s)
        adm_rows.append((s, h, grp, ",".join(sorted(prior)), ",".join(sorted(cur))))
        prev[s] |= cur
        prev[s].add("_seen")
    res["adult_admissions_by_split"] = {g: {k: mask(v) for k, v in sorted(c.items())} for g, c in per.items()}
    res["chronic_to_new_admissions"] = {g: {k: {"admissions": mask(v), "subjects": mask(len(combo_subj[g][k]))} for k, v in sorted(c.items(), key=lambda x: -x[1])}
                                        for g, c in combo.items()}
    res["definitions"] = {"prior": "현재 입원 이전 입원의 퇴원 진단 ICD(시점 = 이전 입원 퇴원)", "new": "현재 입원 ICD 에 있고 이전 입원 ICD 에 없던 질환",
                          "reference": "퇴원 진단 ICD — 행정 기록, 발생 시점 없음", "adult": "anchor_age ≥ 18"}
    (OUT / "outputs" / "cohort_counts_b12c.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    lp = OUT / "local_protected"
    pl.DataFrame({"subject_id": list(split), "split": [v[0] for v in split.values()], "reason": [v[1] for v in split.values()]}).write_parquet(lp / "split_b12c.parquet")
    pl.DataFrame(adm_rows, schema=["subject_id", "hadm_id", "split", "prior_chronic", "current_dx"], orient="row").write_parquet(lp / "admissions_b12c.parquet")
    print(json.dumps({k: res[k] for k in ("split_subjects", "excluded_by_reason", "excluded_inside_renal07_holdout")}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())

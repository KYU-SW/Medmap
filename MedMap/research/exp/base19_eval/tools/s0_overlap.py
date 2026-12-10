"""BASE-19 S0-b — MIMIC-IV 계열 자료 간 환자 중복·봉인 환자 포함 비율 (로컬 집계만, 원문 미열람, 2026-12-04).

subject_id 열만 스트리밍으로 읽는다. 출력은 자료별 환자 수·BASE-12C 분할 라벨별 환자 수·자료 쌍 교집합 크기뿐.
MC-MED 는 TRAIN/VAL 행 수만. MIMIC-III ↔ MIMIC-IV 는 공식 연결 키가 없어 계산하지 않는다(독립 환자군 주장 금지).
출력: outputs/s0/overlap.json
"""
from __future__ import annotations

import gzip
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import b19_guard as G  # noqa: E402

D = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror"))
M4 = D / "mimic_raw" / "mimiciv_3.1"
NOTE = D / "mimic_raw" / "mimic-iv-note_2.2" / "note"


def sids_csv(fobj, col="subject_id", chunksize=500_000):
    out = set()
    for ch in pd.read_csv(fobj, usecols=[col], chunksize=chunksize):
        out.update(int(x) for x in ch[col].dropna().unique())
    return out


def from_zip(zp, member, col="subject_id"):
    with zipfile.ZipFile(zp) as z:
        with z.open(member) as f:
            if member.endswith(".gz"):
                return sids_csv(gzip.GzipFile(fileobj=io.BufferedReader(f)), col)
            return sids_csv(f, col)


def main():
    out_dir = HERE / "outputs" / "s0"
    out_dir.mkdir(parents=True, exist_ok=True)
    S = {}
    S["mimic4_hosp_admissions"] = sids_csv(M4 / "hosp" / "admissions.csv.gz")
    S["mimic4_icu_icustays"] = sids_csv(M4 / "icu" / "icustays.csv.gz")
    S["mimic4_note_discharge"] = sids_csv(NOTE / "discharge.csv.gz")
    S["mimic4_note_radiology"] = sids_csv(NOTE / "radiology.csv.gz")
    S["mimic4_ed_edstays"] = from_zip(D / "mimic-iv-ed-2.2.zip", "mimic-iv-ed-2.2/ed/edstays.csv.gz")
    S["mimic4_ext_pe"] = sids_csv(D / "MIMIC-IV-Ext-PE.csv")
    S["mimic4_ext_cardiac"] = from_zip(D / "mimic-iv-ext-cardiac-disease-1.0.0.zip", "mimic-iv-ext-cardiac-disease-1.0.0/heart_diagnoses.csv")
    S["mimic4_ecg_icd_labels"] = from_zip(D / "mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip",
                                          "mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1/records_w_diag_icd10.csv")
    res = {"doc": __doc__.split("출력:")[0].strip(), "sources": {}, "pairwise_overlap_subjects": {}}
    for k, s in S.items():
        lab = Counter(G.mimic4_label(x) for x in s)
        res["sources"][k] = {"n_subjects": len(s), "by_b12c_split": dict(lab),
                             "frac_sealed(TEST+TEST2)": round((lab["TEST"] + lab["TEST2"]) / max(len(s), 1), 4),
                             "subset_of_hosp": len(s - S["mimic4_hosp_admissions"]) == 0,
                             "not_in_hosp": len(s - S["mimic4_hosp_admissions"])}
        print(k, res["sources"][k], flush=True)
    ks = list(S)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            res["pairwise_overlap_subjects"][f"{a}&{b}"] = len(S[a] & S[b])
    ms = G.mcmed_split()
    res["mcmed_split_rows"] = dict(Counter(ms.values()))
    res["mimic3_vs_mimic4"] = "공식 연결 키 없음 — 중복 확인 불가, 독립 환자군 주장 금지"
    (out_dir / "overlap.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

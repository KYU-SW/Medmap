"""EXP-02 단계 2: 4질환 ED 코호트의 원자료 추출(환자 단위 → SEALED 전용).

세션 공개 출력은 extract_public.json(건수만, '<10' 가림). 환자 행·ID·시각·문서 원문은 SEALED 에만 쓴다.

추출 대상(새 다운로드 없음, 보유 파일만)
  ED      : edstays(체류·시각) · triage(초기 주증상·활력징후, 시각 열 없음) · diagnosis(사후 코호트 선택용)
  hosp    : labevents — 대상 itemid(LAB_ITEMS)·코호트 subject 만(charttime=채취, storetime=결과 확인)
  ECG     : ECG-Ext-ICD 의 ed_stay_id 로 연결된 기록 → machine_measurements 기계 판독 문구(ecg_time)
  Note    : radiology — 코호트 subject 의 판독문(charttime=검사, storetime=판독) + radiology_detail exam_name
연결 규칙: 같은 MIMIC subject_id(공식 식별자)만. 다른 데이터셋과 환자 단위 연결 없음.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from cohort import DISEASE_ICD, match_disease
from mimic_paths import ECG, ECG_EXT_ZIP, ED_ZIP, HOSP, NOTE, SEALED, cell, open_zip_csv

LAB_ITEMS = {51002: "Troponin I", 52642: "Troponin I", 51003: "Troponin T", 50889: "C-Reactive Protein",
             50915: "D-Dimer", 51196: "D-Dimer", 52551: "D-Dimer", 52073: "Absolute Eosinophil Count",
             51199: "Eosinophil Count", 51288: "Sedimentation Rate", 50963: "NTproBNP",
             51653: "HIV 1 Ab Confirmation", 51655: "HIV 2 Ab Confirmation", 51714: "Reflex HIV Confirmation",
             53152: "HIV FINAL", 53153: "HIV Screen"}


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def build_cohort() -> pd.DataFrame:
    dx = pd.read_csv(open_zip_csv(ED_ZIP, "ed/diagnosis.csv.gz"), compression="gzip", dtype={"icd_code": str})
    dx["disease"] = [match_disease(c, v) for c, v in zip(dx["icd_code"], dx["icd_version"])]
    hit = dx[dx["disease"].notna()]
    lab = hit.groupby("stay_id")["disease"].agg(lambda s: "|".join(sorted(set(s)))).rename("cohort_diseases")
    st = pd.read_csv(open_zip_csv(ED_ZIP, "ed/edstays.csv.gz"), compression="gzip",
                     usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime", "gender"])
    co = st.merge(lab, left_on="stay_id", right_index=True, how="inner")
    co["intime"] = pd.to_datetime(co["intime"])
    co["outtime"] = pd.to_datetime(co["outtime"])
    tr = pd.read_csv(open_zip_csv(ED_ZIP, "ed/triage.csv.gz"), compression="gzip")
    co = co.merge(tr.drop(columns=["subject_id"]), on="stay_id", how="left", validate="one_to_one")
    return co


def extract_labs(subjects: set, comments: bool = False) -> pd.DataFrame:
    cols = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "value",
            "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "flag", "priority"] + (["comments"] if comments else [])
    keep, n = [], 0
    for ch in pd.read_csv(HOSP / "labevents.csv.gz", usecols=cols, chunksize=2_000_000,
                          dtype={"value": str, "valueuom": str, "flag": str, "priority": str, "comments": str}):
        n += len(ch)
        ch = ch[ch["itemid"].isin(LAB_ITEMS) & ch["subject_id"].isin(subjects)]
        if len(ch):
            keep.append(ch)
        if n % 20_000_000 < 2_000_000:
            log(f"labevents rows scanned {n:,}")
    out = pd.concat(keep, ignore_index=True) if keep else pd.DataFrame(columns=cols)
    log(f"labevents done rows={n:,}")
    return out, n


def extract_ecg(stays: set) -> pd.DataFrame:
    ext = pd.read_csv(open_zip_csv(ECG_EXT_ZIP, "records_w_diag_icd10.csv"),
                      usecols=["study_id", "subject_id", "ecg_time", "ed_stay_id"])
    ext = ext[ext["ed_stay_id"].isin(stays)]
    rep = [f"report_{i}" for i in range(18)]
    mm = []
    for ch in pd.read_csv(ECG / "machine_measurements.csv", usecols=["subject_id", "study_id", "ecg_time"] + rep,
                          chunksize=200_000, dtype={c: str for c in rep}):
        mm.append(ch[ch["study_id"].isin(ext["study_id"])])
    mm = pd.concat(mm, ignore_index=True)
    out = ext.merge(mm, on="study_id", how="left", suffixes=("_ext", "_mm"), validate="one_to_one")
    return out


def extract_radiology(subjects: set) -> pd.DataFrame:
    keep = []
    for ch in pd.read_csv(NOTE / "radiology.csv.gz", chunksize=200_000, dtype={"text": str}):
        keep.append(ch[ch["subject_id"].isin(subjects)])
    rad = pd.concat(keep, ignore_index=True)
    det = pd.read_csv(NOTE / "radiology_detail.csv.gz", dtype=str)
    ex = det[det["field_name"] == "exam_name"].groupby("note_id")["field_value"].agg(" || ".join).rename("exam_name")
    rad = rad.merge(ex, left_on="note_id", right_index=True, how="left")
    return rad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args()
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    sdir = SEALED / f"extract_{ts}"
    sdir.mkdir(parents=True, exist_ok=False)
    pub = Path(a.public_out)
    pub.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    co = build_cohort()
    co.to_parquet(sdir / "cohort.parquet")
    log(f"cohort stays={len(co)}")
    subjects, stays = set(co["subject_id"]), set(co["stay_id"])
    ecg = extract_ecg(stays)
    ecg.to_parquet(sdir / "ecg.parquet")
    log(f"ecg rows={len(ecg)}")
    rad = extract_radiology(subjects)
    rad.to_parquet(sdir / "radiology.parquet")
    log(f"radiology rows={len(rad)}")
    labs, n_lab = extract_labs(subjects)
    labs.to_parquet(sdir / "labs.parquet")
    res = {"created": datetime.now().isoformat(timespec="seconds"), "sealed_dir_name": sdir.name,
           "seconds": round(time.time() - t0, 1), "disease_icd_definition": DISEASE_ICD,
           "cohort_stays": cell(len(co)), "cohort_subjects": cell(len(subjects)),
           "cohort_stays_by_disease": {d: cell(co["cohort_diseases"].str.contains(d, regex=False).sum()) for d in DISEASE_ICD},
           "multi_disease_stays": cell((co["cohort_diseases"].str.count(r"\|") > 0).sum()),
           "ecg_rows_linked_by_ed_stay_id": cell(len(ecg)),
           "ecg_rows_missing_machine_report": cell(ecg["report_0"].isna().sum()),
           "ecg_subject_id_mismatch_ext_vs_mm": int((ecg["subject_id_ext"] != ecg["subject_id_mm"]).sum()),
           "radiology_rows_cohort_subjects": cell(len(rad)),
           "radiology_missing_exam_name": cell(rad["exam_name"].isna().sum()),
           "labevents_rows_scanned": n_lab, "lab_rows_cohort_subjects_target_items": cell(len(labs)),
           "lab_items": {str(k): v for k, v in LAB_ITEMS.items()}}
    (pub / "extract_public.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (sdir / "SEALED_README.txt").write_text("MIMIC credentialed 환자 단위 자료. Claude 세션·외부 서비스·공개 저장소 금지. "
                                            "로컬 사용자만 연다.\n", encoding="utf-8")
    log(f"DONE sealed={sdir.name} public={pub}")


if __name__ == "__main__":
    main()

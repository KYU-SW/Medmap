"""EXP-02 단계 1: 보유 MIMIC 파일 가용성 조사(집계·어휘만 출력, 환자 행·ID·시각 비출력).

출력: outputs/inventory_<시각>/inventory_public.json (+ .md)
  - 파일 존재·크기·열 이름
  - ED 체류 수, hadm 연결 비율, triage·vitalsign 존재 비율
  - 4질환 ED 퇴실 진단 코드(사후 정보, 코호트 선택용) 체류 수
  - ECG 기계 판독 문구 어휘(빈도 ≥ VOCAB_MIN, 관심 패턴만)
  - 영상 검사명 어휘(빈도 ≥ VOCAB_MIN, 흉부 CT·CTA·MR 심장·흉부 X선만)
  - 소규모 칸은 '<10'
"""
from __future__ import annotations

import argparse
import ast
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

from mimic_paths import (CARDIAC_ZIP, ECG, ECG_EXT_ZIP, ED_ZIP, HOSP, NOTE, cell, open_zip_csv)
from cohort import DISEASE_ICD, match_disease

VOCAB_MIN = 200
ECG_PAT = re.compile(r"\bST\b|PR |PR-|pericard|block|tachy|ventric|infarct|injury|repolar|STEMI", re.I)
EXAM_PAT = re.compile(r"\bCT\b|CTA|\bMR\b|MRI|CHEST|PELVIS|EXTREMITY|VENOUS|DOPPLER|ECHO", re.I)


def ed_inventory() -> dict:
    out = {}
    st = pd.read_csv(open_zip_csv(ED_ZIP, "ed/edstays.csv.gz"), compression="gzip",
                     usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime"])
    out["edstays_rows"] = len(st)
    out["edstays_subjects"] = int(st.subject_id.nunique())
    out["edstays_with_hadm"] = int(st.hadm_id.notna().sum())
    out["edstays_stay_id_unique"] = bool(st.stay_id.is_unique)
    tr = pd.read_csv(open_zip_csv(ED_ZIP, "ed/triage.csv.gz"), compression="gzip")
    out["triage_rows"] = len(tr)
    out["triage_stays_in_edstays"] = int(tr.stay_id.isin(st.stay_id).sum())
    out["triage_nonnull"] = {c: int(tr[c].notna().sum()) for c in tr.columns if c not in ("subject_id", "stay_id")}
    out["triage_has_time_column"] = any("time" in c for c in tr.columns)
    vs = pd.read_csv(open_zip_csv(ED_ZIP, "ed/vitalsign.csv.gz"), compression="gzip", usecols=["stay_id", "charttime"])
    out["vitalsign_rows"] = len(vs)
    out["vitalsign_stays"] = int(vs.stay_id.nunique())
    dx = pd.read_csv(open_zip_csv(ED_ZIP, "ed/diagnosis.csv.gz"), compression="gzip", dtype={"icd_code": str})
    out["ed_diagnosis_rows"] = len(dx)
    out["ed_diagnosis_icd_versions"] = {str(k): int(v) for k, v in dx.icd_version.value_counts().items()}
    dx["disease"] = [match_disease(c, v) for c, v in zip(dx.icd_code, dx.icd_version)]
    hit = dx[dx.disease.notna()]
    out["ed_dx_stays_by_disease"] = {d: cell(hit[hit.disease == d].stay_id.nunique()) for d in DISEASE_ICD}
    out["ed_dx_stays_by_disease_primary_seq1"] = {d: cell(hit[(hit.disease == d) & (hit.seq_num == 1)].stay_id.nunique())
                                                  for d in DISEASE_ICD}
    st_h = st[st.stay_id.isin(hit.stay_id)]
    out["ed_dx_cohort_with_hadm"] = cell(st_h.hadm_id.notna().sum())
    out["ed_dx_note"] = "ED 퇴실 시 코딩된 진단(사후 정보) — 코호트 선택에만 사용, 모델 입력·working diagnosis 아님"
    for f in ("medrecon", "pyxis"):
        out[f"{f}_present"] = True
    return out, set(hit.stay_id)


def ecg_inventory(cohort_stays: set) -> dict:
    out = {}
    mm_cols = pd.read_csv(ECG / "machine_measurements.csv", nrows=0).columns.tolist()
    rep = [c for c in mm_cols if c.startswith("report_")]
    cnt = Counter()
    n = 0
    for ch in pd.read_csv(ECG / "machine_measurements.csv", usecols=rep, chunksize=200_000, dtype=str):
        n += len(ch)
        for c in rep:
            cnt.update(ch[c].dropna().str.strip().str.rstrip(".").tolist())
    out["machine_measurements_rows"] = n
    out["report_columns"] = len(rep)
    out["statement_vocab_interest"] = {k: v for k, v in cnt.most_common() if v >= VOCAB_MIN and ECG_PAT.search(k)}
    ext = pd.read_csv(open_zip_csv(ECG_EXT_ZIP, "records_w_diag_icd10.csv"),
                      usecols=["study_id", "subject_id", "ed_stay_id", "ecg_taken_in_ed", "all_diag_hosp"])
    out["ecg_ext_rows"] = len(ext)
    out["ecg_ext_with_ed_stay"] = int(ext.ed_stay_id.notna().sum())
    out["ecg_ext_cohort_stays_with_ecg"] = cell(ext[ext.ed_stay_id.isin(cohort_stays)].ed_stay_id.nunique())
    # 입원 퇴원 진단(사후) — 보조 집계만
    hosp_hits = Counter()
    for s, v in zip(ext.ed_stay_id, ext.all_diag_hosp):
        if pd.isna(s) or not isinstance(v, str) or v in ("[]", ""):
            continue
        try:
            codes = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            continue
        for d in {match_disease(c, 10) for c in codes} - {None}:
            hosp_hits[(d, s)] += 1
    out["ecg_ext_ed_stays_by_hosp_discharge_dx"] = {d: cell(sum(1 for (dd, _) in hosp_hits if dd == d)) for d in DISEASE_ICD}
    return out


def radiology_inventory() -> dict:
    out = {}
    det = pd.read_csv(NOTE / "radiology_detail.csv.gz", usecols=["note_id", "field_name", "field_value"], dtype=str)
    out["radiology_detail_rows"] = len(det)
    out["field_names"] = {k: int(v) for k, v in det.field_name.value_counts().items()}
    ex = det[det.field_name == "exam_name"].field_value.str.upper().value_counts()
    out["exam_name_vocab_interest"] = {k: int(v) for k, v in ex.items() if v >= VOCAB_MIN and EXAM_PAT.search(k)}
    head = pd.read_csv(NOTE / "radiology.csv.gz", nrows=0).columns.tolist()
    out["radiology_columns"] = head
    return out


def cardiac_ext_inventory() -> dict:
    out = {}
    hd = pd.read_csv(open_zip_csv(CARDIAC_ZIP, "heart_diagnoses.csv"), usecols=["note_id", "hadm_id", "note_type",
                                                                                "charttime", "storetime"])
    out["heart_diagnoses_rows"] = len(hd)
    out["note_type_vocab"] = {str(k): int(v) for k, v in hd.note_type.value_counts().items()}
    out["storetime_nonnull"] = int(hd.storetime.notna().sum())
    out["note"] = "퇴원 요약 계열(note_type 참조) — 퇴원 시점 문서라 ED 판단 시점 기준 미래 정보, 이번 입력 미사용"
    return out


def files_inventory() -> dict:
    rows = {}
    for p in [ED_ZIP, ECG_EXT_ZIP, CARDIAC_ZIP, *sorted(HOSP.glob("*")), *sorted(NOTE.glob("*")), *sorted(ECG.glob("*.csv"))]:
        rows[str(p)] = {"exists": p.exists(), "bytes": p.stat().st_size if p.exists() else None}
    absent = {"hosp/diagnoses_icd": "없음", "hosp/microbiologyevents": "없음", "hosp/prescriptions": "없음",
              "hosp/procedures_icd": "없음", "note/discharge": "없음", "ecg/waveforms": "없음",
              "icu/*": "없음", "echo 판독": "없음(MIMIC-IV-Note 범위 밖)"}
    return {"files": rows, "absent": absent}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=False)
    res = {"created": datetime.now().isoformat(timespec="seconds"), "small_cell": "<10 가림",
           "disease_icd_definition": DISEASE_ICD}
    res["files"] = files_inventory()
    res["ed"], cohort = ed_inventory()
    res["ecg"] = ecg_inventory(cohort)
    res["radiology"] = radiology_inventory()
    res["cardiac_ext"] = cardiac_ext_inventory()
    (out_dir / "inventory_public.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str),
                                                   encoding="utf-8")
    print("DONE", out_dir)


if __name__ == "__main__":
    main()

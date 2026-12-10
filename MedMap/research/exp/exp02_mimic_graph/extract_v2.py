"""EXP-02 v2 추출: 4질환 코호트 + 폐색전증 연구 비교군 후보(환자 단위 → SEALED 전용, 공개 = 건수만).

비교군 표시(중첩 가능, 사전 고정 2026-10-30)
  A  ED_DX_PE      : ED 퇴실 진단에 PE(cohort.DISEASE_ICD) — 사후 정보
  B  CTA_IN_ED     : ED 체류 중(intime ≤ charttime ≤ outtime) 흉부 CTA 시행(exam_name 'CTA CHEST' 시작)
  C  INDICATION_PE : ED 체류 중 시행된 영상의 의뢰 사유(INDICATION 절)에 PE 표현
추가: labevents comments 열(트로포닌 T 등 value 가 빈 행의 결과 문구 확인용).
연결은 같은 subject_id + ED 체류 시간창만. 다른 데이터셋 연결 없음.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

import mimic_adapter as A
from cohort import match_disease
from extract_cohort import extract_ecg, extract_labs, log
from mimic_paths import ED_ZIP, NOTE, SEALED, cell, open_zip_csv

PE_INDICATION = re.compile(r"pulmonary embol|\bPE\b|\bP\.E\.|\bPTE\b", re.I)
GROUP_TAGS = {"A": "GROUP:A_ED_DX_PE", "B": "GROUP:B_CTA_IN_ED", "C": "GROUP:C_INDICATION_PE"}


def ed_tables():
    st = pd.read_csv(open_zip_csv(ED_ZIP, "ed/edstays.csv.gz"), compression="gzip",
                     usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime", "gender"])
    st["intime"] = pd.to_datetime(st["intime"])
    st["outtime"] = pd.to_datetime(st["outtime"])
    dx = pd.read_csv(open_zip_csv(ED_ZIP, "ed/diagnosis.csv.gz"), compression="gzip", dtype={"icd_code": str})
    dx["disease"] = [match_disease(c, v) for c, v in zip(dx["icd_code"], dx["icd_version"])]
    lab = dx[dx["disease"].notna()].groupby("stay_id")["disease"].agg(lambda s: "|".join(sorted(set(s))))
    st["cohort_diseases"] = st["stay_id"].map(lab).fillna("")
    return st


def exam_names() -> pd.Series:
    det = pd.read_csv(NOTE / "radiology_detail.csv.gz", dtype=str)
    return det[det["field_name"] == "exam_name"].groupby("note_id")["field_value"].agg(" || ".join)


def scan_radiology_flags(st: pd.DataFrame, ex: pd.Series) -> pd.DataFrame:
    """1차: 전체 판독문에서 흉부 CTA·PE 의뢰 사유 문서만 → ED 체류 시간창에 붙인다(체류별 표시)."""
    hits = []
    stays = st[["subject_id", "stay_id", "intime", "outtime"]]
    for ch in pd.read_csv(NOTE / "radiology.csv.gz", chunksize=200_000, dtype={"text": str},
                          usecols=["note_id", "subject_id", "charttime", "storetime", "text"]):
        ch = ch.assign(exam_name=ch["note_id"].map(ex))
        cta = ch["exam_name"].fillna("").str.upper().str.startswith("CTA CHEST")
        ind = ch["text"].map(lambda t: bool(PE_INDICATION.search(A.indication_section(t))))
        sel = ch[cta | ind].assign(is_cta=cta[cta | ind], ind_pe=ind[cta | ind]).drop(columns=["text"])
        if len(sel):
            hits.append(sel)
    h = pd.concat(hits, ignore_index=True)
    h["charttime"] = pd.to_datetime(h["charttime"])
    h["storetime"] = pd.to_datetime(h["storetime"])
    m = h.merge(stays, on="subject_id", how="inner")
    m = m[(m["charttime"] >= m["intime"]) & (m["charttime"] <= m["outtime"])]
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args()
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    sdir = SEALED / f"extract_v2_{ts}"
    sdir.mkdir(parents=True, exist_ok=False)
    pub = Path(a.public_out)
    pub.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    st = ed_tables()
    ex = exam_names()
    m = scan_radiology_flags(st, ex)
    log(f"radiology flag scan rows in ED window={len(m)}")
    flag_b = set(m.loc[m["is_cta"], "stay_id"])
    flag_c = set(m.loc[m["ind_pe"], "stay_id"])
    flag_a = set(st.loc[st["cohort_diseases"].str.contains("DX:Pulmonary embolism", regex=False), "stay_id"])
    cta_after_out = set(m.loc[m["is_cta"] & (m["storetime"] > m["outtime"]), "stay_id"])
    four = set(st.loc[st["cohort_diseases"] != "", "stay_id"])
    union = four | flag_b | flag_c
    co = st[st["stay_id"].isin(union)].copy()

    def tags(s):
        t = [x for x in s["cohort_diseases"].split("|") if x]
        for k, fs in (("A", flag_a), ("B", flag_b), ("C", flag_c)):
            if s["stay_id"] in fs:
                t.append(GROUP_TAGS[k])
        return "|".join(t)
    co["cohort_diseases"] = co.apply(tags, axis=1)
    tr = pd.read_csv(open_zip_csv(ED_ZIP, "ed/triage.csv.gz"), compression="gzip")
    co = co.merge(tr.drop(columns=["subject_id"]), on="stay_id", how="left", validate="one_to_one")
    co.to_parquet(sdir / "cohort.parquet")
    subjects = set(co["subject_id"])
    log(f"union stays={len(co)} subjects={len(subjects)}")
    ecg = extract_ecg(set(co["stay_id"]))
    ecg.to_parquet(sdir / "ecg.parquet")
    keep = []
    for ch in pd.read_csv(NOTE / "radiology.csv.gz", chunksize=200_000, dtype={"text": str}):
        keep.append(ch[ch["subject_id"].isin(subjects)])
    rad = pd.concat(keep, ignore_index=True)
    rad = rad.assign(exam_name=rad["note_id"].map(ex))
    rad.to_parquet(sdir / "radiology.parquet")
    log(f"radiology rows={len(rad)}")
    labs, n_lab = extract_labs(subjects, comments=True)
    labs.to_parquet(sdir / "labs.parquet")
    ov = {"A": flag_a, "B": flag_b, "C": flag_c}
    res = {"created": datetime.now().isoformat(timespec="seconds"), "sealed_dir_name": sdir.name,
           "seconds": round(time.time() - t0, 1),
           "group_definition": {"A": "ED 퇴실 진단 PE(사후)", "B": "ED 체류 중 흉부 CTA 시행",
                                "C": "ED 체류 중 영상 의뢰 사유에 PE 표현(정규식 " + PE_INDICATION.pattern + ")"},
           "stays": {k: cell(len(v)) for k, v in ov.items()},
           "overlap": {"A&B": cell(len(flag_a & flag_b)), "A&C": cell(len(flag_a & flag_c)), "B&C": cell(len(flag_b & flag_c)),
                       "A&B&C": cell(len(flag_a & flag_b & flag_c)), "B-A(CTA, PE 진단 없음)": cell(len(flag_b - flag_a)),
                       "C-A(PE 의심 의뢰, PE 진단 없음)": cell(len(flag_c - flag_a)), "A-B(PE 진단, ED 중 CTA 없음)": cell(len(flag_a - flag_b))},
           "cta_report_after_ed_out_stays": cell(len(cta_after_out)),
           "union_stays": cell(len(co)), "union_subjects": cell(len(subjects)),
           "ecg_rows": cell(len(ecg)), "radiology_rows": cell(len(rad)), "lab_rows_target": cell(len(labs)),
           "labevents_rows_scanned": n_lab}
    (pub / "extract_v2_public.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (sdir / "SEALED_README.txt").write_text("MIMIC credentialed 환자 단위 자료. Claude 세션·외부 서비스·공개 저장소 금지.\n",
                                            encoding="utf-8")
    log(f"DONE sealed={sdir.name}")


if __name__ == "__main__":
    main()

"""BASE-16 트랙 C — eICU-CRD 2.0 실제 의료진 진단 기록 변화 구성·집계(로컬 결정적, 원문 출력 없음, 2026-12-04).

핵심 기술 2(실시간 재검토)·1(가려진 추가 질환) 의 실제 평가 가능 범위 확인.
입력(로컬 보호 폴더 ~/medmap_ext_data/eicu_crd_2.0, SHA_OK): patient · diagnosis · admissionDx · pastHistory (+ 있으면 physicalExam·lab·vitalAperiodic 은 e2 에서).
분할(결과를 보기 전에 고정): 병원 단위 — hospitalid 의 sha256 짝/홀 → DEV / EVAL (local_protected/eicu_split.parquet).
정의(가정 명시):
  - 진단 기록 시각 = diagnosisoffset(입실 기준 분). 기록 시각 ≠ 실제 판단 시각(늦게 입력 가능).
  - 첫 기록 묶음 = 그 입실의 최소 diagnosisoffset ~ +60분 안에 기록된 진단(초기 진단).
  - 나중 추가 = 초기 묶음에 없던 진단 문자열(diagnosisstring)이 첫 기록 + 6시간 이후 처음 나타남.
  - 유형 A: 나중 추가 있음 / B: 초기 진단과 추가 진단이 모두 퇴실 시 활성 / C: 초기 진단 중 퇴실 시 비활성 있음
          D: 기록 시각이 한 번뿐(변화 확인 불가) / E: 초기 진단 비활성 + 추가 진단 있음(수정인지 단순 추가인지 기록상 구분 불가 — 오진 아님)
출력(집계만, 작은 칸 n<11 은 '<11' 로 가림): outputs/e1/eicu_dx_summary.json · 환자 단위 표는 local_protected/ 에만.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
SRC = Path.home() / "medmap_ext_data" / "eicu_crd_2.0"
OUT = HERE / "outputs" / "e1"
LP = HERE / "local_protected"
INIT_WIN = 60
LATER = 360


def cell(n):
    n = int(n)
    return n if n >= 11 else "<11"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pt = pd.read_csv(SRC / "patient.csv.gz", usecols=["patientunitstayid", "patienthealthsystemstayid", "uniquepid", "hospitalid",
                                                      "unitdischargeoffset", "hospitaldischargeyear"])
    split = pt[["patientunitstayid", "uniquepid", "hospitalid"]].copy()
    split["split"] = ["EVAL" if int(hashlib.sha256(f"B16E|{h}".encode()).hexdigest()[:8], 16) % 2 else "DEV" for h in split.hospitalid]
    split.to_parquet(LP / "eicu_split.parquet", index=False)
    dx = pd.read_csv(SRC / "diagnosis.csv.gz", usecols=["patientunitstayid", "activeupondischarge", "diagnosisoffset", "diagnosisstring", "diagnosispriority", "icd9code"])
    adx = pd.read_csv(SRC / "admissionDx.csv.gz", usecols=["patientunitstayid", "admitdxenteredoffset", "admitdxpath"])
    ph = pd.read_csv(SRC / "pastHistory.csv.gz", usecols=["patientunitstayid", "pasthistoryoffset", "pasthistoryenteredoffset", "pasthistorypath"])
    res = {"source": "eICU-CRD 2.0 (SHA_OK 파일만) — 실제 ICU 기록, 원문·ID 미출력", "definitions": __doc__.split("정의(가정 명시):")[1].split("출력")[0].strip()}
    res["n_unit_stays"] = int(pt.patientunitstayid.nunique())
    res["n_patients_uniquepid"] = int(pt.uniquepid.nunique())
    res["n_hospitals"] = int(pt.hospitalid.nunique())
    res["split_stays"] = split.split.value_counts().to_dict()
    res["split_hospitals"] = split.drop_duplicates("hospitalid").split.value_counts().to_dict()
    res["stays_with_admissionDx"] = int(adx.patientunitstayid.nunique())
    res["stays_with_diagnosis"] = int(dx.patientunitstayid.nunique())
    res["stays_with_pastHistory"] = int(ph.patientunitstayid.nunique())
    res["diagnosis_rows"] = int(len(dx))
    res["diagnosisoffset_quantiles_min"] = {str(q): float(dx.diagnosisoffset.quantile(q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)}
    res["diagnosispriority_counts"] = {str(k): int(v) for k, v in dx.diagnosispriority.value_counts(dropna=False).items()}
    res["active_upon_discharge_counts"] = {str(k): int(v) for k, v in dx.activeupondischarge.value_counts(dropna=False).items()}
    # 입실별 진단 경로
    dx = dx.sort_values(["patientunitstayid", "diagnosisoffset"])
    first = dx.groupby("patientunitstayid").diagnosisoffset.min().rename("first_off")
    dx = dx.join(first, on="patientunitstayid")
    dx["init"] = dx.diagnosisoffset <= dx.first_off + INIT_WIN
    init_set = dx[dx.init].groupby("patientunitstayid").diagnosisstring.agg(set)
    first_seen = dx.groupby(["patientunitstayid", "diagnosisstring"]).diagnosisoffset.min().reset_index()
    first_seen = first_seen.join(first, on="patientunitstayid")
    first_seen["is_init"] = [s in init_set.get(u, set()) for u, s in zip(first_seen.patientunitstayid, first_seen.diagnosisstring)]
    first_seen["later_new"] = (~first_seen.is_init) & (first_seen.diagnosisoffset >= first_seen.first_off + LATER)
    act = dx.groupby(["patientunitstayid", "diagnosisstring"]).activeupondischarge.agg(lambda x: bool(x.astype(str).str.lower().eq("true").any()))
    first_seen = first_seen.join(act.rename("active_end"), on=["patientunitstayid", "diagnosisstring"])
    n_times = dx.groupby("patientunitstayid").diagnosisoffset.nunique()
    g = first_seen.groupby("patientunitstayid")
    per = pd.DataFrame({
        "n_dx": g.size(),
        "n_later_new": g.later_new.sum(),
        "init_inactive": g.apply(lambda d: bool(((d.is_init) & (~d.active_end)).any())),
        "init_active": g.apply(lambda d: bool(((d.is_init) & (d.active_end)).any())),
        "later_active": g.apply(lambda d: bool(((d.later_new) & (d.active_end)).any())),
        "n_record_times": n_times})
    per["A_later_added"] = per.n_later_new > 0
    per["B_init_and_new_active"] = per.A_later_added & per.init_active & per.later_active
    per["C_init_inactive_at_discharge"] = per.init_inactive
    per["D_single_record_time"] = per.n_record_times == 1
    per["E_inactive_plus_new_ambiguous"] = per.init_inactive & per.A_later_added
    per = per.join(split.set_index("patientunitstayid")[["split"]])
    per["has_pasthx"] = per.index.isin(set(ph.patientunitstayid))
    per["has_admitdx"] = per.index.isin(set(adx.patientunitstayid))
    per.to_parquet(LP / "eicu_dx_per_stay.parquet")
    first_seen[["patientunitstayid", "diagnosisstring", "diagnosisoffset", "is_init", "later_new", "active_end"]].to_parquet(LP / "eicu_dx_paths.parquet", index=False)
    res["per_type_stays"] = {sp: {c: cell(per[per.split == sp][c].sum()) for c in
                                  ["A_later_added", "B_init_and_new_active", "C_init_inactive_at_discharge", "D_single_record_time", "E_inactive_plus_new_ambiguous"]}
                             for sp in ("DEV", "EVAL")}
    res["pasthx_and_later_new_stays"] = {sp: cell((per[per.split == sp].has_pasthx & per[per.split == sp].A_later_added).sum()) for sp in ("DEV", "EVAL")}
    res["admitdx_and_later_new_stays"] = {sp: cell((per[per.split == sp].has_admitdx & per[per.split == sp].A_later_added).sum()) for sp in ("DEV", "EVAL")}
    res["n_record_times_quantiles"] = {str(q): float(per.n_record_times.quantile(q)) for q in (0.25, 0.5, 0.75, 0.95)}
    # 나중 추가 진단의 질환군(diagnosisstring 상위 2단계, DEV 만 — 평가군 내용은 보지 않음)
    dev_ids = set(per[per.split == "DEV"].index)
    ln = first_seen[first_seen.later_new & first_seen.patientunitstayid.isin(dev_ids)]
    lv2 = ln.diagnosisstring.str.split("|").str[:2].str.join("|")
    res["DEV_later_new_top_groups(level2,n>=30)"] = {k: int(v) for k, v in lv2.value_counts().items() if v >= 30}
    lv1 = ln.diagnosisstring.str.split("|").str[0]
    res["DEV_later_new_by_system"] = {k: cell(v) for k, v in lv1.value_counts().items()}
    (OUT / "eicu_dx_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("definitions", "DEV_later_new_top_groups(level2,n>=30)")}, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main()

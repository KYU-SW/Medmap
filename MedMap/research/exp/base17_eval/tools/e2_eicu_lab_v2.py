"""BASE-17 트랙 C — eICU 실제 시간순 검사 → 의사 기록 진단 대비 '추가 질환 검토' 경고 (v2: 시간 누출·단위·기간 수정, 2026-12-04).

BASE-16 e2(v1) 대비 수정:
  1) 기존 질환(CKD)을 '그 시각까지 알려진 정보'로만 판단: 과거력 = pasthistoryenteredoffset ≤ t, 입실 진단 = admitdxenteredoffset ≤ t,
     진단 기록 = diagnosisoffset ≤ t. (v1 은 나중에 기록된 CKD 진단도 처음부터 기존 질환으로 씀 = 시간 누출.)
     하위집단 = 첫 해당 검사 이용 시각에 CKD 가 이미 알려진 입실.
  2) 단위 확인: labmeasurenamesystem 이 기대 단위인 행만 사용(집계로 단위 분포 보고).
  3) 기간: 결과 이용 시각 ≤ unitdischargeoffset. 입실 전(음수 오프셋) 결과는 입실 시점 정보로 사용.
  4) 같은 진단 반복 등록 = 첫 기록 시각만 사용. 이후 진단이 단순 추가인지 새 임상 사건인지는 기록상 구분 불가(보고).
지식 = 임상 지침 검사 기준(사전 고정): AKI KDIGO 2012(48h ≥0.3 mg/dL 또는 7일 최저값 ×1.5) / 단순 Cr ≥1.5 · K ≥5.5 · K <3.5 · Na <135 · 혈소판 <150 · 혈당 <70.
정책: P0 무상태 단순(매 결과 재실행) · P1 의사 기록 진단 인지 · P2 인지 + 상태 보존(같은 질환 재경고는 기준 해소 후 재충족 때만).
같은 경고량: 입실 단위 '첫 경고까지' 정책별 경고 입실 수를 맞춰 비교하지 않고, 각 정책의 실제 경고량과 함께 보고(입실당 경고·입실 비율).
평가 = 후향 기록 일치(오진 판정 아님). 출력: outputs/e2/eicu_lab_summary_v2.json (집계, 작은 칸 <11 가림)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
B16 = HERE.parent / "base16_eval"
SRC = Path.home() / "medmap_ext_data" / "eicu_crd_2.0"
OUT = HERE / "outputs" / "e2"
UNITS = {"creatinine": {"mg/dL"}, "potassium": {"mmol/L", "mEq/L"}, "sodium": {"mmol/L", "mEq/L"}, "platelets x 1000": {"K/mcL", "K/uL", "10^3/uL"},
         "glucose": {"mg/dL"}, "bedside glucose": {"mg/dL"}}
TARGETS = {
    "AKI": {"lab": ["creatinine"], "dx": ["acute renal failure", "acute kidney injury"]},
    "HYPERK": {"lab": ["potassium"], "dx": ["hyperkalemia"], "rule": lambda v: v >= 5.5},
    "HYPOK": {"lab": ["potassium"], "dx": ["hypokalemia"], "rule": lambda v: v < 3.5},
    "HYPONA": {"lab": ["sodium"], "dx": ["hyponatremia"], "rule": lambda v: v < 135},
    "THROMBO": {"lab": ["platelets x 1000"], "dx": ["thrombocytopenia"], "rule": lambda v: v < 150},
    "HYPOGLY": {"lab": ["glucose", "bedside glucose"], "dx": ["hypoglycemia"], "rule": lambda v: v < 70},
}
CKD_PAT = "chronic kidney disease|chronic renal|renal insufficiency|ckd|end stage renal|esrd|dialysis"
WIN = 48 * 60


def cell(n):
    return int(n) if n >= 11 else "<11"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    split = pd.read_parquet(B16 / "local_protected" / "eicu_split.parquet").set_index("patientunitstayid").split
    lab = pd.read_csv(SRC / "lab.csv.gz", usecols=["patientunitstayid", "labresultoffset", "labname", "labresult", "labresultrevisedoffset", "labmeasurenamesystem"])
    names = {n for t in TARGETS.values() for n in t["lab"]}
    lab = lab[lab.labname.isin(names)]
    res = {"doc": __doc__.split("출력:")[0].strip(),
           "unit_distribution": {n: {str(k): int(v) for k, v in lab[lab.labname == n].labmeasurenamesystem.value_counts(dropna=False).head(6).items()} for n in sorted(names)}}
    ok_unit = np.array([u in UNITS[n] for n, u in zip(lab.labname, lab.labmeasurenamesystem)])
    res["rows_dropped_unit"] = int((~ok_unit).sum())
    lab = lab[ok_unit & lab.labresult.notna()].copy()
    rv = lab.labresultrevisedoffset
    lab["avail"] = np.where(rv.notna() & (rv >= lab.labresultoffset), rv, lab.labresultoffset)
    pt = pd.read_csv(SRC / "patient.csv.gz", usecols=["patientunitstayid", "unitdischargeoffset"]).set_index("patientunitstayid").unitdischargeoffset
    lab = lab[lab.avail <= lab.patientunitstayid.map(pt).fillna(np.inf)]
    lab = lab.sort_values(["patientunitstayid", "avail"])
    dx = pd.read_csv(SRC / "diagnosis.csv.gz", usecols=["patientunitstayid", "diagnosisoffset", "diagnosisstring"])
    dx["s"] = dx.diagnosisstring.str.lower()
    ph = pd.read_csv(SRC / "pastHistory.csv.gz", usecols=["patientunitstayid", "pasthistoryenteredoffset", "pasthistorypath"])
    adx = pd.read_csv(SRC / "admissionDx.csv.gz", usecols=["patientunitstayid", "admitdxenteredoffset", "admitdxpath"])
    # CKD 가 처음 알려진 시각(입실 기준 분)
    t1 = ph[ph.pasthistorypath.str.lower().str.contains(CKD_PAT, na=False)].groupby("patientunitstayid").pasthistoryenteredoffset.min()
    t2 = adx[adx.admitdxpath.str.lower().str.contains(CKD_PAT, na=False)].groupby("patientunitstayid").admitdxenteredoffset.min()
    t3 = dx[dx.s.str.contains("chronic kidney|chronic renal|end stage renal|esrd", na=False)].groupby("patientunitstayid").diagnosisoffset.min()
    ckd_t = pd.concat([t1, t2, t3], axis=1).min(axis=1)
    res["ckd_known_any_time_stays"] = cell(len(ckd_t))
    out = {}
    for G, cfg in TARGETS.items():
        L = lab[lab.labname.isin(cfg["lab"])]
        dg = dx[dx.s.str.contains("|".join(cfg["dx"]), na=False)]
        first_dx = dg.groupby("patientunitstayid").diagnosisoffset.min()
        rows = []
        for sid, g in L.groupby("patientunitstayid", sort=False):
            t = g.avail.values.astype(float)
            v = pd.to_numeric(g.labresult, errors="coerce").values
            m = ~np.isnan(v)
            t, v = t[m], v[m]
            if not len(t):
                continue
            fd = first_dx.get(sid, np.inf)
            ck = ckd_t.get(sid, np.inf)
            ckd_at_start = bool(ck <= t[0])
            if G == "AKI":
                kd = np.zeros(len(v), bool)
                for i in range(len(v)):
                    w48 = (t >= t[i] - WIN) & (t < t[i])
                    w7 = (t >= t[i] - 7 * 1440) & (t < t[i])
                    if (w48.any() and v[i] - v[w48].min() >= 0.3) or (w7.any() and v[i] >= 1.5 * v[w7].min()):
                        kd[i] = True
                crit = {"SIMPLE": v >= 1.5, "KDIGO": kd}
            else:
                crit = {"SIMPLE": cfg["rule"](v)}
            for cname, c in crit.items():
                known_at = t >= fd
                p1 = c & ~known_at
                p2 = np.zeros(len(c), bool)
                prev = False
                for i in range(len(c)):
                    if p1[i] and not prev:
                        p2[i] = True
                    prev = c[i]
                for pol, a in (("P0", c), ("P1", p1), ("P2", p2)):
                    n = int(a.sum())
                    rows.append({"sid": sid, "crit": cname, "pol": pol, "n_alerts": n, "first_alert": t[a][0] if n else None,
                                 "dx_first": fd if np.isfinite(fd) else None, "dx_before_first_lab": bool(fd <= t[0]), "ckd": ckd_at_start, "split": split.get(sid, "NA")})
        R = pd.DataFrame(rows)
        res_g = {"stays_with_lab": cell(R.sid.nunique()), "stays_with_dx": cell(len(first_dx))}
        for sp in ("DEV", "EVAL"):
            for cname in R.crit.unique():
                for pol in ("P0", "P1", "P2"):
                    for sub, mask in (("ALL", None), ("CKD_KNOWN_AT_START", True), ("NO_CKD_AT_START", False)):
                        X = R[(R.split == sp) & (R.crit == cname) & (R.pol == pol)]
                        if mask is not None:
                            X = X[X.ckd == mask]
                        if len(X) < 11:
                            continue
                        al = X[X.n_alerts > 0]
                        later = al.dx_first.notna() & (al.dx_first > al.first_alert)
                        newly = X[X.dx_first.notna() & ~X.dx_before_first_lab]           # 첫 검사 이후에 처음 기록된 진단
                        hit = newly[newly.first_alert.notna() & (newly.first_alert < newly.dx_first) & (newly.dx_first - newly.first_alert <= WIN)]
                        res_g[f"{sp}|{cname}|{pol}|{sub}"] = {
                            "stays": cell(len(X)), "alerts_per_100_stays": float(100 * X.n_alerts.sum() / len(X)),
                            "stays_alerted_per_100": float(100 * len(al) / len(X)),
                            "repeat_alerts_per_alerted_stay": float((al.n_alerts - 1).mean()) if len(al) else None,
                            "alerted_then_dx_recorded_later": float(later.mean()) if len(al) else None,
                            "alerts_per_later_recorded_dx(NNA)": float(al.n_alerts.sum() / later.sum()) if later.sum() else None,
                            "new_dx_after_first_lab": cell(len(newly)),
                            "new_dx_with_prior_alert_le48h": float(len(hit) / len(newly)) if len(newly) else None,
                            "lead_time_median_h": float(((al.dx_first - al.first_alert)[later] / 60).median()) if later.any() else None}
        out[G] = res_g
        print(G, {k: {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()} for k, v in res_g.items() if isinstance(v, dict) and k.startswith("EVAL") and "|ALL" in k})
    res["targets"] = out
    (OUT / "eicu_lab_summary_v2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

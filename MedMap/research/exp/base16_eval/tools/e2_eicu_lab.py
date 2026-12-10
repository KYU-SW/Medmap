"""BASE-16 트랙 C — eICU 실제 시간순 검사 결과 → 의사 기록 진단 대비 '추가 질환 검토' 경고 평가(로컬 결정적, 원문·ID 미출력, 2026-12-04).

핵심 기술 1(기존 질환에 가려진 새 질환) · 2(새 근거 이후 재검토, 반복 경고).
지식 = 임상 지침 검사 기준(사전 고정, 평가 결과로 조정하지 않음):
  AKI(KDIGO 2012 혈청 크레아티닌 기준): 48시간 내 ≥0.3 mg/dL 상승 또는 이전 7일(입실 중) 최저값의 ≥1.5배. 단순 기준 = 크레아티닌 ≥1.5 mg/dL.
  고칼륨혈증 K ≥5.5 · 저칼륨혈증 K <3.5 · 저나트륨혈증 Na <135 · 혈소판감소 <150 ×10^3/µL · 저혈당 <70 mg/dL
  (일반 참고 범위 기준. 단순 기준과 같음 — AKI 만 변화 기준/단순 기준이 다름.)
진단 일치(의사 기록): diagnosisstring 에 해당 진단 문자열 포함(예: 'acute renal failure'). 기록 시각 = diagnosisoffset.
결과 이용 가능 시각 = labresultrevisedoffset(있고 ≥ labresultoffset) 아니면 labresultoffset (보수적: 늦은 쪽).
정책:
  P0 무상태 단순: 기준 충족 결과마다 경고(의사 기록 진단 무시)
  P1 가설 인지: 그 시각 의사 기록 진단에 이미 있으면 경고 안 함
  P2 가설 인지 + 상태 보존: P1 + 같은 질환 경고는 한 번(기준이 해소됐다가 다시 충족될 때만 재경고)
  P2_KDIGO(AKI): P2 와 같되 AKI 판정에 KDIGO 변화 기준 사용
평가(병원 단위 EVAL; DEV 는 파이프라인 확인만): 경고 후 같은 진단이 이후 기록됨(=이후 기록 일치, 오진 아님 — 기록 기반)
  · 경고 부담(입실 100건당) · 반복 경고 비율 · 이후 새로 기록된 진단 중 앞선 경고가 있던 비율(48시간 내) · 선행 시간 중앙값.
  기존 질환 하위집단: 과거력/입실 시 CKD 기록 입실 — AKI 단순 기준 vs KDIGO 변화 기준(가려진 새 질환).
출력: outputs/e2/eicu_lab_summary.json (집계만)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
SRC = Path.home() / "medmap_ext_data" / "eicu_crd_2.0"
LP = HERE / "local_protected"
OUT = HERE / "outputs" / "e2"
TARGETS = {
    "AKI": {"lab": ["creatinine"], "dx": ["acute renal failure", "acute kidney injury"]},
    "HYPERK": {"lab": ["potassium"], "dx": ["hyperkalemia"], "rule": lambda v: v >= 5.5},
    "HYPOK": {"lab": ["potassium"], "dx": ["hypokalemia"], "rule": lambda v: v < 3.5},
    "HYPONA": {"lab": ["sodium"], "dx": ["hyponatremia"], "rule": lambda v: v < 135},
    "THROMBO": {"lab": ["platelets x 1000"], "dx": ["thrombocytopenia"], "rule": lambda v: v < 150},
    "HYPOGLY": {"lab": ["glucose", "bedside glucose"], "dx": ["hypoglycemia"], "rule": lambda v: v < 70},
}
CKD_PAT = ["chronic kidney disease", "chronic renal", "renal insufficiency", "ckd", "end stage renal", "esrd", "dialysis"]
WIN = 48 * 60


def cell(n):
    return int(n) if n >= 11 else "<11"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    split = pd.read_parquet(LP / "eicu_split.parquet").set_index("patientunitstayid").split
    lab = pd.read_csv(SRC / "lab.csv.gz", usecols=["patientunitstayid", "labresultoffset", "labname", "labresult", "labresultrevisedoffset"])
    names = {n for t in TARGETS.values() for n in t["lab"]}
    res = {"doc": __doc__.split("출력:")[0].strip(), "labname_counts_used": {n: int((lab.labname == n).sum()) for n in sorted(names)}}
    lab = lab[lab.labname.isin(names) & lab.labresult.notna()].copy()
    rv = lab.labresultrevisedoffset
    lab["avail"] = np.where(rv.notna() & (rv >= lab.labresultoffset), rv, lab.labresultoffset)
    lab = lab.sort_values(["patientunitstayid", "avail"])
    dx = pd.read_csv(SRC / "diagnosis.csv.gz", usecols=["patientunitstayid", "diagnosisoffset", "diagnosisstring"])
    dx["s"] = dx.diagnosisstring.str.lower()
    ph = pd.read_csv(SRC / "pastHistory.csv.gz", usecols=["patientunitstayid", "pasthistorypath"])
    adx = pd.read_csv(SRC / "admissionDx.csv.gz", usecols=["patientunitstayid", "admitdxpath"])
    ckd = set(ph[ph.pasthistorypath.str.lower().str.contains("|".join(CKD_PAT), na=False)].patientunitstayid) | \
        set(dx[dx.s.str.contains("chronic kidney|chronic renal|end stage renal|esrd", na=False)].patientunitstayid)
    pt = pd.read_csv(SRC / "patient.csv.gz", usecols=["patientunitstayid", "unitdischargeoffset"]).set_index("patientunitstayid").unitdischargeoffset
    res["ckd_stays"] = cell(len(ckd))
    out = {}
    for G, cfg in TARGETS.items():
        L = lab[lab.labname.isin(cfg["lab"])]
        dg = dx[dx.s.str.contains("|".join(cfg["dx"]), na=False)]
        first_dx = dg.groupby("patientunitstayid").diagnosisoffset.min()
        stays = L.patientunitstayid.unique()
        rows = []
        for sid, g in L.groupby("patientunitstayid", sort=False):
            t = g.avail.values
            v = pd.to_numeric(g.labresult, errors="coerce").values
            ok = ~np.isnan(v)
            t, v = t[ok], v[ok]
            if not len(t):
                continue
            fd = first_dx.get(sid, np.inf)
            if G == "AKI":
                simple = v >= 1.5
                kd = np.zeros(len(v), bool)
                for i in range(len(v)):
                    w48 = (t >= t[i] - WIN) & (t < t[i])
                    w7 = (t >= t[i] - 7 * 1440) & (t < t[i])
                    if w48.any() and v[i] - v[w48].min() >= 0.3:
                        kd[i] = True
                    elif w7.any() and v[i] >= 1.5 * v[w7].min():
                        kd[i] = True
                crit = {"SIMPLE": simple, "KDIGO": kd}
            else:
                crit = {"SIMPLE": cfg["rule"](v)}
            for cname, c in crit.items():
                known_at = t >= fd                       # 그 시각 의사 기록 진단에 이미 있음
                p0 = c
                p1 = c & ~known_at
                p2 = np.zeros(len(c), bool)
                prev = False
                for i in range(len(c)):
                    if p1[i] and not prev:
                        p2[i] = True
                    prev = c[i]
                for pol, a in (("P0", p0), ("P1", p1), ("P2", p2)):
                    n = int(a.sum())
                    first = t[a][0] if n else None
                    rows.append({"sid": sid, "crit": cname, "pol": pol, "n_alerts": n, "first_alert": first,
                                 "dx_first": fd if np.isfinite(fd) else None, "ckd": sid in ckd, "split": split.get(sid, "NA")})
        R = pd.DataFrame(rows)
        res_g = {"stays_with_lab": cell(len(stays)), "stays_with_dx": cell(len(first_dx))}
        for sp in ("DEV", "EVAL"):
            for cname in R.crit.unique():
                for pol in ("P0", "P1", "P2"):
                    for sub, mask in (("ALL", None), ("CKD", True), ("NO_CKD", False)):
                        X = R[(R.split == sp) & (R.crit == cname) & (R.pol == pol)]
                        if mask is not None:
                            X = X[X.ckd == mask]
                        if len(X) < 11:
                            continue
                        al = X[X.n_alerts > 0]
                        later = al.dx_first.notna() & (al.dx_first > al.first_alert)
                        newly = X[X.dx_first.notna()]
                        # 이후 새로 기록된 진단 중 48시간 안 앞선 경고가 있던 비율(이미 첫 결과 전에 기록된 것 제외)
                        nl = newly[newly.first_alert.notna() & (newly.first_alert < newly.dx_first) & (newly.dx_first - newly.first_alert <= WIN)]
                        newly_after_lab = newly[newly.dx_first > 0]
                        res_g[f"{sp}|{cname}|{pol}|{sub}"] = {
                            "stays": cell(len(X)), "alerts_per_100_stays": float(100 * X.n_alerts.sum() / len(X)),
                            "stays_alerted_per_100": float(100 * len(al) / len(X)),
                            "repeat_alerts_per_alerted_stay": float((al.n_alerts - 1).mean()) if len(al) else None,
                            "alerted_then_dx_recorded_later(PPV-like)": float(later.mean()) if len(al) else None,
                            "dx_recorded_with_prior_alert_le48h": float(len(nl) / len(newly_after_lab)) if len(newly_after_lab) else None,
                            "lead_time_median_h": float(((al.dx_first - al.first_alert)[later] / 60).median()) if later.any() else None}
        out[G] = res_g
        print(G, {k: (v if not isinstance(v, dict) else {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()}) for k, v in res_g.items() if k.startswith("EVAL") and k.endswith(("ALL", "CKD"))})
    res["targets"] = out
    (OUT / "eicu_lab_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

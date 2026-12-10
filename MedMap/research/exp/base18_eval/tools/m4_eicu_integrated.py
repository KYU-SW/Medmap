"""BASE-18 트랙 3 — eICU 실제 환자 정보 통합 평가 A~H(로컬 결정적, 원문·ID 미출력, 2026-12-04).

과제(기록 일치 — 오진 판정 아님): 결정 시점 t(해당 검사 결과가 이용 가능해진 시각, 그 진단이 아직 기록되기 전)에서
  '이 진단이 t 이후 48시간 안에 새로 기록되는가'를 예측·경고. 이미 기록된 뒤의 시점은 제외(의사 판단 인지).
대상: 기존 6개(AKI·고칼륨·저칼륨·저나트륨·혈소판감소·저혈당) + 진찰·활력·검사로 지원되는 추가 3개(저혈압/쇼크·빈혈·고혈당).
분할: BASE-16 병원 단위 DEV/EVAL 그대로. 모델 학습·문턱·특징 선택 = DEV 병원만.
비교(같은 결정 시점·같은 라벨):
  A 단순 검사 기준(지침 문턱) — 규칙 점수
  B 검사만 로지스틱 회귀(현재값·직전값·변화·48h 최저·최고·측정 수)
  C B + 기존 질환(과거력·입실 진단, 기록 시각 ≤ t)
  D B + 진찰 소견(physicalExam 경로 상위 항목, 기록 ≤ t)
  E B + 간헐 활력징후(비침습 혈압, 기록 ≤ t)
  F 전체 정보(B+C+D+E)
  G F + 의사 판단(그 시각까지 기록된 진단의 장기계 + 관련 장기계 진단 이미 있음)
  H G + 의료 지식(지침 규칙 플래그: KDIGO 변화 기준·기존 CKD 와 변화 기준 상호작용·검사 이상 ↔ 현재 진단 설명 여부)
지표: 결정 시점 AUROC · 같은 경고량(EVAL 결정 시점의 상위 b%, 정답 미사용)에서 '이후 48h 내 새로 기록' 탐지
      · 입실 단위: 새로 기록된 진단 중 48h 안 앞선 경고 비율(최초 경고만이 아니라 기록 직전 48h 안 어느 경고든) · 입실당 경고 수.
출력: outputs/m4/eicu_integrated.json · 캐시 local_protected/eicu_cache/*.parquet
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
B16 = HERE.parent / "base16_eval"
SRC = Path.home() / "medmap_ext_data" / "eicu_crd_2.0"
CACHE = HERE / "local_protected" / "eicu_cache"
OUT = HERE / "outputs" / "m4"
WIN = 48 * 60
LABS = {"creatinine": "mg/dL", "potassium": "mmol/L", "sodium": "mmol/L", "platelets x 1000": "K/mcL", "glucose": "mg/dL", "bedside glucose": "mg/dL", "Hgb": "g/dL"}
T = {
    "AKI": {"lab": ["creatinine"], "dx": "acute renal failure|acute kidney injury", "rule": lambda v: v >= 1.5, "sys": "renal"},
    "HYPERK": {"lab": ["potassium"], "dx": "hyperkalemia", "rule": lambda v: v >= 5.5, "sys": "renal"},
    "HYPOK": {"lab": ["potassium"], "dx": "hypokalemia", "rule": lambda v: v < 3.5, "sys": "renal"},
    "HYPONA": {"lab": ["sodium"], "dx": "hyponatremia", "rule": lambda v: v < 135, "sys": "renal"},
    "THROMBO": {"lab": ["platelets x 1000"], "dx": "thrombocytopenia", "rule": lambda v: v < 150, "sys": "hematology"},
    "HYPOGLY": {"lab": ["glucose", "bedside glucose"], "dx": "hypoglycemia", "rule": lambda v: v < 70, "sys": "endocrine"},
    "ANEMIA": {"lab": ["Hgb"], "dx": "anemia", "rule": lambda v: v < 8, "sys": "hematology"},
    "HYPERGLY": {"lab": ["glucose", "bedside glucose"], "dx": "hyperglycemia", "rule": lambda v: v > 180, "sys": "endocrine"},
    "HYPOTENSION": {"vital": "noninvasivemean", "dx": "hypotension|shock", "rule": lambda v: v < 65, "sys": "cardiovascular"},
}
CKD = "chronic kidney disease|chronic renal|renal insufficiency|ckd|end stage renal|esrd|dialysis"
MAX_PTS = 12


def cache():
    CACHE.mkdir(parents=True, exist_ok=True)
    if not (CACHE / "lab.parquet").exists():
        parts = []
        for ch in pd.read_csv(SRC / "lab.csv.gz", usecols=["patientunitstayid", "labresultoffset", "labname", "labresult", "labresultrevisedoffset", "labmeasurenamesystem"], chunksize=2_000_000):
            ch = ch[ch.labname.isin(list(LABS))]
            ch = ch[[u == LABS[n] for n, u in zip(ch.labname, ch.labmeasurenamesystem)]]
            rv = ch.labresultrevisedoffset
            ch = ch.assign(t=np.where(rv.notna() & (rv >= ch.labresultoffset), rv, ch.labresultoffset).astype("float32"),
                           v=pd.to_numeric(ch.labresult, errors="coerce").astype("float32"))
            parts.append(ch[["patientunitstayid", "labname", "t", "v"]].dropna())
        pd.concat(parts).to_parquet(CACHE / "lab.parquet", index=False)
    if not (CACHE / "vital.parquet").exists():
        parts = []
        for ch in pd.read_csv(SRC / "vitalAperiodic.csv.gz", usecols=["patientunitstayid", "observationoffset", "noninvasivesystolic", "noninvasivemean"], chunksize=3_000_000):
            parts.append(ch.dropna(subset=["noninvasivemean"]).astype({"observationoffset": "float32", "noninvasivesystolic": "float32", "noninvasivemean": "float32"}))
        pd.concat(parts).rename(columns={"observationoffset": "t"}).to_parquet(CACHE / "vital.parquet", index=False)
    if not (CACHE / "pe.parquet").exists():
        parts = []
        for ch in pd.read_csv(SRC / "physicalExam.csv.gz", usecols=["patientunitstayid", "physicalexamoffset", "physicalexampath"], chunksize=3_000_000):
            p = ch.physicalexampath.str.split("/").str[3:7].str.join("/")          # 'notes/Progress Notes/Physical Exam/' 이후 4단계(구조화 경로)
            parts.append(pd.DataFrame({"patientunitstayid": ch.patientunitstayid, "t": ch.physicalexamoffset.astype("float32"), "path": p}))
        pd.concat(parts).to_parquet(CACHE / "pe.parquet", index=False)


def lab_feats(L):
    """같은 입실·같은 검사 시계열 → 결정 시점 특징(현재·직전·변화·48h 최저/최고·누적 수)."""
    L = L.sort_values(["patientunitstayid", "t"]).copy()
    g = L.groupby("patientunitstayid")
    L["prev"] = g.v.shift(1)
    L["delta"] = L.v - L.prev
    L["n"] = g.cumcount() + 1
    td = pd.to_timedelta(L.t, unit="min")
    L = L.assign(td=td).set_index("td")
    L["mn48"] = L.groupby("patientunitstayid").v.transform(lambda s: s.rolling("2880min").min())
    L["mx48"] = L.groupby("patientunitstayid").v.transform(lambda s: s.rolling("2880min").max())
    L["mn7d"] = L.groupby("patientunitstayid").v.transform(lambda s: s.rolling("10080min", closed="left").min())
    return L.reset_index(drop=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cache()
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    split = pd.read_parquet(B16 / "local_protected" / "eicu_split.parquet").set_index("patientunitstayid").split
    lab, vit, pe = pd.read_parquet(CACHE / "lab.parquet"), pd.read_parquet(CACHE / "vital.parquet"), pd.read_parquet(CACHE / "pe.parquet")
    dx = pd.read_csv(SRC / "diagnosis.csv.gz", usecols=["patientunitstayid", "diagnosisoffset", "diagnosisstring"])
    dx["s"] = dx.diagnosisstring.str.lower()
    dx = dx.drop(columns=["diagnosisstring"])
    dx["sys"] = dx.s.str.split("|").str[0].astype("category")
    ph = pd.read_csv(SRC / "pastHistory.csv.gz", usecols=["patientunitstayid", "pasthistoryenteredoffset", "pasthistorypath"])
    adx = pd.read_csv(SRC / "admissionDx.csv.gz", usecols=["patientunitstayid", "admitdxenteredoffset", "admitdxpath"])
    dev_ids = set(split[split == "DEV"].index)
    # 특징 어휘(DEV 만으로): 과거력 상위 25 경로 · 입실 진단 상위 25 · 진찰 상위 40 · 진단 장기계
    ph["k"] = ph.pasthistorypath.str.split("/").str[4:6].str.join("/")
    PHV = ph[ph.patientunitstayid.isin(dev_ids)].k.value_counts().head(25).index.tolist()
    adx["k"] = adx.admitdxpath.str.split("|").str[:4].str.join("|")
    ADV = adx[adx.patientunitstayid.isin(dev_ids)].k.value_counts().head(25).index.tolist()
    PEV = pe[pe.patientunitstayid.isin(dev_ids)].path.value_counts().head(40).index.tolist()
    pe = pe[pe.path.isin(PEV)].groupby(["patientunitstayid", "path"]).t.min().reset_index()      # 메모리: 필요한 경로의 첫 기록만
    vv = vit.sort_values("t")[["patientunitstayid", "t", "noninvasivemean", "noninvasivesystolic"]].reset_index(drop=True)   # 한 번만 정렬
    hyp_src = vit[["patientunitstayid", "t", "noninvasivemean"]].copy()
    del vit
    dx = dx[["patientunitstayid", "diagnosisoffset", "s", "sys"]]
    SYS = dx.sys.value_counts().head(16).index.tolist()
    ckd_t = pd.concat([ph[ph.pasthistorypath.str.lower().str.contains(CKD, na=False)].groupby("patientunitstayid").pasthistoryenteredoffset.min(),
                       adx[adx.admitdxpath.str.lower().str.contains(CKD, na=False)].groupby("patientunitstayid").admitdxenteredoffset.min(),
                       dx[dx.s.str.contains("chronic kidney|chronic renal|end stage renal|esrd", na=False)].groupby("patientunitstayid").diagnosisoffset.min()], axis=1).min(axis=1)

    def first_time_table(df, idcol, tcol, kcol, vocab):
        d = df[df[kcol].isin(vocab)].groupby([idcol, kcol])[tcol].min().unstack()
        return d.reindex(columns=vocab)

    PH_t = first_time_table(ph, "patientunitstayid", "pasthistoryenteredoffset", "k", PHV)
    AD_t = first_time_table(adx, "patientunitstayid", "admitdxenteredoffset", "k", ADV)
    PE_t = first_time_table(pe, "patientunitstayid", "t", "path", PEV)
    SY_t = first_time_table(dx, "patientunitstayid", "diagnosisoffset", "sys", SYS)
    res = {"doc": __doc__.split("출력:")[0].strip(), "vocab_sizes": {"pasthistory": len(PHV), "admitdx": len(ADV), "physexam": len(PEV), "dx_systems": len(SYS)}, "targets": {}}
    rng = np.random.default_rng(18)
    for G, cfg in T.items():
        first_dx = dx[dx.s.str.contains(cfg["dx"], na=False)].groupby("patientunitstayid").diagnosisoffset.min()
        if "lab" in cfg:
            L = lab[lab.labname.isin(cfg["lab"])][["patientunitstayid", "t", "v"]]
        else:
            L = hyp_src.rename(columns={cfg["vital"]: "v"})
        L = lab_feats(L)
        L["fd"] = L.patientunitstayid.map(first_dx)
        L = L[L.fd.isna() | (L.t < L.fd)]                                    # 이미 기록된 뒤 = 의사 판단에 있음 → 제외
        L = L[L.groupby("patientunitstayid").cumcount() < MAX_PTS]          # 입실당 앞쪽 결정 시점 최대 12
        L["y"] = (L.fd.notna() & (L.fd > L.t) & (L.fd - L.t <= WIN)).astype(int)
        L["split"] = L.patientunitstayid.map(split)
        L = L[L.split.isin(["DEV", "EVAL"])].reset_index(drop=True)
        # 시점 의존 특징(기록 ≤ t 만)
        sid, t = L.patientunitstayid.values, L.t.values

        def known(Tab):
            M = Tab.reindex(sid).values
            M = M.astype(np.float32)
            return (~np.isnan(M) & (M <= t[:, None])).astype(np.float32)
        Xc = np.hstack([known(PH_t), known(AD_t)])
        Xd = known(PE_t)
        Lv = pd.merge_asof(L[["patientunitstayid", "t"]].reset_index().sort_values("t"), vv,
                           on="t", by="patientunitstayid", direction="backward").sort_values("index")
        Xe = np.nan_to_num(Lv[["noninvasivemean", "noninvasivesystolic"]].values.astype(np.float32), nan=-1)
        Xe = np.hstack([Xe, (Lv[["noninvasivemean"]].values > 0).astype(np.float32)])
        sysk = known(SY_t)
        same = sysk[:, SYS.index(cfg["sys"])][:, None] if cfg["sys"] in SYS else np.zeros((len(L), 1), np.float32)
        Xg = np.hstack([sysk, same])
        v = L.v.values.astype(np.float32)
        rule = cfg["rule"](v).astype(np.float32)
        ck = (L.patientunitstayid.map(ckd_t).values <= t).astype(np.float32)
        kd = (((L.delta.values >= 0.3) | (v >= 1.5 * np.nan_to_num(L.mn7d.values, nan=np.inf))) if G == "AKI" else np.zeros(len(L), bool)).astype(np.float32)
        unexpl = rule * (1 - same[:, 0])                                     # 지침 이상인데 관련 장기계 진단이 아직 없음(지식: 검사 이상 ↔ 진단 설명)
        Xh = np.stack([rule, kd, ck, kd * ck, unexpl], 1)
        Xb = np.nan_to_num(np.stack([v, L.prev.values, L.delta.values, L.mn48.values, L.mx48.values, np.log1p(L.n.values)], 1).astype(np.float32), nan=0.0)
        Xb = np.hstack([Xb, rule[:, None]])
        blocks = {"B": [Xb], "C": [Xb, Xc], "D": [Xb, Xd], "E": [Xb, Xe], "F": [Xb, Xc, Xd, Xe], "G": [Xb, Xc, Xd, Xe, Xg], "H": [Xb, Xc, Xd, Xe, Xg, Xh]}
        dv, ev = (L.split == "DEV").values, (L.split == "EVAL").values
        y = L.y.values
        out = {"n_points": {"DEV": int(dv.sum()), "EVAL": int(ev.sum())}, "pos_rate_EVAL": float(y[ev].mean()), "n_stays_EVAL": int(L[ev].patientunitstayid.nunique()), "methods": {}}
        scores = {"A": rule + 1e-3 * np.abs(v - np.nanmedian(v))}            # 규칙 점수(동점은 극단값 순)
        for k, bl in blocks.items():
            X = np.hstack(bl)                                                # 한 번에 하나만 만들고 바로 버림(메모리)
            mu, sd = X[dv].mean(0), X[dv].std(0) + 1e-6
            idx = np.where(dv)[0]
            if len(idx) > 400_000:
                idx = rng.choice(idx, 400_000, replace=False)
            m = LogisticRegression(max_iter=300, C=1.0, class_weight="balanced")
            m.fit((X[idx] - mu) / sd, y[idx])
            scores[k] = np.concatenate([m.predict_proba((X[i:i + 200_000] - mu) / sd)[:, 1] for i in range(0, len(X), 200_000)])
            del X
        Le = L[ev].reset_index(drop=True)
        ye = y[ev]
        n_st = Le.patientunitstayid.nunique()
        newdx = Le.groupby("patientunitstayid").fd.first().dropna()
        for k, sc in scores.items():
            se = sc[ev]
            d = {"auroc": float(roc_auc_score(ye, se)) if 0 < ye.mean() < 1 else None, "budget": {}}
            for b in (5, 10, 20, 40):                                        # 경고 수 = 입실 100건당 b
                n_al = int(round(n_st * b / 100))
                thr = np.sort(se)[::-1][min(n_al, len(se) - 1)]
                al = se > thr
                A = Le[al]
                M = A[["patientunitstayid", "t"]].merge(newdx.rename("f").reset_index(), on="patientunitstayid")
                hit = int(M[(M.t < M.f) & (M.f - M.t <= WIN)].patientunitstayid.nunique())
                d["budget"][b] = {"point_detect_y": float(al[ye == 1].mean()), "point_precision": float(ye[al].mean()) if al.any() else None,
                                  "stays_alerted_per_100": float(100 * A.patientunitstayid.nunique() / n_st),
                                  "new_dx_with_alert_in_prior_48h": float(hit / len(newdx)) if len(newdx) else None}
            out["methods"][k] = d
        out["n_new_dx_EVAL_stays"] = int(len(newdx))
        res["targets"][G] = out
        del L, Lv, Xb, Xc, Xd, Xe, Xg, Xh, blocks, scores
        import gc
        gc.collect()
        print(G, out["n_points"], round(out["pos_rate_EVAL"], 4), {k: (round(v["auroc"], 3) if v["auroc"] else None, round(v["budget"][10]["new_dx_with_alert_in_prior_48h"] or 0, 3)) for k, v in out["methods"].items()}, flush=True)
        (OUT / "eicu_integrated.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

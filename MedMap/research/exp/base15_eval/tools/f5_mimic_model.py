"""BASE-15 트랙 E(BASE-14 e3_model 복사 후 수정: 결측 대치·표준화를 겹 안 학습 자료에서만 적합, 정답 = f5_relabel 강화 규칙) — 원문 설명:
BASE-14 실험 3 — PE 검사 직전 판단: A(기본) / B(새 정보 반영 재실행) / C(MedMap 시간 구조) / B+·C+(의사 가설, 가정 기반) / Wells·Geneva 부분 구현.

자료: local_protected/e3_events.parquet(DEV2, 정답 = 판독 결론 자동 추출 — 사람 검증 없음, UNCERTAIN 제외).
평가: 환자 단위 5겹 교차검증(OOF) — 내부 개발 평가. 모형 = 로지스틱 회귀(표준화, C=1.0, 고정) — A·B·C 같은 모형, 입력만 다름.
같은 경고량: 각 겹의 학습 자료 예측 상위 20% 가 되는 임계값을 그 겹 시험 자료에 적용(모든 방법 동일 20%).
C 의 구성 요소(제거 실험): 근거 상태(미시행/대기/정상/이상) · 기저 대비 변화 · 기존 질환 설명(기존 질환 × 이상 소견 상호작용).
복합질환 소집단: 이전 진단 COPD·심부전·암·CKD / 넷 다 없음 — 소집단별 AUROC·20% 경고 민감도, '없음' 대비 하락폭.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parents[1]
B14 = HERE.parent / "base14_eval"
OUT = HERE / "outputs" / "f5"
LABS = ["ddimer", "tropT", "ntprobnp", "creat", "wbc", "hgb", "lactate"]
HX = ["copd", "hf", "ckd", "cancer", "vte", "pneumonia"]
STATES = ["NOT_DONE", "PENDING", "NORMAL", "ABNORMAL", "RESULT"]
ALERT = 0.20
SEED = 20261204
SUBGROUPS = ["copd", "hf", "cancer", "ckd"]
VITS = ["hr", "rr", "spo2", "sbp", "temp"]
CCS = ["cc_chestpain", "cc_dyspnea", "cc_hemoptysis", "cc_leg", "cc_syncope", "cc_fever", "cc_cough"]
import sys as _sys
VER = _sys.argv[1] if len(_sys.argv) > 1 else "v1"   # v1 = 활력징후 없음 · v2 = ED 활력징후 추가(전체 사건) · v2ed = ED 활력징후 있는 사건만


def feats(df: pl.DataFrame, kind: str, drop: tuple = ()) -> np.ndarray:
    cols = []
    base = [df["age"].fill_null(60).to_numpy().astype(float), df["male"].fill_null(False).to_numpy().astype(float),
            df["recent_proc30"].to_numpy().astype(float)] + [df[f"hx_{h}"].to_numpy().astype(float) for h in HX]
    cols += base
    if kind in ("B", "C", "B+", "C+"):
        for k in LABS:
            v = df[f"{k}_val"].to_numpy().astype(float)
            miss = np.isnan(v)
            med = np.nanmedian(v) if (~miss).any() else 0.0
            cols.append(np.log1p(np.clip(v, 0, None)))
            if kind in ("B", "B+") or "state" in drop:
                cols.append(miss.astype(float))
        if "hr_last" in df.columns:                     # v2: 응급실 활력징후 최신값·주호소(B·C 공통)
            for s in VITS:
                v = df[f"{s}_last"].to_numpy().astype(float)
                miss = np.isnan(v)
                cols.append(v)
                cols.append(miss.astype(float))
            for c in CCS:
                cols.append(df[c].fill_null(False).to_numpy().astype(float))
    if kind in ("C", "C+") and "hr_last" in df.columns and "vtrend" not in drop:   # v2: 활력징후 시간 변화(C 전용)
        for s in VITS:
            last, first = df[f"{s}_last"].to_numpy().astype(float), df[f"{s}_first"].to_numpy().astype(float)
            ok = ~np.isnan(last) & ~np.isnan(first)
            cols.append(np.where(ok, last - first, 0.0))
        hmax, smin = df["hr_max"].to_numpy().astype(float), df["spo2_min"].to_numpy().astype(float)
        cols.append(np.where(np.isnan(hmax), 0.0, (hmax > 100).astype(float)))
        cols.append(np.where(np.isnan(smin), 0.0, (smin < 94).astype(float)))
        cols.append(np.log1p(df["hr_n"].fill_null(0).to_numpy().astype(float)))
    if kind in ("C", "C+"):
        for k in LABS:
            stt = df[f"{k}_state"].to_numpy()
            if "state" not in drop:
                for s in STATES:
                    cols.append((stt == s).astype(float))
            if "delta" not in drop:
                v = df[f"{k}_val"].to_numpy().astype(float)
                b = df[f"{k}_base"].to_numpy().astype(float)
                ok = ~np.isnan(v) & ~np.isnan(b)
                cols.append(np.where(ok, np.log1p(np.clip(v, 0, None)) - np.log1p(np.clip(b, 0, None)), 0.0))
                cols.append(ok.astype(float))
        if "explain" not in drop:
            ab = {k: (df[f"{k}_state"].to_numpy() == "ABNORMAL").astype(float) for k in LABS}
            hx = {h: df[f"hx_{h}"].to_numpy().astype(float) for h in HX}
            # 기존 질환이 설명할 수 있는 이상 소견(지침 지식): 심부전→NT-proBNP·트로포닌, CKD→트로포닌·크레아티닌·NT-proBNP, 암→D-dimer, COPD→WBC
            pairs = [("hf", "ntprobnp"), ("hf", "tropT"), ("ckd", "tropT"), ("ckd", "creat"), ("ckd", "ntprobnp"), ("cancer", "ddimer"), ("copd", "wbc")]
            for h, k in pairs:
                cols.append(hx[h] * ab[k])
            # 설명되지 않는 이상 소견 수(기존 질환이 설명하지 못하는 이상)
            expl = {k: np.zeros(len(df)) for k in LABS}
            for h, k in pairs:
                expl[k] = np.maximum(expl[k], hx[h])
            cols.append(sum(ab[k] * (1 - expl[k]) for k in LABS))
    if kind in ("B+", "C+"):
        cols.append(df["hyp_pe"].to_numpy().astype(float))
    return np.column_stack(cols)


def wells_partial(df):
    # 알 수 있는 항목만: 이전 VTE 1.5 · 암 1 · 최근 30일 시술(수술·고정 대리) 1.5. 모르는 항목(심박수·객혈·DVT 징후·'PE 가 가장 유력')은 0점 처리하지 않고 '미관측'으로 표시 — 점수는 순위용.
    s = 1.5 * df["hx_vte"].to_numpy() + 1.0 * df["hx_cancer"].to_numpy() + 1.5 * df["recent_proc30"].to_numpy()
    if "hr_last" in df.columns:   # v2: 심박수 >100 1.5 · 객혈(주호소) 1 · DVT 징후(주호소 다리 부종·통증 — 대리) 3
        hr = df["hr_last"].to_numpy().astype(float)
        s = s + 1.5 * np.where(np.isnan(hr), 0, hr > 100) + 1.0 * df["cc_hemoptysis"].fill_null(False).to_numpy() + 3.0 * df["cc_leg"].fill_null(False).to_numpy()
    return s


def geneva_partial(df):
    # 알 수 있는 항목: 나이 >65 1 · 이전 VTE 3 · 1개월 안 수술 2 · 활동성 암 2. 모르는 항목: 한쪽 다리 통증·객혈·심박수·다리 압통·부종.
    s = (df["age"].fill_null(0).to_numpy() > 65) * 1.0 + 3.0 * df["hx_vte"].to_numpy() + 2.0 * df["recent_proc30"].to_numpy() + 2.0 * df["hx_cancer"].to_numpy()
    if "hr_last" in df.columns:   # v2: 심박수 75–94 3 · ≥95 5 · 객혈 2 · 한쪽 다리 통증(주호소 대리) 3
        hr = df["hr_last"].to_numpy().astype(float)
        hr = np.where(np.isnan(hr), 0, hr)
        s = s + 3.0 * ((hr >= 75) & (hr < 95)) + 5.0 * (hr >= 95) + 2.0 * df["cc_hemoptysis"].fill_null(False).to_numpy() + 3.0 * df["cc_leg"].fill_null(False).to_numpy()
    return s


def folds(df):
    return np.array([int(hashlib.sha256(f"B14E3|{s}".encode()).hexdigest()[:8], 16) % 5 for s in df["subject_id"].to_list()])


def oof(df, kind, drop=()):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    y = (df["pe_label"] == "POS").to_numpy().astype(int)
    X = feats(df, kind, drop)
    f = folds(df)
    p = np.zeros(len(df))
    alert = np.zeros(len(df), bool)
    for k in range(5):
        tr, te = f != k, f == k
        from sklearn.impute import SimpleImputer
        imp = SimpleImputer(strategy="median", keep_empty_features=True).fit(X[tr])     # 겹 안 학습 자료로만 대치값 결정
        sc = StandardScaler().fit(imp.transform(X[tr]))
        m = LogisticRegression(C=1.0, max_iter=3000).fit(sc.transform(imp.transform(X[tr])), y[tr])
        p[te] = m.predict_proba(sc.transform(imp.transform(X[te])))[:, 1]
        th = np.quantile(m.predict_proba(sc.transform(imp.transform(X[tr])))[:, 1], 1 - ALERT)
        alert[te] = p[te] >= th
    return p, alert


def rule_oof(df, score):
    f = folds(df)
    alert = np.zeros(len(df), bool)
    rng = np.random.default_rng(SEED)
    jitter = rng.random(len(df)) * 1e-6       # 동점 처리(같은 점수 많음) — 순위 무작위화
    s = score + jitter
    for k in range(5):
        tr, te = f != k, f == k
        th = np.quantile(s[tr], 1 - ALERT)
        alert[te] = s[te] >= th
    return s, alert


def auroc(y, p):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else None


def auprc(y, p):
    from sklearn.metrics import average_precision_score
    return float(average_precision_score(y, p)) if y.sum() else None


def summarize(y, p, a, groups, B=1000):
    out = {"n": int(len(y)), "pos": int(y.sum()), "auroc": auroc(y, p), "auprc": auprc(y, p),
           "alert_rate": float(a.mean()), "sens": float(a[y == 1].mean()) if y.sum() else None,
           "ppv": float(y[a].mean()) if a.sum() else None, "spec": float((~a[y == 0]).mean())}
    return out


def cluster_boot(y, ps: dict, alerts: dict, sid, pairs, B=1000):
    """환자 군집 붓스트랩 — 방법 간 대응 차이(AUROC·민감도)."""
    rng = np.random.default_rng(SEED)
    uniq = np.unique(sid)
    idx_by = {s: np.where(sid == s)[0] for s in uniq}
    res = {f"{a} vs {b}": {"auroc": [], "sens": []} for a, b in pairs}
    for _ in range(B):
        pick = rng.choice(uniq, len(uniq), replace=True)
        ii = np.concatenate([idx_by[s] for s in pick])
        yy = y[ii]
        if not (0 < yy.sum() < len(yy)):
            continue
        for a, b in pairs:
            res[f"{a} vs {b}"]["auroc"].append(auroc(yy, ps[a][ii]) - auroc(yy, ps[b][ii]))
            pos = yy == 1
            res[f"{a} vs {b}"]["sens"].append(alerts[a][ii][pos].mean() - alerts[b][ii][pos].mean())
    out = {}
    for k, v in res.items():
        a, b = k.split(" vs ")
        out[k] = {m: {"diff": float((auroc(y, ps[a]) - auroc(y, ps[b])) if m == "auroc" else (alerts[a][y == 1].mean() - alerts[b][y == 1].mean())),
                      "ci95": [float(np.quantile(v[m], .025)), float(np.quantile(v[m], .975))]} for m in ("auroc", "sens")}
    return out


def main():
    df = pl.read_parquet(B14 / "local_protected" / ("e3_events.parquet" if VER == "v1" else "e3_events_v2.parquet"))
    lab = pl.read_parquet(HERE / "local_protected" / "f5_labels.parquet")       # 강화 규칙 정답
    df = df.drop("pe_label").join(lab, on="note_id", how="inner")
    if VER == "v2ed":
        df = df.filter(pl.col("hr_last").is_not_null())
    df = df.filter(pl.col("pe_label").is_in(["POS", "NEG"]))
    y = (df["pe_label"] == "POS").to_numpy().astype(int)
    sid = df["subject_id"].to_numpy()
    ps, al = {}, {}
    for k in ("A", "B", "C", "B+", "C+"):
        ps[k], al[k] = oof(df, k)
    for name, drop in (("C−상태", ("state",)), ("C−변화", ("delta",)), ("C−기존질환설명", ("explain",))) + ((("C−활력변화", ("vtrend",)),) if VER != "v1" else ()):
        ps[name], al[name] = oof(df, "C", drop)
    ps["Wells(부분)"], al["Wells(부분)"] = rule_oof(df, wells_partial(df))
    ps["Geneva(부분)"], al["Geneva(부분)"] = rule_oof(df, geneva_partial(df))
    res = {"version": VER, "data": "MIMIC-IV 3.1 DEV2 흉부 CTA 사건 — 내부 개발 평가(환자 단위 5겹 OOF). 정답 = 판독 결론 자동 추출(사람 검증 없음).",
           "alert_rate": ALERT, "methods": {}, "subgroups": {}}
    for k in ps:
        res["methods"][k] = summarize(y, ps[k], al[k], None)
    pairs = [("B", "A"), ("C", "B"), ("C+", "B+"), ("B+", "B"), ("C", "Wells(부분)"), ("C", "C−상태"), ("C", "C−변화"), ("C", "C−기존질환설명")] + ([("C", "C−활력변화")] if VER != "v1" else [])
    res["paired"] = cluster_boot(y, ps, al, sid, pairs)
    hx = {h: df[f"hx_{h}"].to_numpy() for h in SUBGROUPS}
    none = ~np.any(np.column_stack([hx[h] for h in SUBGROUPS]), axis=1)
    for g, mask in [(h, hx[h]) for h in SUBGROUPS] + [("없음", none)]:
        res["subgroups"][g] = {k: summarize(y[mask], ps[k][mask], al[k][mask], None) for k in ("A", "B", "C", "B+", "C+", "Wells(부분)", "Geneva(부분)")}
    for g in SUBGROUPS:
        res["subgroups"][g]["drop_vs_none"] = {k: {"auroc": (res["subgroups"][g][k]["auroc"] or np.nan) - (res["subgroups"]["없음"][k]["auroc"] or np.nan),
                                                   "sens": (res["subgroups"][g][k]["sens"] or np.nan) - (res["subgroups"]["없음"][k]["sens"] or np.nan)}
                                               for k in ("B", "C", "Wells(부분)")}
    res["wells_unobserved_items"] = ["심박수>100(활력 징후 로컬 없음)", "객혈", "DVT 임상 징후", "'PE 가 가장 유력'(의사 판단)"]
    res["geneva_unobserved_items"] = ["한쪽 다리 통증", "객혈", "심박수", "다리 압통·부종"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"score_f5_{VER}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for k, v in res["methods"].items():
        print(f"{k:14s} n {v['n']} pos {v['pos']} AUROC {v['auroc']:.3f} AUPRC {v['auprc']:.3f} sens@20% {v['sens']:.3f} ppv {v['ppv']:.3f}")
    for k, v in res["paired"].items():
        print("  ", k, {m: (round(x["diff"], 3), [round(c, 3) for c in x["ci95"]]) for m, x in v.items()})
    for g, v in res["subgroups"].items():
        print(g, {k: (v[k]["n"], v[k]["pos"], round(v[k]["auroc"], 3) if v[k]["auroc"] else None, round(v[k]["sens"], 3) if v[k]["sens"] is not None else None)
                  for k in ("B", "C", "Wells(부분)")})


if __name__ == "__main__":
    main()

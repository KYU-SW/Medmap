"""5차 개발 반복(개발 분할 교차검증만 — 평가 분할은 읽지 않음). 사용: python tools/train91.py cv | final
cv    → outputs/train91_cv.json : 후보별 같은 경고량 탐지(전체 예산·질환별 예산), AUROC, 겹별 값
final → outputs/train91_final.json : cv 에서 고른 1개만 평가 분할 1회(마지막에 한 번)
입력: feat90 + MedMap 판정 + 성별·내원 방식 + feat_extra90(응급실 진단 목록·응급실 투약·집 약 분류·나이·이전 입원)."""
import hashlib, json, sys
RADTEXT = {}
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
H90 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H90 / "tools"))
import same_budget90 as SB  # noqa: E402
import hybrid90 as HY  # noqa: E402

DZS = SB.DZS
GB = dict(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, l2_regularization=1.0, random_state=90)


def fold(sub):
    return int(hashlib.sha256(f"90|{sub}".encode()).hexdigest(), 16) % 5


def load():
    import polars as pl
    feats = [json.loads(l) for l in SB.FEAT.read_text().splitlines() if l.strip()]
    ex = {}
    for l in (H90 / "local_protected/feat_extra90.jsonl").read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            ex[str(r["stay_id"])] = r["x"]
    mm = {**HY.load_jsonl(HY.H87 / "local_protected/real87_dev90_dev_FULL_*.jsonl"), **HY.load_jsonl(HY.H87 / "local_protected/real87_ev2_eval_FULL_*.jsonl")}
    co = pl.read_parquet(HY.H87 / "local_protected/cohort87.parquet").select(["stay_id", "gender", "arrival_transport"])
    demo = {str(r["stay_id"]): r for r in co.iter_rows(named=True)}
    ok = lambda r: not r.get("error") and r["label"] and r["stay_id"] in mm and not mm[r["stay_id"]].get("error")  # noqa: E731
    dev = [r for r in feats if not r["eval"] and ok(r)]
    evl = [r for r in feats if r["eval"] and ok(r)]
    global RADTEXT
    RADTEXT = {}
    rt = H90 / "local_protected/radtext90.jsonl"
    if rt.exists():
        for l in rt.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                RADTEXT[str(r["stay_id"])] = r["text"]
    return dev, evl, mm, ex, demo


def make_extra(mm, ex, demo, use_new):
    def extra(r):
        m = mm[r["stay_id"]]
        d = demo.get(str(r["stay_id"]), {})
        lst = set((m.get("alts") or []) + (m.get("comorb") or []))
        out = {**HY.mm_feats(m), **{f"mmalt|{X}": 1.0 if X in lst else 0.0 for X in DZS},
               f"sex={d.get('gender')}": 1.0, f"arrival={d.get('arrival_transport')}": 1.0}
        if use_new:
            out.update(ex.get(str(r["stay_id"]), {}))
        return out
    return extra


def min_count_extra(rows, extra, k=20):
    """새 특징 중 개발 학습 쪽에서 k 체류 이상 나온 것만(1차와 같은 규칙)."""
    from collections import Counter
    c = Counter(key for r in rows for key in extra(r))
    keep = {key for key, n in c.items() if n >= k}
    return lambda r: {key: v for key, v in extra(r).items() if key in keep}


def y(rows):
    return np.array([1 if r["label"] == "NOT_AT_DISCHARGE" else 0 for r in rows])


def rank(p):
    return np.argsort(np.argsort(p)) / max(1, len(p) - 1)


def candidates(tr, te, mm, ex, demo):
    e_old = min_count_extra(tr, make_extra(mm, ex, demo, False))
    e_new = min_count_extra(tr, make_extra(mm, ex, demo, True))
    out = {}
    A, B = HY.matrix(tr, te, True, e_old)
    out["P2_lr_old"] = LogisticRegression(C=1.0, max_iter=3000).fit(A, y(tr)).predict_proba(B)[:, 1]
    out["P3_gb_old"] = HistGradientBoostingClassifier(**GB).fit(A, y(tr)).predict_proba(B)[:, 1]
    A, B = HY.matrix(tr, te, True, e_new)
    out["N2_lr_new"] = LogisticRegression(C=0.3, max_iter=3000).fit(A, y(tr)).predict_proba(B)[:, 1]
    out["N3_gb_new"] = HistGradientBoostingClassifier(**GB).fit(A, y(tr)).predict_proba(B)[:, 1]
    out["P4_ens_old"] = (rank(out["P2_lr_old"]) + rank(out["P3_gb_old"])) / 2
    out["N4_ens_new"] = (rank(out["N2_lr_new"]) + rank(out["N3_gb_new"])) / 2
    if RADTEXT:
        from sklearn.feature_extraction.text import TfidfVectorizer
        txt = lambda rows: [(RADTEXT.get(str(r["stay_id"]), "") + " " + r["ed_dz"]).lower() for r in rows]  # noqa: E731
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_features=20000, sublinear_tf=True)
        Xt, Xe = vec.fit_transform(txt(tr)), vec.transform(txt(te))
        out["T1_text_lr"] = LogisticRegression(C=1.0, max_iter=3000).fit(Xt, y(tr)).predict_proba(Xe)[:, 1]
        out["T2_text+gb_new"] = (rank(out["T1_text_lr"]) + rank(out["N3_gb_new"])) / 2
        out["T3_text+gb_new+lr_old"] = (rank(out["T1_text_lr"]) + rank(out["N3_gb_new"]) + rank(out["P2_lr_old"])) / 3
    return out


def detect(te, p, mm, per_disease):
    """같은 경고량: 전체 예산(MedMap 경고 수) 또는 질환별 예산(질환마다 MedMap 경고 수)."""
    if not per_disease:
        K = sum(SB.concern(mm[r["stay_id"]]) for r in te)
        a = HY.topk(te, p, K)
    else:
        a = {}
        for d in DZS:
            idx = [i for i, r in enumerate(te) if r["ed_dz"] == d]
            rows = [te[i] for i in idx]
            K = sum(SB.concern(mm[r["stay_id"]]) for r in rows)
            a.update(HY.topk(rows, np.array([p[i] for i in idx]), K))
    return a, sum(a[r["stay_id"]] for r in te if r["label"] == "NOT_AT_DISCHARGE")


def run_cv():
    dev, _, mm, ex, demo = load()
    res = {}
    for f in range(5):
        tr = [r for r in dev if fold(r["subject_id"]) != f]
        te = [r for r in dev if fold(r["subject_id"]) == f]
        sc = candidates(tr, te, mm, ex, demo)
        sc["MedMap_rule"] = np.array([1.0 if SB.concern(mm[r["stay_id"]]) else 0.0 for r in te])
        for m, p in sc.items():
            o = res.setdefault(m, {"pooled": [], "per_dz": [], "auroc": []})
            o["pooled"].append(detect(te, p, mm, False)[1])
            o["per_dz"].append(detect(te, p, mm, True)[1])
            o["auroc"].append(round(roc_auc_score(y(te), p), 3))
    n_not = sum(1 for r in dev if r["label"] == "NOT_AT_DISCHARGE")
    summ = {m: {"pooled_sum": sum(v["pooled"]), "per_dz_sum": sum(v["per_dz"]), "auroc_mean": round(sum(v["auroc"]) / 5, 3), **v} for m, v in res.items()}
    out = {"dev_n": len(dev), "dev_not": n_not, "dev_with_radtext": sum(1 for r in dev if RADTEXT.get(str(r["stay_id"]))), "candidates": summ}
    (H90 / "outputs/train91_cv.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("CV91_DONE")


def run_final(model, budget):
    dev, evl, mm, ex, demo = load()
    p = candidates(dev, evl, mm, ex, demo)[model]
    mm_alert = {r["stay_id"]: SB.concern(mm[r["stay_id"]]) for r in evl}
    a, det = detect(evl, p, mm, budget == "per_dz")
    nots = [r for r in evl if r["label"] == "NOT_AT_DISCHARGE"]
    conf = [r for r in evl if r["label"] == "CONFIRMED"]
    per = {d: {"n_not": sum(1 for r in nots if r["ed_dz"] == d), "medmap": sum(mm_alert[r["stay_id"]] for r in nots if r["ed_dz"] == d),
               "model": sum(a[r["stay_id"]] for r in nots if r["ed_dz"] == d)} for d in DZS}
    reason = sum(1 for r in evl if a[r["stay_id"]] and (SB.concern(mm[r["stay_id"]]) or (mm[r["stay_id"]].get("alts") or mm[r["stay_id"]].get("comorb"))))
    K = sum(a.values())
    out = {"model": model, "budget": budget, "eval_n": len(evl), "n_not": len(nots), "alerts": K,
           "medmap_detect": sum(mm_alert[r["stay_id"]] for r in nots), "model_detect": det,
           "model_unnecessary": sum(a[r["stay_id"]] for r in conf), "medmap_unnecessary": sum(mm_alert[r["stay_id"]] for r in conf),
           "auroc": round(roc_auc_score(y(evl), p), 3),
           "model_minus_medmap_95ci": HY.boot_rate_diff(nots, {r["stay_id"]: int(a[r["stay_id"]]) for r in nots}, {r["stay_id"]: int(mm_alert[r["stay_id"]]) for r in nots}),
           "per_disease": per, "alerts_with_medmap_reason": f"{reason}/{K}"}
    (H90 / "outputs/train91_final.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("FINAL91_DONE")


if __name__ == "__main__":
    if sys.argv[1] == "cv":
        run_cv()
    else:
        run_final(sys.argv[2], sys.argv[3])

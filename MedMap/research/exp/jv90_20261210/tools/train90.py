"""4차 MedMap 학습판(docs/PREREG_TRAIN90.md). 출력 outputs/train90.json(집계만), 모델은 local_protected/ 에만."""
import hashlib, json, pickle, sys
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


def fold(sub):
    return int(hashlib.sha256(f"90|{sub}".encode()).hexdigest(), 16) % 5


def main():
    import polars as pl
    feats = [json.loads(l) for l in SB.FEAT.read_text().splitlines() if l.strip()]
    mm = {**HY.load_jsonl(HY.H87 / "local_protected/real87_dev90_dev_FULL_*.jsonl"), **HY.load_jsonl(HY.H87 / "local_protected/real87_ev2_eval_FULL_*.jsonl")}
    co = pl.read_parquet(HY.H87 / "local_protected/cohort87.parquet").select(["stay_id", "gender", "arrival_transport"])
    demo = {r["stay_id"]: r for r in co.iter_rows(named=True)}
    ok = lambda r: not r.get("error") and r["label"] and r["stay_id"] in mm and not mm[r["stay_id"]].get("error")  # noqa: E731
    dev = [r for r in feats if not r["eval"] and ok(r)]
    evl = [r for r in feats if r["eval"] and ok(r)]

    def extra(r):
        m = mm[r["stay_id"]]
        d = demo.get(r["stay_id"], {})
        lst = set((m.get("alts") or []) + (m.get("comorb") or []))
        return {**HY.mm_feats(m), **{f"mmalt|{X}": 1.0 if X in lst else 0.0 for X in DZS},
                f"sex={d.get('gender')}": 1.0, f"arrival={d.get('arrival_transport')}": 1.0}

    y = lambda rows: np.array([1 if r["label"] == "NOT_AT_DISCHARGE" else 0 for r in rows])  # noqa: E731

    def scores(tr, te):
        out = {}
        Xd, Xe = HY.matrix(tr, te, True)
        out["M1"] = LogisticRegression(C=1.0, max_iter=2000).fit(Xd, y(tr)).predict_proba(Xe)[:, 1]
        Xd2, Xe2 = HY.matrix(tr, te, True, extra)
        out["M2"] = LogisticRegression(C=1.0, max_iter=2000).fit(Xd2, y(tr)).predict_proba(Xe2)[:, 1]
        gb = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, l2_regularization=1.0, random_state=90)
        out["M3"] = gb.fit(Xd2, y(tr)).predict_proba(Xe2)[:, 1]
        rk = lambda p: np.argsort(np.argsort(p)) / max(1, len(p) - 1)  # noqa: E731
        out["M4"] = (rk(out["M2"]) + rk(out["M3"])) / 2
        return out, gb

    rate = sum(SB.concern(mm[r["stay_id"]]) for r in dev) / len(dev)
    cv = {m: 0 for m in ("M1", "M2", "M3", "M4")}
    cv_fold = {m: [] for m in cv}
    cv_auc = {m: [] for m in cv}
    for f in range(5):
        tr = [r for r in dev if fold(r["subject_id"]) != f]
        te = [r for r in dev if fold(r["subject_id"]) == f]
        sc, _ = scores(tr, te)
        K = round(rate * len(te))
        for m, p in sc.items():
            a = HY.topk(te, p, K)
            d = sum(a[r["stay_id"]] for r in te if r["label"] == "NOT_AT_DISCHARGE")
            cv[m] += d
            cv_fold[m].append(d)
            cv_auc[m].append(round(roc_auc_score(y(te), p), 3))
    order = ["M1", "M2", "M3", "M4"]
    best = max(order, key=lambda m: (cv[m], -order.index(m)))
    # 개발 전체로 학습 → 평가 분할 1회
    sc, gb = scores(dev, evl)
    mm_alert = {r["stay_id"]: SB.concern(mm[r["stay_id"]]) for r in evl}
    K = sum(mm_alert.values())
    nots = [r for r in evl if r["label"] == "NOT_AT_DISCHARGE"]
    conf = [r for r in evl if r["label"] == "CONFIRMED"]
    al = {m: HY.topk(evl, sc[m], K) for m in ("M1", best)}
    det = lambda a, rows: sum(a[r["stay_id"]] for r in rows)  # noqa: E731
    as01 = lambda a: {r["stay_id"]: int(a[r["stay_id"]]) for r in nots}  # noqa: E731
    per = {}
    for d in DZS:
        nd = [r for r in nots if r["ed_dz"] == d]
        per[d] = {"n_not": len(nd), "medmap": det(mm_alert, nd), "M1": det(al["M1"], nd), "best": det(al[best], nd)}
    reason = sum(1 for r in evl if al[best][r["stay_id"]] and (SB.concern(mm[r["stay_id"]]) or (mm[r["stay_id"]].get("alts") or mm[r["stay_id"]].get("comorb"))))
    out = {"protocol": "docs/PREREG_TRAIN90.md", "dev_n": len(dev), "eval_n": len(evl), "cv_detect_at_medmap_rate": cv, "cv_per_fold": cv_fold,
           "cv_auroc_per_fold": cv_auc, "selected": best,
           "eval": {"budget_K": K, "n_not": len(nots), "n_conf": len(conf),
                    "medmap": {"detect": det(mm_alert, nots), "unnecessary": det(mm_alert, conf)},
                    "M1": {"detect": det(al["M1"], nots), "unnecessary": det(al["M1"], conf), "auroc": round(roc_auc_score(y(evl), sc["M1"]), 3)},
                    "selected": {"model": best, "detect": det(al[best], nots), "unnecessary": det(al[best], conf), "auroc": round(roc_auc_score(y(evl), sc[best]), 3)},
                    "selected_minus_medmap_95ci": HY.boot_rate_diff(nots, as01(al[best]), as01(mm_alert)),
                    "selected_minus_M1_95ci": HY.boot_rate_diff(nots, as01(al[best]), as01(al["M1"])),
                    "per_disease": per, "selected_alerts_with_medmap_reason": f"{reason}/{K}"}}
    (H90 / "outputs/train90.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (H90 / "local_protected/model90_M3.pkl").write_bytes(pickle.dumps(gb))
    print("TRAIN_DONE")


if __name__ == "__main__":
    main()

"""3차 개발 분할 교차검증(docs/PREREG_CV90.md). 출력 outputs/cv90.json(집계만)."""
import hashlib, json, sys
from pathlib import Path
import numpy as np
H90 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H90 / "tools"))
import same_budget90 as SB  # noqa: E402
import hybrid90 as HY  # noqa: E402

DZS = SB.DZS


def fold(sub):
    return int(hashlib.sha256(f"90|{sub}".encode()).hexdigest(), 16) % 5


def main():
    feats = [json.loads(l) for l in SB.FEAT.read_text().splitlines() if l.strip()]
    mm = HY.load_jsonl(HY.H87 / "local_protected/real87_dev90_dev_FULL_*.jsonl")
    fdz = HY.final_dz_map()
    dev = [r for r in feats if not r["eval"] and not r.get("error") and r["label"] and r["stay_id"] in mm and not mm[r["stay_id"]].get("error")]
    mlist = {r["stay_id"]: set((mm[r["stay_id"]].get("alts") or []) + (mm[r["stay_id"]].get("comorb") or [])) for r in dev}
    variants = {"A0": None, "A1": lambda r: {f"mmalt|{X}": 1.0 if X in mlist[r["stay_id"]] else 0.0 for X in DZS},
                "A2": lambda r: {**HY.mm_feats(mm[r["stay_id"]]), **{f"mmalt|{X}": 1.0 if X in mlist[r["stay_id"]] else 0.0 for X in DZS}}}
    succ = {v: {} for v in variants}
    reason = {"alerts": 0, "with_reason": 0}
    mm_alert_rate = sum(SB.concern(mm[r["stay_id"]]) for r in dev) / len(dev)
    need_all = []
    for f in range(5):
        tr = [r for r in dev if fold(r["subject_id"]) != f]
        te = [r for r in dev if fold(r["subject_id"]) == f]
        K = round(mm_alert_rate * len(te))
        Xd, Xe = HY.matrix(tr, te, True)
        yd = np.array([1 if r["label"] == "NOT_AT_DISCHARGE" else 0 for r in tr])
        alert = HY.topk(te, HY.fit_pred(Xd, yd, Xe), K)
        for r in te:
            if alert[r["stay_id"]]:
                reason["alerts"] += 1
                reason["with_reason"] += int(SB.concern(mm[r["stay_id"]]) or bool(mlist[r["stay_id"]]))
        need = [r for r in te if r["label"] == "NOT_AT_DISCHARGE" and set(fdz.get(r["stay_id"], [])) & (set(DZS) - {r["ed_dz"]})]
        need_all += need
        for v, extra in variants.items():
            pX = {}
            for X in DZS:
                dX, eX = [r for r in tr if r["ed_dz"] != X], [r for r in te if r["ed_dz"] != X]
                A, B = HY.matrix(dX, eX, True, extra)
                y = np.array([1 if X in fdz.get(r["stay_id"], []) else 0 for r in dX])
                for r, p in zip(eX, HY.fit_pred(A, y, B)):
                    pX.setdefault(r["stay_id"], {})[X] = float(p)
            for r in need:
                top = max(pX[r["stay_id"]].items(), key=lambda kv: kv[1])[0]
                succ[v][r["stay_id"]] = int(alert[r["stay_id"]] and top in fdz[r["stay_id"]])
    per_fold = {v: [sum(succ[v][r["stay_id"]] for r in need_all if fold(r["subject_id"]) == f) for f in range(5)] for v in variants}
    out = {"protocol": "docs/PREREG_CV90.md", "dev_n": len(dev), "n_need": len(need_all), "medmap_alert_rate": round(mm_alert_rate, 3),
           "success": {v: sum(s.values()) for v, s in succ.items()}, "per_fold": per_fold,
           "A1_minus_A0_95ci": HY.boot_rate_diff(need_all, succ["A1"], succ["A0"]), "A2_minus_A0_95ci": HY.boot_rate_diff(need_all, succ["A2"], succ["A0"]),
           "folds_improved": {v: sum(1 for f in range(5) if per_fold[v][f] > per_fold["A0"][f]) for v in ("A1", "A2")},
           "folds_worse": {v: sum(1 for f in range(5) if per_fold[v][f] < per_fold["A0"][f]) for v in ("A1", "A2")},
           "reason_coverage_of_model_alerts": reason}
    (H90 / "outputs/cv90.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("CV_DONE")


if __name__ == "__main__":
    main()

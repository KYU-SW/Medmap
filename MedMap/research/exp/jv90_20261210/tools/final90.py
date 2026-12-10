"""봉인 TEST 최종 1회 평가(docs/PREREG_TEST90.md). 출력 outputs/final90_test.json(집계만). 화면 = 완료 표시만."""
import glob, json, random, sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
H90 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H90 / "tools"))
import same_budget90 as SB  # noqa: E402
import hybrid90 as HY  # noqa: E402
import train91 as T  # noqa: E402
import judge92 as JG  # noqa: E402
import voi93 as VO  # noqa: E402

LP2 = H90 / "local_protected/sealedT90/local_protected"
DZS = SB.DZS


def load_test():
    feats = [json.loads(l) for l in (LP2 / "feat90.jsonl").read_text().splitlines() if l.strip()]
    mm = {}
    for f in sorted(glob.glob(str(LP2 / "real87_t90_eval_FULL_*.jsonl"))):
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                mm[r["stay_id"]] = r
    ex = {}
    for l in (LP2 / "feat_extra90.jsonl").read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            ex[str(r["stay_id"])] = r["x"]
    co = pl.read_parquet(LP2 / "cohort87.parquet")
    demo = {str(r["stay_id"]): r for r in co.select(["stay_id", "gender", "arrival_transport"]).iter_rows(named=True)}
    fdz = {r["stay_id"]: list(r["final_dz"] or []) for r in co.select(["stay_id", "final_dz"]).iter_rows(named=True)}
    n_all = len(feats)
    test = [r for r in feats if not r.get("error") and r["label"] and r["stay_id"] in mm and not mm[r["stay_id"]].get("error")]
    return test, mm, ex, demo, fdz, n_all, co


def later_results(rows, co):
    from real87.extract_labs87 import ITEMS
    out_t = {str(r["stay_id"]): (str(r["subject_id"]), r["outtime"]) for r in co.select(["stay_id", "subject_id", "outtime"]).iter_rows(named=True)}
    want = {i for i, n in ITEMS.items() if n in VO.NAME2CODE}
    lb = pl.read_parquet(LP2 / "labs87.parquet").filter(pl.col("itemid").is_in(list(want)))
    lb = lb.with_columns([pl.col("subject_id").cast(pl.Utf8), pl.col("charttime").cast(pl.Utf8).str.to_datetime(strict=False),
                          pl.col("valuenum").cast(pl.Float64, strict=False)]).filter(pl.col("valuenum").is_not_null()).sort("charttime")
    by = defaultdict(list)
    for r in lb.iter_rows(named=True):
        by[r["subject_id"]].append(r)
    res = {}
    for r in rows:
        subj, ot = out_t[str(r["stay_id"])]
        ot = ot if isinstance(ot, datetime) else datetime.fromisoformat(str(ot).replace("T", " "))
        got = {}
        for x in by.get(subj, []):
            if ot < x["charttime"] <= ot + timedelta(hours=48):
                got.setdefault(VO.NAME2CODE[ITEMS[int(x["itemid"])]], x["valuenum"])
        res[str(r["stay_id"])] = got
    return res


def main():
    dev, _, mm_dev, ex_dev, demo_dev = T.load()
    test, mm_t, ex_t, demo_t, fdz_t, n_all, co = load_test()
    mm, ex, demo = {**mm_dev, **mm_t}, {**ex_dev, **ex_t}, {**demo_dev, **demo_t}
    fdz = {**HY.final_dz_map(), **fdz_t}
    yd, yt = T.y(dev), T.y(test)
    # J1 (Vec = HY.matrix 와 같은 규칙, 정보가치 계산에도 같은 모델)
    e1 = T.min_count_extra(dev, T.make_extra(mm, ex, demo, True))
    V = VO.Vec(dev, e1)
    j1 = HistGradientBoostingClassifier(**T.GB).fit(np.array([V(r) for r in dev]), yd)
    s = {"J1": j1.predict_proba(np.array([V(r) for r in test]))[:, 1]}
    e0 = T.min_count_extra(dev, JG.patient_only(ex, demo))
    A, B = HY.matrix(dev, test, False, e0)
    s["J0b"] = HistGradientBoostingClassifier(**T.GB).fit(A, yd).predict_proba(B)[:, 1]
    pX = {X: HistGradientBoostingClassifier(**T.GB).fit(A, np.array([1 if X in fdz.get(r["stay_id"], []) else 0 for r in dev])).predict_proba(B)[:, 1] for X in DZS}
    s["J0s"] = np.array([1 - pX[r["ed_dz"]][i] for i, r in enumerate(test)])
    s["R"] = np.array([1.0 if SB.concern(mm[r["stay_id"]]) else 0.0 for r in test])
    K = int(s["R"].sum())
    nots = [r for r in test if r["label"] == "NOT_AT_DISCHARGE"]
    conf = [r for r in test if r["label"] == "CONFIRMED"]
    al = {k: HY.topk(test, p, K) for k, p in s.items()}
    as01 = lambda a: {r["stay_id"]: int(a[r["stay_id"]]) for r in nots}  # noqa: E731
    step1 = {}
    for k, a in al.items():
        d = sum(a[r["stay_id"]] for r in nots)
        step1[k] = {"detect": d, "detect_rate": round(d / len(nots), 3), "unnecessary": sum(a[r["stay_id"]] for r in conf),
                    "ppv": round(d / max(1, K), 3), "auroc": round(roc_auc_score(yt, s[k]), 3),
                    "per_disease": {dz: [sum(a[r["stay_id"]] for r in nots if r["ed_dz"] == dz), sum(1 for r in nots if r["ed_dz"] == dz)] for dz in DZS}}
    step1["J1_minus_R_95ci"] = HY.boot_rate_diff(nots, as01(al["J1"]), as01(al["R"]))
    step1["J1_minus_J0s_95ci"] = HY.boot_rate_diff(nots, as01(al["J1"]), as01(al["J0s"]))
    step1["J1_minus_J0b_95ci"] = HY.boot_rate_diff(nots, as01(al["J1"]), as01(al["J0b"]))
    # 대안 질환
    idx = {r["stay_id"]: i for i, r in enumerate(test)}
    need = [r for r in nots if set(fdz.get(r["stay_id"], [])) & (set(DZS) - {r["ed_dz"]})]
    top_alt = lambda r: max((X for X in DZS if X != r["ed_dz"]), key=lambda X: pX[X][idx[r["stay_id"]]])  # noqa: E731
    mm_alt = lambda r: set((mm[r["stay_id"]].get("alts") or []) + (mm[r["stay_id"]].get("comorb") or []))  # noqa: E731
    sj = {r["stay_id"]: int(al["J1"][r["stay_id"]] and top_alt(r) in fdz[r["stay_id"]]) for r in need}
    sr = {r["stay_id"]: int(al["R"][r["stay_id"]] and bool(mm_alt(r) & set(fdz[r["stay_id"]]))) for r in need}
    step2 = {"n_need": len(need), "J1_alert_J0s_alt": sum(sj.values()), "R_alert_medmap_list": sum(sr.values()),
             "diff_95ci": HY.boot_rate_diff(need, sj, sr)}
    # 확인 검사(정보가치)
    later = later_results(test, co)
    rng = random.Random(93)
    qs = {(d, c): np.percentile([r["f"][f"{c}|last"] for r in dev if r["ed_dz"] == d and f"{c}|last" in r["f"]] or [np.nan], [10, 30, 50, 70, 90]) for d in DZS for c in VO.CAND}
    common = sorted(VO.CAND, key=lambda c: -sum(1 for r in dev if f"{c}|last" in r["f"]))
    st = {k: {"n": 0, "toward": 0, "brier_gain": 0.0} for k in ("VOI", "RANDOM", "COMMON")}
    rec = defaultdict(int)
    for r in test:
        missing = [c for c in VO.CAND if f"{c}|last" not in r["f"] and not np.isnan(qs[(r["ed_dz"], c)]).any()]
        if not missing:
            continue
        p0 = j1.predict_proba(V(r)[None])[0, 1]
        voi = {c: float(np.mean([abs(j1.predict_proba(V(r, VO.with_test(r["f"], c, v))[None])[0, 1] - p0) for v in qs[(r["ed_dz"], c)]])) for c in missing}
        pick = {"VOI": max(missing, key=lambda c: voi[c]), "RANDOM": rng.choice(missing), "COMMON": next(c for c in common if c in missing)}
        rec[pick["VOI"]] += 1
        yv = 1 if r["label"] == "NOT_AT_DISCHARGE" else 0
        for k, c in pick.items():
            v = later.get(str(r["stay_id"]), {}).get(c)
            if v is None:
                continue
            p1 = j1.predict_proba(V(r, VO.with_test(r["f"], c, v))[None])[0, 1]
            st[k]["n"] += 1
            st[k]["toward"] += int((p1 > p0) if yv else (p1 < p0))
            st[k]["brier_gain"] += (p0 - yv) ** 2 - (p1 - yv) ** 2
    for v in st.values():
        v["toward_rate"] = round(v["toward"] / v["n"], 3) if v["n"] else None
        v["brier_gain"] = round(v["brier_gain"], 3)
    reason = sum(1 for r in test if al["J1"][r["stay_id"]] and (SB.concern(mm[r["stay_id"]]) or mm_alt(r)))
    out = {"protocol": "docs/PREREG_TEST90.md", "unseal": "docs/UNSEAL_TEST_90.md", "test_stays_all": n_all, "test_labeled": len(test),
           "test_patients": len({r["subject_id"] for r in test}), "n_not": len(nots), "n_conf": len(conf), "budget_K": K,
           "step1": step1, "step2_alt": step2, "step3_voi": {"recommended": dict(rec), "validation": st},
           "J1_alerts_with_medmap_reason": f"{reason}/{K}"}
    (H90 / "outputs/final90_test.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("FINAL90_DONE")


if __name__ == "__main__":
    sys.path.insert(0, str(HY.H87))
    main()

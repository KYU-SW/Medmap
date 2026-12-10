"""90회차 같은 경고량 비교(docs/PREREG_SAME_BUDGET90.md).
사용: python tools/same_budget90.py featurize   → local_protected/feat90.jsonl (체류별 특징, 세션 출력 금지)
      python tools/same_budget90.py score       → outputs/same_budget90.json (집계 숫자만)
화면 출력 = 진행·집계 숫자만."""
import glob, json, os, random, sys, time
from collections import defaultdict
from pathlib import Path

for _k, _v in (("MEDMAP_SPEECH_NLU", "0"),):
    os.environ.setdefault(_k, _v)
H90 = Path(__file__).resolve().parents[1]
H87 = H90.parent / "jv87_20261209"
LP90 = H90 / "local_protected"
FEAT = LP90 / "feat90.jsonl"
STR_FIELDS = ("value", "polarity", "result_state", "lab_flag", "dx_status", "test_status")
DZS = ["MM:PNEUMONIA", "MM:HEART_FAILURE", "MM:MYOCARDIAL_INFARCTION", "MM:COPD_EXACERBATION", "MM:PE"]


def code_of(o):
    return o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("vital") or o.get("disease_code") or "?"


def featurize_case(case):
    num, cat = defaultdict(list), set()
    v2 = {}
    for o in case["observations"]:
        c = code_of(o)
        cat.add(f"{c}|present")
        v = o.get("value")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            num[c].append(float(v))
        if isinstance(o.get("value2"), (int, float)):
            v2[c] = float(o["value2"])
        for fld in STR_FIELDS:
            x = o.get(fld)
            if isinstance(x, str) and x:
                cat.add(f"{c}|{fld}={x}")
    f = {}
    for c, xs in num.items():
        f[f"{c}|last"], f[f"{c}|max"], f[f"{c}|min"] = xs[-1], max(xs), min(xs)
    for c, x in v2.items():
        f[f"{c}|v2_last"] = x
    for k in cat:
        f[k] = 1.0
    codes = sorted({code_of(o) for o in case["observations"]})
    return f, codes


def label(r):
    if r.get("hadm_id") is None or not r.get("n_dx_rows"):
        return None
    return "CONFIRMED" if r["ed_dz"] in (r.get("final_dz") or []) else "NOT_AT_DISCHARGE"


def featurize():
    sys.path.insert(0, str(H87))
    import polars as pl
    from real87 import build_cases87 as B
    t0 = time.time()
    S = B.Store()
    print(f"store {time.time()-t0:.0f}s", flush=True)
    co = S.co.sort("stay_id")
    done = set()
    if FEAT.exists():
        done = {json.loads(l)["stay_id"] for l in FEAT.read_text().splitlines() if l.strip()}
    n = err = 0
    with FEAT.open("a") as fo:
        for i, r in enumerate(co.iter_rows(named=True)):
            if r["stay_id"] in done:
                continue
            rec = {"stay_id": r["stay_id"], "subject_id": r["subject_id"], "ed_dz": r["ed_dz"], "eval": bool(r["eval87"]), "label": label(r)}
            try:
                case, _ = B.build(S, r, "FULL")
                rec["f"], rec["codes"] = featurize_case(case)
            except Exception as e:  # noqa: BLE001
                rec["error"] = type(e).__name__
                err += 1
            fo.write(json.dumps(rec, default=str) + "\n")
            n += 1
            if n % 500 == 0:
                print(f"{n} err {err} {time.time()-t0:.0f}s", flush=True)
    print(f"FEATURIZE_DONE {n} err {err} {time.time()-t0:.0f}s", flush=True)


def concern(r):
    return (r.get("stage") in {"INSUFFICIENT", "CONTRADICTED", "SUFFICIENT_WITH_CONFLICT"}) or bool(r.get("refuting")) or r.get("criteria_state") == "NOT_MET"


def score():
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    feats = [json.loads(l) for l in FEAT.read_text().splitlines() if l.strip()]
    mm = {}
    for f in sorted(glob.glob(str(H87 / "local_protected/real87_ev2_eval_FULL_*.jsonl"))):
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                mm[r["stay_id"]] = r
    out = {"protocol": "docs/PREREG_SAME_BUDGET90.md", "n_feat_rows": len(feats), "feat_errors": sum(1 for r in feats if r.get("error"))}
    # 입력 일치 점검(평가 분할)
    ev = [r for r in feats if r["eval"] and not r.get("error")]
    out["eval_input_code_mismatch"] = sum(1 for r in ev if r["stay_id"] in mm and sorted(mm[r["stay_id"]].get("input_codes") or []) != r["codes"])
    out["eval_rows_missing_in_mm"] = sum(1 for r in ev if r["stay_id"] not in mm)
    dev = [r for r in feats if not r["eval"] and not r.get("error") and r["label"]]
    evl = [r for r in ev if r["label"] and r["stay_id"] in mm and not mm[r["stay_id"]].get("error")]
    # 87회차 라벨과 같은지
    def label87(r):
        if not r.get("admitted") or not r.get("n_dx_rows"):
            return None
        return "CONFIRMED" if r["ed_dz"] in (r.get("final_dz") or []) else "NOT_AT_DISCHARGE"
    out["eval_label_mismatch_vs_87"] = sum(1 for r in ev if r["stay_id"] in mm and label87(mm[r["stay_id"]]) != r["label"])

    def build_matrix(rows_dev, rows_ev, add_dz):
        cnt = defaultdict(int)
        for r in rows_dev:
            for k in r["f"]:
                cnt[k] += 1
        keys = sorted(k for k, c in cnt.items() if c >= 20)
        numk = [k for k in keys if k.endswith(("|last", "|max", "|min", "|v2_last"))]
        med = {k: float(np.median([r["f"][k] for r in rows_dev if k in r["f"]])) for k in numk}

        def vec(r):
            x = []
            for k in keys:
                if k in med:
                    x += [r["f"].get(k, med[k]), 0.0 if k in r["f"] else 1.0]
                else:
                    x.append(r["f"].get(k, 0.0))
            if add_dz:
                x += [1.0 if r["ed_dz"] == d else 0.0 for d in DZS]
            return x
        Xd, Xe = np.array([vec(r) for r in rows_dev]), np.array([vec(r) for r in rows_ev])
        mu, sd = Xd.mean(0), Xd.std(0)
        sd[sd == 0] = 1.0
        return (Xd - mu) / sd, (Xe - mu) / sd, len(keys)

    def fit_predict(rows_dev, rows_ev, add_dz):
        Xd, Xe, nk = build_matrix(rows_dev, rows_ev, add_dz)
        yd = np.array([1 if r["label"] == "NOT_AT_DISCHARGE" else 0 for r in rows_dev])
        m = LogisticRegression(C=1.0, max_iter=2000).fit(Xd, yd)
        return m.predict_proba(Xe)[:, 1], nk, int(yd.sum()), len(yd)

    def topk(rows, p, k):
        order = sorted(range(len(rows)), key=lambda i: (-p[i], rows[i]["stay_id"]))
        sel = set(order[:k])
        return {rows[i]["stay_id"]: (i in sel) for i in range(len(rows))}

    def rates(rows, alert):
        nots = [r for r in rows if r["label"] == "NOT_AT_DISCHARGE"]
        conf = [r for r in rows if r["label"] == "CONFIRMED"]
        return {"n_not": len(nots), "n_conf": len(conf), "alerts": sum(alert[r["stay_id"]] for r in rows),
                "detect": sum(alert[r["stay_id"]] for r in nots), "unnecessary": sum(alert[r["stay_id"]] for r in conf),
                "detect_rate": round(sum(alert[r["stay_id"]] for r in nots) / len(nots), 3) if nots else None,
                "unnecessary_rate": round(sum(alert[r["stay_id"]] for r in conf) / len(conf), 3) if conf else None}

    def boot(rows, a1, a2, n=2000, seed=90):
        by = defaultdict(list)
        for r in rows:
            by[r["subject_id"]].append(r)
        subs = list(by)
        rng = random.Random(seed)
        ds = []
        for _ in range(n):
            s = [r for x in (rng.choice(subs) for _ in subs) for r in by[x] if r["label"] == "NOT_AT_DISCHARGE"]
            if s:
                ds.append((sum(a1[r["stay_id"]] for r in s) - sum(a2[r["stay_id"]] for r in s)) / len(s))
        ds.sort()
        return [round(ds[int(0.025 * len(ds))], 3), round(ds[int(0.975 * len(ds)) - 1], 3)] if ds else None

    mm_alert = {r["stay_id"]: concern(mm[r["stay_id"]]) for r in evl}
    lr_alert, per = {}, {}
    for d in DZS:
        rd, re_ = [r for r in dev if r["ed_dz"] == d], [r for r in evl if r["ed_dz"] == d]
        p, nk, npos, ndev = fit_predict(rd, re_, False)
        k = sum(mm_alert[r["stay_id"]] for r in re_)
        a = topk(re_, p, k)
        lr_alert.update(a)
        n_not = sum(1 for r in re_ if r["label"] == "NOT_AT_DISCHARGE")
        per[d] = {"dev_n": ndev, "dev_not": npos, "n_features": nk, "budget_k": k, "eval_n": len(re_),
                  "medmap": rates(re_, mm_alert), "lr": rates(re_, a),
                  "random_expected_detect_rate": round(k / len(re_), 3) if re_ else None,
                  "diff_detect_medmap_minus_lr_95ci": boot(re_, mm_alert, a),
                  "lr_curve": {f"{q}%": rates(re_, topk(re_, p, round(len(re_) * q / 100)))["detect_rate"] for q in (10, 20, 30, 40, 50, 60, 70, 80, 90)}}
    out["per_disease"] = per
    out["all_stratified_budget"] = {"medmap": rates(evl, mm_alert), "lr": rates(evl, lr_alert),
                                    "diff_detect_medmap_minus_lr_95ci": boot(evl, mm_alert, lr_alert)}
    # 예산 하나: 통합 LR · 질환 종류만 규칙
    K = sum(mm_alert.values())
    p, nk, _, _ = fit_predict(dev, evl, True)
    pooled = topk(evl, p, K)
    dev_rate = {d: (sum(1 for r in dev if r["ed_dz"] == d and r["label"] == "NOT_AT_DISCHARGE") / max(1, sum(1 for r in dev if r["ed_dz"] == d))) for d in DZS}
    # 질환 종류만: 높은 순으로 채움, 경계 질환은 기대값(분수)
    rem, exp_det, exp_unn, order = K, 0.0, 0.0, sorted(DZS, key=lambda d: -dev_rate[d])
    for d in order:
        rows = [r for r in evl if r["ed_dz"] == d]
        take = min(rem, len(rows))
        frac = take / len(rows) if rows else 0
        exp_det += frac * sum(1 for r in rows if r["label"] == "NOT_AT_DISCHARGE")
        exp_unn += frac * sum(1 for r in rows if r["label"] == "CONFIRMED")
        rem -= take
    n_not = sum(1 for r in evl if r["label"] == "NOT_AT_DISCHARGE")
    n_conf = len(evl) - n_not
    out["all_single_budget"] = {"budget_K": K, "medmap": rates(evl, mm_alert), "lr_pooled": rates(evl, pooled),
                                "diff_detect_medmap_minus_lr_pooled_95ci": boot(evl, mm_alert, pooled),
                                "disease_only_rule": {"order_by_dev_not_rate": {d: round(dev_rate[d], 3) for d in order},
                                                      "expected_detect_rate": round(exp_det / n_not, 3), "expected_unnecessary_rate": round(exp_unn / n_conf, 3)},
                                "random_expected_detect_rate": round(K / len(evl), 3)}
    (H90 / "outputs").mkdir(exist_ok=True)
    (H90 / "outputs/same_budget90.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("SCORE_DONE")


if __name__ == "__main__":
    {"featurize": featurize, "score": score}[sys.argv[1]]()

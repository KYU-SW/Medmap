"""90회차 2차(docs/PREREG_HYBRID90.md).
사용: python tools/hybrid90.py alt      → H2 대안 질환 제시(평가 분할 MedMap 기존 출력 + 개발 분할 특징)
      python tools/hybrid90.py hybrid   → H1 결합(개발 분할 MedMap 출력 real87_dev90_dev_FULL_*.jsonl 필요)
출력: outputs/hybrid90_<mode>.json (집계 숫자만). 화면 = 완료 표시만."""
import glob, json, random, sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

H90 = Path(__file__).resolve().parents[1]
H87 = H90.parent / "jv87_20261209"
sys.path.insert(0, str(H90 / "tools"))
import same_budget90 as SB  # noqa: E402

DZS = SB.DZS
STAGES = ["SUFFICIENT", "INSUFFICIENT", "CONTRADICTED", "SUFFICIENT_WITH_CONFLICT", "UNDETERMINABLE"]
CRIT = ["MET", "NOT_MET", "UNDETERMINED"]


def load_jsonl(pat):
    rs = {}
    for f in sorted(glob.glob(str(pat))):
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                rs[r["stay_id"]] = r
    return rs


def final_dz_map():
    import polars as pl
    co = pl.read_parquet(H87 / "local_protected/cohort87.parquet").select(["stay_id", "final_dz"])
    return {r["stay_id"]: list(r["final_dz"] or []) for r in co.iter_rows(named=True)}


def mm_feats(r):
    f = {}
    if r is None or r.get("error"):
        return {"mm|missing": 1.0}
    for s in STAGES:
        f[f"mm|stage={s}"] = 1.0 if r.get("stage") == s else 0.0
    for c in CRIT:
        f[f"mm|crit={c}"] = 1.0 if r.get("criteria_state") == c else 0.0
    f["mm|refuting"] = 1.0 if r.get("refuting") else 0.0
    f["mm|concern"] = 1.0 if SB.concern(r) else 0.0
    f["mm|n_alts"] = float(len(r.get("alts") or []))
    f["mm|n_comorb"] = float(len(r.get("comorb") or []))
    f["mm|n_questions"] = float(r.get("n_questions") or 0)
    f["mm|n_tests"] = float(r.get("n_tests") or 0)
    return f


def matrix(rows_dev, rows_ev, add_dz, extra=None):
    """same_budget90 와 같은 규칙(20 체류 이상·중앙값 대치+결측 표시·표준화). extra(r) → dict 는 항상 포함."""
    cnt = defaultdict(int)
    for r in rows_dev:
        for k in r["f"]:
            cnt[k] += 1
    keys = sorted(k for k, c in cnt.items() if c >= 20)
    numk = {k for k in keys if k.endswith(("|last", "|max", "|min", "|v2_last"))}
    med = {k: float(np.median([r["f"][k] for r in rows_dev if k in r["f"]])) for k in numk}
    ekeys = sorted({k for r in rows_dev for k in extra(r)}) if extra else []

    def vec(r):
        x = []
        for k in keys:
            if k in med:
                x += [r["f"].get(k, med[k]), 0.0 if k in r["f"] else 1.0]
            else:
                x.append(r["f"].get(k, 0.0))
        if extra:
            e = extra(r)
            x += [e.get(k, 0.0) for k in ekeys]
        if add_dz:
            x += [1.0 if r["ed_dz"] == d else 0.0 for d in DZS]
        return x
    Xd, Xe = np.array([vec(r) for r in rows_dev]), np.array([vec(r) for r in rows_ev])
    mu, sd = Xd.mean(0), Xd.std(0)
    sd[sd == 0] = 1.0
    return (Xd - mu) / sd, (Xe - mu) / sd


def fit_pred(Xd, yd, Xe):
    if len(set(yd)) < 2:
        return np.zeros(len(Xe))
    return LogisticRegression(C=1.0, max_iter=2000).fit(Xd, yd).predict_proba(Xe)[:, 1]


def topk(rows, p, k):
    order = sorted(range(len(rows)), key=lambda i: (-p[i], rows[i]["stay_id"]))
    sel = set(order[:k])
    return {rows[i]["stay_id"]: (i in sel) for i in range(len(rows))}


def boot_rate_diff(rows, s1, s2, n=2000, seed=90):
    """rows 의 subject 단위 재표집, mean(s1)−mean(s2) 95% 구간. s1/s2: stay_id → 0/1."""
    by = defaultdict(list)
    for r in rows:
        by[r["subject_id"]].append(r)
    subs = list(by)
    rng = random.Random(seed)
    ds = []
    for _ in range(n):
        s = [r for x in (rng.choice(subs) for _ in subs) for r in by[x]]
        if s:
            ds.append((sum(s1[r["stay_id"]] for r in s) - sum(s2[r["stay_id"]] for r in s)) / len(s))
    ds.sort()
    return [round(ds[int(0.025 * len(ds))], 3), round(ds[int(0.975 * len(ds)) - 1], 3)] if ds else None


def base_sets():
    feats = [json.loads(l) for l in SB.FEAT.read_text().splitlines() if l.strip()]
    mm_ev = load_jsonl(H87 / "local_protected/real87_ev2_eval_FULL_*.jsonl")
    dev = [r for r in feats if not r["eval"] and not r.get("error") and r["label"]]
    evl = [r for r in feats if r["eval"] and not r.get("error") and r["label"] and r["stay_id"] in mm_ev and not mm_ev[r["stay_id"]].get("error")]
    return dev, evl, mm_ev


def run_alt():
    dev, evl, mm = base_sets()
    fdz = final_dz_map()
    mm_alert = {r["stay_id"]: SB.concern(mm[r["stay_id"]]) for r in evl}
    K = sum(mm_alert.values())
    # 1차와 같은 통합 회귀로 경고 K 개
    Xd, Xe = matrix(dev, evl, True)
    yd = np.array([1 if r["label"] == "NOT_AT_DISCHARGE" else 0 for r in dev])
    lr_alert = topk(evl, fit_pred(Xd, yd, Xe), K)
    # 대안 질환 확률: 퇴원 진단에 X 있음(응급실 진단 ≠ X)
    pX = {}
    for X in DZS:
        dX = [r for r in dev if r["ed_dz"] != X]
        eX = [r for r in evl if r["ed_dz"] != X]
        Xd2, Xe2 = matrix(dX, eX, True)
        y = np.array([1 if X in fdz.get(r["stay_id"], []) else 0 for r in dX])
        p = fit_pred(Xd2, y, Xe2)
        for r, v in zip(eX, p):
            pX.setdefault(r["stay_id"], {})[X] = float(v)
    need = [r for r in evl if r["label"] == "NOT_AT_DISCHARGE" and set(fdz.get(r["stay_id"], [])) & (set(DZS) - {r["ed_dz"]})]
    true_alt = {r["stay_id"]: set(fdz[r["stay_id"]]) & (set(DZS) - {r["ed_dz"]}) for r in need}
    mm_list = {r["stay_id"]: set((mm[r["stay_id"]].get("alts") or []) + (mm[r["stay_id"]].get("comorb") or [])) for r in evl}
    lens = [len(mm_list[s]) for s, a in mm_alert.items() if a]
    m_main = max(1, round(sum(lens) / len(lens))) if lens else 1
    mm_succ = {r["stay_id"]: int(mm_alert[r["stay_id"]] and bool(mm_list[r["stay_id"]] & true_alt[r["stay_id"]])) for r in need}
    out = {"protocol": "docs/PREREG_HYBRID90.md#H2", "n_need": len(need), "budget_K": K,
           "medmap_list_len_when_alert": {"mean": round(sum(lens) / len(lens), 2) if lens else None, "dist": {str(k): lens.count(k) for k in sorted(set(lens))}},
           "m_main": m_main, "medmap": {"success": sum(mm_succ.values()), "rate": round(sum(mm_succ.values()) / len(need), 3) if need else None}}
    for m in sorted({m_main, 1, 4}):
        succ = {}
        for r in need:
            ranked = sorted(pX[r["stay_id"]].items(), key=lambda kv: -kv[1])[:m]
            succ[r["stay_id"]] = int(lr_alert[r["stay_id"]] and bool({x for x, _ in ranked} & true_alt[r["stay_id"]]))
        out[f"baseline_m{m}"] = {"success": sum(succ.values()), "rate": round(sum(succ.values()) / len(need), 3) if need else None,
                                 "diff_medmap_minus_baseline_95ci": boot_rate_diff(need, mm_succ, succ)}
    (H90 / "outputs/hybrid90_alt.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("ALT_DONE")


def run_hybrid():
    dev, evl, mm_ev = base_sets()
    mm_dev = load_jsonl(H87 / "local_protected/real87_dev90_dev_FULL_*.jsonl")
    if not mm_dev:
        raise SystemExit("개발 분할 MedMap 출력 없음 — run_real87.py dev FULL 0 k 3 dev90 먼저")
    mm_all = {**mm_dev, **mm_ev}
    extra = lambda r: mm_feats(mm_all.get(r["stay_id"]))  # noqa: E731
    dev_missing = sum(1 for r in dev if r["stay_id"] not in mm_dev or mm_dev[r["stay_id"]].get("error"))
    mm_alert = {r["stay_id"]: SB.concern(mm_ev[r["stay_id"]]) for r in evl}
    out = {"protocol": "docs/PREREG_HYBRID90.md#H1", "dev_n": len(dev), "dev_medmap_missing_or_error": dev_missing, "per_disease": {}}
    lr_all, hy_all = {}, {}
    for d in DZS + ["POOLED"]:
        rd = dev if d == "POOLED" else [r for r in dev if r["ed_dz"] == d]
        re_ = evl if d == "POOLED" else [r for r in evl if r["ed_dz"] == d]
        yd = np.array([1 if r["label"] == "NOT_AT_DISCHARGE" else 0 for r in rd])
        k = sum(mm_alert[r["stay_id"]] for r in re_)
        Xd, Xe = matrix(rd, re_, d == "POOLED")
        a_lr = topk(re_, fit_pred(Xd, yd, Xe), k)
        Xd2, Xe2 = matrix(rd, re_, d == "POOLED", extra)
        a_hy = topk(re_, fit_pred(Xd2, yd, Xe2), k)
        nots = [r for r in re_ if r["label"] == "NOT_AT_DISCHARGE"]
        det = lambda a: sum(a[r["stay_id"]] for r in nots)  # noqa: E731
        out["per_disease"][d] = {"budget_k": k, "n_not": len(nots), "medmap_detect": det(mm_alert), "lr_detect": det(a_lr), "hybrid_detect": det(a_hy),
                                 "hybrid_minus_lr_95ci": boot_rate_diff(nots, {r["stay_id"]: int(a_hy[r["stay_id"]]) for r in nots}, {r["stay_id"]: int(a_lr[r["stay_id"]]) for r in nots}),
                                 "hybrid_minus_medmap_95ci": boot_rate_diff(nots, {r["stay_id"]: int(a_hy[r["stay_id"]]) for r in nots}, {r["stay_id"]: int(mm_alert[r["stay_id"]]) for r in nots})}
        if d != "POOLED":
            lr_all.update(a_lr)
            hy_all.update(a_hy)
    nots = [r for r in evl if r["label"] == "NOT_AT_DISCHARGE"]
    out["stratified_sum"] = {"n_not": len(nots), "medmap": sum(mm_alert[r["stay_id"]] for r in nots), "lr": sum(lr_all[r["stay_id"]] for r in nots),
                             "hybrid": sum(hy_all[r["stay_id"]] for r in nots),
                             "hybrid_minus_lr_95ci": boot_rate_diff(nots, {r["stay_id"]: int(hy_all[r["stay_id"]]) for r in nots}, {r["stay_id"]: int(lr_all[r["stay_id"]]) for r in nots})}
    (H90 / "outputs/hybrid90_hybrid.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("HYBRID_DONE")


if __name__ == "__main__":
    {"alt": run_alt, "hybrid": run_hybrid}[sys.argv[1]]()

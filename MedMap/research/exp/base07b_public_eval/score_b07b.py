"""BASE-07B 채점 프로그램(추론과 분리). FREEZE.json·FREEZE_B2.json 해시 검증 → 분모 완전성 → 보류 키 제외(정답 읽기 전) → 정답 읽기 → PREREG §6 지표.
실행: ~/ai_env/bin/python -I score_b07b.py <RUN_ID>"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_overlap_b07b as AO  # noqa: E402
import b07bpaths as P  # noqa: E402
import leak_guard_b07b as LG  # noqa: E402

CRIT = ("abs", "rel", "uo", "rrt", "stage")
HUMAN = {"abs": "human_abs_creatinine_stage", "rel": "human_rel_creatinine_stage", "uo": "human_urineoutput_stage", "rrt": "human_rrt_stage", "stage": "human_stage"}
MACH = {k: v.replace("human_", "machine_") for k, v in HUMAN.items()}
VOTE = {"abs": "abs_creatinine_stage_vote", "rel": "rel_creatinine_stage_vote", "uo": "urineoutput_stage_vote", "rrt": "rrt_stage_vote", "stage": "stage_vote"}
SEED, NBOOT = 20261130, 2000


def num(x):
    if x in ("", None, "None", "nan"):
        return None
    v = float(x)
    return None if v != v else int(round(v))


def excluded_keys():
    """RENAL07 보류 해시에 속한 환자의 체류 키(PREREG 변경 1). key_map·Demo icustays 만 읽음(정답 값 미열람)."""
    km = {r["case_key"]: int(r["stay_id"]) for r in csv.DictReader(open(P.LABELS / "key_map.csv"))}
    with gzip.open(P.DEMO_ICU, "rt") as f:
        icu = {int(r["stay_id"]): r["subject_id"] for r in csv.DictReader(f)}
    return {k for k, s in km.items() if AO.renal07_holdout(icu[s])}


def load_preds(run):
    d = P.OUT / run
    sysp = {}
    for r in csv.DictReader(open(d / "predictions.csv")):
        sysp.setdefault(r["system"], {})[(r["case_key"], int(r["hour_index"]))] = r
    for r in csv.DictReader(open(d / "pred_B2_pyaki_rerun.csv")):
        sysp.setdefault("B2", {})[(r["case_key"], int(r["hour_index"]))] = r
    return sysp


def refs(excl):
    R1, R2, B1, unresolved = {}, {}, {}, {c: 0 for c in CRIT}
    for r in csv.DictReader(open(P.LABELS / "pyaki_labels.csv")):
        k = (r["case_key"], int(r["hour_index"]))
        if k[0] in excl:
            continue
        for c in CRIT:
            h, m, v = num(r[HUMAN[c]]), num(r[MACH[c]]), num(r[VOTE[c]])
            R1.setdefault(c, {})[k] = h
            B1.setdefault(c, {})[k] = m
            if v is not None:
                R2.setdefault(c, {})[k] = v
            elif h is not None and h == m:
                R2.setdefault(c, {})[k] = h
            elif h is None and m is None:
                R2.setdefault(c, {})[k] = None
            else:
                R2.setdefault(c, {})[k] = None
                unresolved[c] += 1
    return R1, R2, B1, unresolved


def qwk(pairs, K=4):
    if not pairs:
        return None
    O = [[0] * K for _ in range(K)]
    for a, b in pairs:
        O[a][b] += 1
    n = len(pairs)
    ra = [sum(O[i]) for i in range(K)]
    rb = [sum(O[i][j] for i in range(K)) for j in range(K)]
    num_, den = 0.0, 0.0
    for i in range(K):
        for j in range(K):
            w = (i - j) ** 2 / (K - 1) ** 2
            num_ += w * O[i][j]
            den += w * ra[i] * rb[j] / n
    return None if den == 0 else 1 - num_ / den


def binm(pairs):
    tp = sum(1 for s, r in pairs if s >= 1 and r >= 1)
    tn = sum(1 for s, r in pairs if s == 0 and r == 0)
    fp = sum(1 for s, r in pairs if s >= 1 and r == 0)
    fn = sum(1 for s, r in pairs if s == 0 and r >= 1)
    f = lambda a, b: a / b if b else None  # noqa: E731
    sen, spe, ppv, npv = f(tp, tp + fn), f(tn, tn + fp), f(tp, tp + fp), f(tn, tn + fn)
    f1 = f(2 * tp, 2 * tp + fp + fn)
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn, "sensitivity": sen, "specificity": spe, "ppv": ppv, "npv": npv, "f1": f1,
            "exact_stage_agreement": f(sum(1 for s, r in pairs if s == r), len(pairs)), "qwk": qwk(pairs), "n_pairs": len(pairs)}


def hourly(sp, ref, keys):
    pairs, abst, nref = [], 0, 0
    for k in keys:
        r = ref.get(k)
        if r is None:
            continue
        nref += 1
        s = sp.get(k)
        if s is None:
            abst += 1
        else:
            pairs.append((s, r))
    m = binm(pairs)
    m["abstention_rate"] = abst / nref if nref else None
    m["n_ref_determined"] = nref
    conf = [[0] * 4 for _ in range(4)]
    for s, r in pairs:
        conf[r][s] += 1
    m["confusion_ref_rows_sys_cols"] = conf
    return m, pairs


def cluster_ci(sp, ref, keys_by_stay, metric):
    rng = random.Random(SEED)
    stays = sorted(keys_by_stay)
    vals = []
    for _ in range(NBOOT):
        ks = [k for s in (rng.choice(stays) for _ in stays) for k in keys_by_stay[s]]
        v = hourly(sp, ref, ks)[0][metric]
        if v is not None:
            vals.append(v)
    if len(vals) < NBOOT * 0.5:
        return None
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)]


def stay_level(sp, ref, keys_by_stay):
    out = {"pairs": [], "first_time_diff_h": [], "sys_undetermined_stays": 0}
    for s, ks in keys_by_stay.items():
        rv = [ref[k] for k in ks if ref.get(k) is not None]
        sv = [sp[k] for k in ks if sp.get(k) is not None]
        if not rv:
            continue
        if not sv:
            out["sys_undetermined_stays"] += 1
            continue
        out["pairs"].append((max(sv), max(rv)))
        rt = min((k[1] for k in ks if (ref.get(k) or 0) >= 1), default=None)
        st = min((k[1] for k in ks if (sp.get(k) or 0) >= 1), default=None)
        if rt is not None and st is not None:
            out["first_time_diff_h"].append(st - rt)
    m = binm(out["pairs"])
    m["sys_undetermined_stays"] = out["sys_undetermined_stays"]
    m["first_time_diff_h"] = sorted(out["first_time_diff_h"])
    return m


def main(run):
    d = P.OUT / run
    LG.verify_freeze(json.loads((d / "FREEZE.json").read_text()))
    LG.verify_freeze(json.loads((d / "FREEZE_B2.json").read_text()))
    sysp = load_preds(run)
    expected = {(r["case_key"], int(r["hour_index"])) for r in csv.DictReader(open(P.INPUTS / "pyaki_inputs.csv"))}
    for s in ("A", "B2", "C", "D", "R"):
        LG.require_complete(set(sysp[s]), expected)
    excl = excluded_keys()
    keys = sorted(k for k in expected if k[0] not in excl)
    by_stay = {}
    for k in keys:
        by_stay.setdefault(k[0], []).append(k)
    R1, R2, B1, unres = refs(excl)
    res = {"run": run, "n_stays_scored": len(by_stay), "n_hours_scored": len(keys), "n_stays_excluded_renal07": len(excl),
           "r2_unresolved_hours": unres, "independence_class": "OVERLAP_OR_UNKNOWN(개발 노출 자료 — 독립 외부 검증 아님)", "results": {}}
    systems = {"A": {c: {k: num(v[c]) for k, v in sysp["A"].items()} for c in CRIT},
               "B1": B1,
               "B2": {c: {k: num(v.get(c)) for k, v in sysp["B2"].items()} for c in CRIT},
               "C": {c: {k: num(v[c]) for k, v in sysp["C"].items()} for c in CRIT},
               "D": {c: {k: num(v[c]) for k, v in sysp["D"].items()} for c in CRIT}}
    for rn, ref in (("R1_human_initial", R1), ("R2_adjudicated", R2)):
        for sn, sv in systems.items():
            for c in CRIT:
                m, _ = hourly(sv[c], ref[c], keys)
                m["ci95_cluster_f1"] = cluster_ci(sv[c], ref[c], by_stay, "f1")
                m["ci95_cluster_sensitivity"] = cluster_ci(sv[c], ref[c], by_stay, "sensitivity")
                m["ci95_cluster_specificity"] = cluster_ci(sv[c], ref[c], by_stay, "specificity")
                m["ci95_cluster_exact_stage_agreement"] = cluster_ci(sv[c], ref[c], by_stay, "exact_stage_agreement")
                res["results"].setdefault(rn, {}).setdefault(sn, {})[c] = {"hourly": m, "stay": stay_level(sv[c], ref[c], by_stay)}
    # 소변량 추가 기여
    def uo_only(src):
        return sum(1 for k in keys if (src["uo"].get(k) or 0) >= 1 and all(src[c].get(k) == 0 for c in ("abs", "rel", "rrt")))
    res["uo_only_hours"] = {"R1": uo_only(R1), "R2": uo_only(R2), **{s: uo_only(v) for s, v in systems.items()}}
    # 환자별 오류(R2 기준, 체류 × 기준 불일치 시간 수 — 불투명 키)
    err = {}
    for sn in ("A", "B1", "B2", "C"):
        for s, ks in by_stay.items():
            err.setdefault(sn, {})[s] = {c: sum(1 for k in ks if R2[c].get(k) is not None and systems[sn][c].get(k) is not None and systems[sn][c][k] != R2[c][k]) for c in CRIT}
    res["per_stay_mismatch_hours_vs_R2"] = err
    # D = C 확인, 검토 시험 불변·자기 지지
    res["D_equals_C_all_hours"] = all(sysp["D"][k][c] == sysp["C"][k][c] for k in expected for c in CRIT)
    res["review_vs_detect_mismatch_hours"] = sum(1 for k in expected if any(sysp["R"][k][c] != sysp["C"][k][c] for c in CRIT))
    res["review_hyp_leaks_total"] = sum(int(sysp["R"][k]["hyp_leaks"] or 0) for k in expected)
    sf = {}
    for k in expected:
        sf[sysp["R"][k]["safety_items"]] = sf.get(sysp["R"][k]["safety_items"], 0) + 1
    res["review_safety_items_distribution_hours"] = sf
    res["engine_errors"] = sum(1 for k in expected if sysp["C"][k]["error"] or sysp["R"][k]["error"])
    res["B2_vs_B1_stage_agreement_hours"] = sum(1 for k in keys if systems["B2"]["stage"].get(k) == B1["stage"].get(k)) / len(keys)
    (d / "score_b07b.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print("SCORE_OK", run, res["n_stays_scored"], res["n_hours_scored"])


if __name__ == "__main__":
    main(sys.argv[1])

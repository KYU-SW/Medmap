"""EXP-DO-08 분석 조립(PREREG_08 §8~§15). 데이터 접근 없음 — run_08 이 만든 사례 기록 목록만 받는다(합성 시험 가능).

사례 기록 r: {"key", "status"(index 라벨 분류), "chronic"{질환: 상태}, "groups"[G..], "tiebreak"(라벨 무관 정수),
              "tp": {시점: {"st": tp_status, "x": F0~F5 특징, "f6": MedMap 특징, "score": {B1..B7}, "status": {B1..B3}, "obs": {...}, "clin": {...}}},
              "issues": [감사 사유]}
"""
from __future__ import annotations

import collections
import math

import numpy as np

import cohort_08 as CO
import eval_08 as E
import features_08 as FE
from cdss_08 import F6_NAMES

FN = FE.feature_names()
MISSING_OF = {**{f"v_{v}_missing": "F3" for v in FE.VITALS + ("DBP",)}, **{f"labst_{c}_{s}": "F4" for c in FE.LAB_COLS for s in FE.LAB_STATES[:3]},
              "egfr_missing": "F5", "shock_index_missing": "F5"}
CDSS = ("B1", "B2", "B3", "B6", "B7")
CUMULATIVE = {"A": ["F0"], "B": ["F0", "F1"], "C": ["F0", "F1", "F2"], "D": ["F0", "F1", "F2", "F3"], "E": ["F0", "F1", "F2", "F3", "F4"],
              "F": ["F0", "F1", "F2", "F3", "F4", "F5"], "G": ["F0", "F1", "F2", "F3", "F4", "F5", "F6"]}
REMOVALS = {"minus_chronic": [f"chronic_{n}" for n in FE.CHRONIC], "minus_hx_vte": ["hx_HX_VTE"], "minus_cc": [c.lower() for c in FE.CC],
            "minus_vitals": FN["F3"] + [k for k, g in MISSING_OF.items() if g == "F3"],
            "minus_labs": FN["F4"] + [k for k, g in MISSING_OF.items() if g == "F4"], "minus_missing_indicators": list(MISSING_OF)}
INTERACT = ("cc_dyspnea", "cc_chest_pain", "v_HR_last", "v_SPO2_last", "v_RR_last")
SUBGROUPS = ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7")
PRIMARY_PAIRS = (("M2", "B1"), ("M0", "B1"), ("M3", "M2"), ("B6", "B7"))
SECONDARY_PAIRS = (("B2", "B1"), ("B3", "B2"), ("M1", "M0"), ("M2", "M0"), ("B6", "B1"), ("B7", "B1"), ("M0", "B0"), ("M2", "B0"))


def cols_for(groups):
    cols = []
    for g in groups:
        if g == "F6":
            cols += F6_NAMES
        else:
            cols += FN[g] + [k for k, gg in MISSING_OF.items() if gg == g]
    return cols


def matrix(recs, tp, cols, interact=False):
    rows = []
    for r in recs:
        t = r["tp"][tp]
        d = {**t["x"], **t["f6"]}
        v = [np.nan if d.get(c) is None else float(d[c]) for c in cols]
        if interact:
            ch = float(any(r["chronic"].get(n) == "CONFIRMED" for n in FE.CHRONIC))
            v += [np.nan if d.get(c) is None else ch * float(d[c]) for c in INTERACT]
        rows.append(v)
    return np.asarray(rows, float)


def labels(recs, analysis="PRIMARY"):
    return np.asarray([CO.label_for(r["status"], analysis) for r in recs])


def population(recs, tp, analysis="PRIMARY", setdef="own"):
    """setdef: own(그 시점 참조 전 + 주문 이후 아님) / primary(T_60 주 분석 집합) / before_only((c) 만) / included(참조 전 전체 — T_PRECT·T_REPORT)."""
    out = []
    for r in recs:
        if CO.label_for(r["status"], analysis) is None or tp not in r["tp"] or r["tp"][tp] is None:
            continue
        st = r["tp"][tp]["st"]
        if not st["included"]:
            continue
        if setdef == "primary" and not CO.primary_set(r):
            continue
        if setdef == "own" and st["order"] == "AFTER_FIRST_CT_ORDER":
            continue
        if setdef == "before_only" and st["order"] != "BEFORE_FIRST_CT_ORDER":
            continue
        if setdef == "history_sufficient" and (not CO.primary_set(r) or any(v == "HISTORY_INSUFFICIENT" for v in r["chronic"].values())):
            continue
        out.append(r)
    return out


def alert_prob(s, p):
    """전체 풀링 상위 ⌈pN⌉ 경고의 환자별 기대 경고 확률(경계 동점 = 남은 자리/묶음 크기)."""
    s = np.asarray(s, float)
    K = math.ceil(p * len(s))
    out = np.zeros(len(s))
    left = K
    for v in np.unique(s)[::-1]:
        m = s == v
        g = int(m.sum())
        if left <= 0:
            break
        out[m] = 1.0 if g <= left else left / g
        left -= min(g, left)
    return out


def run_models(recs, tp, y, folds, which=("M0", "M1", "M2", "M3"), extra_sets=None):
    scores, ths = {}, {}
    spec = {"M0": ("LR", cols_for(CUMULATIVE["F"])), "M1": ("LR", cols_for(CUMULATIVE["G"])), "M2": ("LGBM", cols_for(CUMULATIVE["F"])),
            "M3": ("LGBM", cols_for(CUMULATIVE["G"]))}
    spec.update(extra_sets or {})
    for m in which:
        name, cols, *rest = spec[m]
        X = matrix(recs, tp, cols, interact=bool(rest and rest[0]))
        scores[m], ths[m] = E.cv_model(name, X, y, folds)
    return scores, ths


def cdss_scores(recs, tp, y, folds):
    scores, ths = {}, {}
    for b in CDSS:
        s = np.asarray([r["tp"][tp]["score"][b] for r in recs], float)
        scores[b], ths[b] = E.cv_fixed(s, y, folds)
    scores["B0"] = E.cv_prevalence(y, folds)
    ths["B0"] = None
    return scores, ths


def describe(y, scores, ths, folds, recs, tp):
    out = {}
    for m, s in scores.items():
        if m in ("B1", "B2", "B3"):
            alert = s >= 3
            ab = s == 2
            out[m] = E.summary(y, s, folds, ths[m], abstain=ab, alert=alert)
        elif m in ("B6", "B7"):
            alert = (s >= 2) if m == "B6" else (s >= 3000)          # B6: adi.REVIEWED(SHARED_ONLY 포함) = 점수 ≥2
            out[m] = E.summary(y, s, folds, ths[m], alert=alert)
        elif m == "B0":
            out[m] = E.summary(y, s, prob=True)
        else:
            out[m] = E.summary(y, s, folds, ths[m], prob=True)
        out[m]["n_distinct_scores"] = int(len(np.unique(s)))
    return out


def subgroup_table(recs, y, scores, ths, folds, tp):
    out = {}
    probs = {m: alert_prob(s, 0.10) for m, s in scores.items()}
    for g in SUBGROUPS:
        m_ = np.asarray([g in r["groups"] for r in recs])
        if not m_.any():
            continue
        yy = y[m_]
        row = {"n": int(m_.sum()), "pos": int(yy.sum())}
        for m, s in scores.items():
            ss = s[m_]
            d = {"auroc": E.auroc(yy, ss), "auprc": E.auprc(yy, ss)}
            if d["auprc"] is not None and yy.mean() > 0:
                d["auprc_lift"] = d["auprc"] / yy.mean()
            d["det_0.10_common_cut"] = float((probs[m][m_] * yy).sum() / yy.sum()) if yy.sum() else None
            d["exp_alerts_0.10_common_cut"] = float(probs[m][m_].sum())
            if m in ("B1", "B2", "B3"):
                d["default"] = E.binary_metrics(yy, ss >= 3, ss == 2)
            elif m not in ("B0", "B6", "B7"):
                a, _ok = E.apply_thresholds(s, folds, ths[m], "default")
                d["default"] = E.binary_metrics(yy, a[m_])
            row[m] = d
        avail = collections.Counter()
        for r in np.asarray(recs, dtype=object)[m_]:
            x = r["tp"][tp]["x"]
            for col in ("DDIMER_NGML", "DDIMER_NGML_FEU", "NTPROBNP", "TROPONIN_T", "CREATININE"):
                avail[f"{col}:{FE.lab_state(x, col)}"] += 1
        row["lab_state"] = dict(avail)
        out[g] = row
    return out


def failure_analysis(recs, y, scores, tp):
    tb = np.asarray([r["tiebreak"] for r in recs])
    A = {m: E.topk_individual(scores[m], 0.10, tb) for m in ("B1", "B2", "B6", "M0", "M2", "M3") if m in scores}
    pos = y == 1
    G1 = np.asarray(["G1" in r["groups"] for r in recs])
    groups = {"F1_B1miss_M2hit": pos & ~A["B1"] & A["M2"], "F2_M2miss_B1hit": pos & ~A["M2"] & A["B1"],
              "F3_all_miss": pos & ~A["B1"] & ~A["B2"] & ~A["M0"] & ~A["M2"] & ~A["B6"], "F4_all_hit": pos & A["B1"] & A["B2"] & A["M0"] & A["M2"] & A["B6"],
              "F5_M2miss_M3hit": pos & ~A["M2"] & A["M3"], "F6_M2hit_M3miss": pos & A["M2"] & ~A["M3"], "F7_G1_M2miss": pos & G1 & ~A["M2"],
              "F8_G0_M2miss": pos & ~G1 & ~A["M2"]}
    med = {m: np.median(scores[m]) for m in ("M2",)}
    out = {}
    for g, m_ in groups.items():
        c = collections.Counter()
        for i in np.where(m_)[0]:
            r = recs[i]
            t = r["tp"][tp]
            x, o = t["x"], t["obs"]
            nonspec_cc = any(x.get(k) for k in ("cc_dyspnea", "cc_chest_pain", "cc_cough", "cc_syncope"))
            specific = any(x.get(k) for k in ("cc_hemoptysis", "cc_leg_pain_or_swelling", "hx_HX_VTE"))
            c["n"] += 1
            c["obs:only_nonspecific_cc"] += int(nonspec_cc and not specific)
            c["obs:no_pe_cue_risk_fired_B2"] += int(o["pe_cue_risk_fired"] == 0)
            c["obs:chronic_recorded"] += int("G1" in r["groups"])
            for col in ("DDIMER_NGML", "DDIMER_NGML_FEU", "TROPONIN_T", "NTPROBNP"):
                stt = FE.lab_state(x, col)
                c[f"obs:{col}:{stt}"] += 1
            c["obs:any_key_lab_charted_not_stored"] += int(any(FE.lab_state(x, col) == "CHARTED_NOT_STORED_BY_T" for col in ("DDIMER_NGML", "DDIMER_NGML_FEU", "TROPONIN_T", "NTPROBNP")))
            c["obs:no_key_lab_charted"] += int(all(FE.lab_state(x, col) == "NOT_CHARTED_BY_T" for col in ("DDIMER_NGML", "DDIMER_NGML_FEU", "TROPONIN_T", "NTPROBNP")))
            c["obs:ddimer_uninterpretable_in_engine"] += o["ddimer_uninterpretable"]
            c["obs:mapping_issue_in_audit"] += int(bool(set(r.get("issues") or ()) & {"UNIT_UNKNOWN", "REFERENCE_UNKNOWN", "BASIS_UNKNOWN"}))
            c["obs:pe_rule_not_fired_unknown"] += int(o["not_fired_unknown"] > 0)
            c["obs:B1_abstain"] += o["b1_abstain"]
            c["obs:M2_score_below_median"] += int(scores["M2"][i] < med["M2"])
            c["est:knowledge_gap_unobservable"] += int(o["pe_cue_risk_fired"] == 0 and not specific)
        out[g] = dict(c)
    out["_n_pos"] = int(pos.sum())
    return out


def lab_availability(recs, tps):
    out = {}
    for tp in tps:
        c = collections.Counter()
        for r in recs:
            t = r["tp"].get(tp)
            if t is None:
                continue
            g = "G1" if "G1" in r["groups"] else "G0"
            for col in FE.LAB_COLS:
                c[f"{g}:{col}:{FE.lab_state(t['x'], col)}"] += 1
            for v in FE.VITALS:
                c[f"{g}:vital_{v}:{'MISSING' if t['x'][f'v_{v}_missing'] else 'PRESENT'}"] += 1
        out[tp] = dict(c)
    return out


def flow_tables(recs):
    c = collections.Counter()
    for r in recs:
        c[f"index_status:{r['status']}"] += 1
        lab = CO.label_for(r["status"])
        for tp in ("T_ED", "T_30", "T_60", "T_PRECT", "T_REPORT"):
            t = r["tp"].get(tp)
            if t is None:
                c[f"{tp}:NOT_DEFINED:{lab}"] += 1
                continue
            st = t["st"]
            c[f"{tp}:{st['reference']}:{st['order']}:{lab}"] += 1
            c[f"{tp}:departed_ed_before_T:{st['departed']}"] += 1
        c[f"primary_set:{CO.primary_set(r)}:{lab}"] += 1
        for g in r["groups"]:
            c[f"group:{g}:{lab}:{'primary' if CO.primary_set(r) else 'not_primary'}"] += 1
        for n, v in r["chronic"].items():
            c[f"chronic:{n}:{v}"] += 1
    return dict(c)


def analyze(recs, B=2000):
    res = {"flow": flow_tables(recs)}
    P = population(recs, CO.PRIMARY_TP, setdef="primary")
    y = labels(P)
    strata = np.asarray([f"{int(a)}_{int('G1' in r['groups'])}" for a, r in zip(y, P)])
    folds, k = E.make_folds(y, strata)
    res["split"] = {"k": k, "per_fold": [{"n": int((folds == i).sum()), "pos": int(y[folds == i].sum()),
                                          "g1": int(sum("G1" in P[j]["groups"] for j in np.where(folds == i)[0]))} for i in range(k)]}
    tp = CO.PRIMARY_TP
    sc, th = cdss_scores(P, tp, y, folds)
    ms, mt = run_models(P, tp, y, folds)
    sc.update(ms)
    th.update(mt)
    res["primary"] = describe(y, sc, th, folds, P, tp)
    res["cdss_equality"] = dict(collections.Counter(
        f"B1={r['tp'][tp]['status']['B1']}|B2={r['tp'][tp]['status']['B2']}|B3={r['tp'][tp]['status']['B3']}" for r in P))
    res["clinical_scores"] = dict(collections.Counter(f"{k_}:{v}" for r in P for k_, v in (r["tp"][tp].get("clin") or {}).items()))
    pb = E.paired_bootstrap(y, sc, PRIMARY_PAIRS, B=B)
    res["primary_comparisons"] = pb
    hp = E.holm({k_: v["det_0.10"].get("p_two_sided") for k_, v in pb.items()})
    res["primary_verdicts"] = {k_: E.verdict(v["det_0.10"], int(y.sum()), hp.get(k_)) for k_, v in pb.items()}
    res["holm"] = hp
    sb = E.paired_bootstrap(y, sc, SECONDARY_PAIRS, B=B)
    res["secondary_comparisons"] = sb
    res["secondary_verdicts"] = {k_: {st: E.verdict(d, int(y.sum())) for st, d in v.items()} for k_, v in sb.items()}
    res["ci"] = {m: {st: E.ci_single(y, s, st, B=B) for st in ("det_0.10", "auroc", "auprc")} for m, s in sc.items()}
    res["subgroups"] = subgroup_table(P, y, sc, th, folds, tp)
    res["failures"] = failure_analysis(P, y, sc, tp)
    # MedMap 파생 특징 추가 효과의 층별(F 질문)
    res["f6_by_group"] = {g: {k_: E.paired_bootstrap(y[np.asarray([g in r["groups"] for r in P])],
                                                      {a: sc[a][np.asarray([g in r["groups"] for r in P])] for a in ("M0", "M1", "M2", "M3")},
                                                      (("M1", "M0"), ("M3", "M2")), stats=("auroc", "auprc"), B=B)[k_]
                              for k_ in ("M1_vs_M0", "M3_vs_M2")}
                          for g in ("G0", "G1") if 0 < y[np.asarray([g in r["groups"] for r in P])].sum()}
    # 입력 구성(누적)·제거
    abl = {}
    for model in ("LR", "LGBM"):
        for nm, gs in CUMULATIVE.items():
            s, _t = E.cv_model(model, matrix(P, tp, cols_for(gs)), y, folds)
            abl[f"{model}:cum_{nm}"] = s
        base = cols_for(CUMULATIVE["F"])
        for nm, drop in REMOVALS.items():
            s, _t = E.cv_model(model, matrix(P, tp, [c for c in base if c not in drop]), y, folds)
            abl[f"{model}:{nm}"] = s
        s, _t = E.cv_model(model, matrix(P, tp, [c for c in cols_for(CUMULATIVE["G"]) if c not in F6_NAMES]), y, folds)
        abl[f"{model}:G_minus_medmap"] = s
    s, _t = E.cv_model("LR", matrix(P, tp, cols_for(CUMULATIVE["F"]), interact=True), y, folds)
    abl["LR:chronic_interaction"] = s
    res["ablation"] = {k_: {"auroc": E.auroc(y, s), "auprc": E.auprc(y, s), "det_0.10": E.budget_expected(y, s, 0.10)["detection_rate"],
                            "det_0.20": E.budget_expected(y, s, 0.20)["detection_rate"]} for k_, s in abl.items()}
    ref = {"LR": sc["M0"], "LGBM": sc["M2"]}
    res["ablation_vs_F"] = E.paired_bootstrap(y, {**abl, "LR:F": ref["LR"], "LGBM:F": ref["LGBM"]},
                                              [(k_, f"{k_.split(':')[0]}:F") for k_ in abl if not k_.endswith(":cum_F")], stats=("det_0.10", "auroc", "auprc"), B=B)
    res["chronic_effect"] = {"by_group": {}}
    for k_ in ("LR:minus_chronic", "LGBM:minus_chronic", "LR:chronic_interaction"):
        for g in ("G0", "G1"):
            m_ = np.asarray([g in r["groups"] for r in P])
            if y[m_].sum():
                base = ref[k_.split(":")[0]]
                res["chronic_effect"]["by_group"][f"{k_}:{g}"] = E.paired_bootstrap(y[m_], {"x": abl[k_][m_], "F": base[m_]}, [("x", "F")],
                                                                                    stats=("auroc", "auprc"), B=B)["x_vs_F"]
    # 시간별(같은 환자 집합 = 주 분석 집합)
    tm = {}
    tsc = {}
    for t in CO.TIMEPOINTS:
        s1, _ = cdss_scores(P, t, y, folds)
        s2, _ = run_models(P, t, y, folds, which=("M0", "M2"))
        tsc[t] = {"B1": s1["B1"], "M0": s2["M0"], "M2": s2["M2"]}
        tm[t] = {m: {"auroc": E.auroc(y, s), "auprc": E.auprc(y, s), "det_0.10": E.budget_expected(y, s, 0.10)["detection_rate"]} for m, s in tsc[t].items()}
    res["time_same_set"] = tm
    res["time_same_set_cmp"] = {m: E.paired_bootstrap(y, {t: tsc[t][m] for t in CO.TIMEPOINTS}, (("T_60", "T_ED"), ("T_30", "T_ED"), ("T_60", "T_30")),
                                                      stats=("det_0.10", "auroc"), B=B) for m in ("B1", "M0", "M2")}
    tbm = np.asarray([r["tiebreak"] for r in P])
    trans = collections.Counter()
    for m in ("B1", "M2"):
        hit = {t: E.topk_individual(tsc[t][m], 0.10, tbm) for t in CO.TIMEPOINTS}
        for i in np.where(y == 1)[0]:
            g = "G1" if "G1" in P[i]["groups"] else "G0"
            pat = "".join("1" if hit[t][i] else "0" for t in CO.TIMEPOINTS)
            trans[f"{m}:{g}:{pat}"] += 1
    res["time_detection_patterns"] = dict(trans)
    res["lab_availability_primary_set"] = lab_availability(P, CO.TIMEPOINTS)
    # 시점별 자체 집합·보조 시점·민감도
    other = {}
    for nm, tpx, setdef, analysis in (("own_T_ED", "T_ED", "own", "PRIMARY"), ("own_T_30", "T_30", "own", "PRIMARY"), ("own_T_60", "T_60", "own", "PRIMARY"),
                                       ("before_only_T_60", "T_60", "before_only", "PRIMARY"), ("T_PRECT", "T_PRECT", "included", "PRIMARY"),
                                       ("T_REPORT_not_pretest", "T_REPORT", "included", "PRIMARY"), ("S1_SUBSEG_POS", "T_60", "primary", "S1_SUBSEG_POS"),
                                       ("S2_CHRONIC_NEG", "T_60", "primary", "S2_CHRONIC_NEG"), ("S3_DISCORDANT_POS", "T_60", "primary", "S3_DISCORDANT_POS"),
                                       ("H1_history_sufficient", "T_60", "history_sufficient", "PRIMARY")):
        Q = population(recs, tpx, analysis, setdef)
        yq = labels(Q, analysis)
        if len(Q) == 0 or yq.sum() < 3 or yq.sum() == len(yq):
            other[nm] = {"n": len(Q), "pos": int(yq.sum()) if len(Q) else 0, "status": "INSUFFICIENT"}
            continue
        fq, kq = E.make_folds(yq, np.asarray([f"{int(a)}_{int('G1' in r['groups'])}" for a, r in zip(yq, Q)]))
        s1, t1_ = cdss_scores(Q, tpx, yq, fq)
        s2, t2_ = run_models(Q, tpx, yq, fq, which=("M0", "M2"))
        ss = {"B1": s1["B1"], "B2": s1["B2"], "M0": s2["M0"], "M2": s2["M2"]}
        other[nm] = {"n": len(Q), "pos": int(yq.sum()), "k": kq,
                     "models": {m: {"auroc": E.auroc(yq, s), "auprc": E.auprc(yq, s), "det_0.10": E.budget_expected(yq, s, 0.10)["detection_rate"],
                                    "det_0.20": E.budget_expected(yq, s, 0.20)["detection_rate"]} for m, s in ss.items()},
                     "cmp": E.paired_bootstrap(yq, ss, (("M2", "B1"), ("M0", "B1")), stats=("det_0.10", "auroc"), B=B)}
    res["other_analyses"] = other
    res["_patient_level_sealed"] = {"keys": [r["key"] for r in P], "y": y.tolist(), "folds": folds.tolist(), "scores": {m: np.asarray(s).tolist() for m, s in sc.items()}}
    return res

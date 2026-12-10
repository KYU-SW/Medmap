"""b19fr 결과 집계·비교(읽기 전용). 사용:
  analyze.py metrics <run> <tag> [<run> <tag> ...]          → 지표(사례 단위 부트스트랩 95% CI)
  analyze.py compare <runA> <tagA> <runB> <tagB>             → 같은 사례 대응 비교(새로 맞힘·잃음·차이 CI)
  analyze.py same <runA> <tagA> <runB> <tagB>                → 결과 서명 동일성(후보·순위·검토·질문·경고)
  analyze.py trace <run> <tag>                                → 추적 분석(F9 분해·점수 구성·추가 질환 시제품)
출력은 표준출력 JSON(호출 측이 metrics/ 에 저장)."""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

A = Path(__file__).resolve().parents[1]
KS = (1, 3, 5, 10, 20, 50, 60)
RNG_SEED = 20261206


def load(run):
    rows = {}
    for l in open(A / "outputs" / run / "rows.jsonl"):
        r = json.loads(l)
        rows[r["id"]] = r
    comp = json.loads((A / "outputs" / run / "completeness.json").read_text())
    return rows, comp


def _ok(rows):
    return sorted(k for k, r in rows.items() if "error" not in r)


def boot(num, den=None, B=2000, seed=RNG_SEED):
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(num), (B, len(num)))
    if den is None:
        bs = num[idx].mean(1)
        est = num.mean()
    else:
        bs = num[idx].sum(1) / np.maximum(den[idx].sum(1), 1)
        est = num.sum() / max(den.sum(), 1)
    return [round(float(est), 4), round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]


def metrics(run, tag):
    rows, compl = load(run)
    ids = _ok(rows)
    R = [rows[i] for i in ids]
    rk = [r[f"{tag}_comp_rank"] for r in R]
    nc = np.array([len(x) for x in rk], float)
    m = {"run": run, "tag": tag, "complete": compl, "n_cases": len(R), "n_components": int(nc.sum())}
    m["micro_recall@k(873)"] = {k: boot(np.array([sum(x is not None and x < k for x in a) for a in rk], float), nc) for k in KS}
    m["macro_recall@20"] = boot(np.array([sum(x is not None and x < 20 for x in a) / len(a) for a in rk], float))
    m["MRR(60밖=0)"] = boot(np.array([sum(1 / (x + 1) for x in a if x is not None) for a in rk], float), nc)
    m["case_any_hit@20"] = boot(np.array([any(x is not None and x < 20 for x in a) for a in rk], float))
    # CUI 성분(842)
    cui = [[x for x, ci in zip(r[f"{tag}_comp_rank"], r["comp_idx"]) if ci != "FINAL"] for r in R]
    ncu = np.array([len(x) for x in cui], float)
    m["n_cui_components"] = int(ncu.sum())
    m["micro_recall@20(842 CUI)"] = boot(np.array([sum(x is not None and x < 20 for x in a) for a in cui], float), ncu)
    inall = [r[f"{tag}_comp_in_all"] for r in R]
    m["cand_inclusion(873)"] = boot(np.array([sum(a) for a in inall], float), nc)
    m["n_cand_all"] = {"mean": round(float(np.mean([r[f"{tag}_n_cand_all"] for r in R])), 1), "median": float(np.median([r[f"{tag}_n_cand_all"] for r in R]))}
    m["n_output_full60_share"] = round(float(np.mean([r[f"{tag}_n_cand_ranked"] == 60 for r in R])), 4)
    # 추가 질환 — 정의 2종(섞지 않음)
    for name, sel in (("addl_s8(복합·의사판단 문자열/동의 불일치)", lambda r, j: r["multi"] and not r[f"{tag}_comp_in_doctor"][j]),
                      ("addl_cui(복합·의사판단 CUI 동의 불일치, CUI 성분)", lambda r, j: r["multi"] and r[f"{tag}_comp_cui_in_doctor"][j] is False)):
        num = {k: [] for k in (5, 10, 20, 60)}
        den, inc = [], []
        for r in R:
            js = [j for j in range(len(r[f"{tag}_comp_rank"])) if sel(r, j)]
            den.append(len(js))
            inc.append(sum(r[f"{tag}_comp_in_all"][j] for j in js))
            for k in num:
                num[k].append(sum(1 for j in js if r[f"{tag}_comp_rank"][j] is not None and r[f"{tag}_comp_rank"][j] < k))
        d = np.array(den, float)
        m[name] = {"n": int(d.sum()), "inclusion": boot(np.array(inc, float), d), **{f"recall@{k}": boot(np.array(v, float), d) for k, v in num.items()}}
    # 의사 판단과 일치하는 성분
    dm = [(r[f"{tag}_comp_rank"][j]) for r in R for j in range(len(r[f"{tag}_comp_rank"])) if r[f"{tag}_comp_in_doctor"][j]]
    m["doctor_matched_components"] = {"n": len(dm), "top20": sum(1 for x in dm if x is not None and x < 20), "in60": sum(1 for x in dm if x is not None)}
    st = Counter(r[f"{tag}_review"] for r in R)
    y = np.array([not r["consistent"] for r in R])
    fl = np.array([r[f"{tag}_review"] in ("NEEDS_CHECK", "OPPOSE") for r in R])
    al = np.array([r[f"{tag}_alert_new"] for r in R])
    m["review"] = {"states": dict(st), "flag_rate": round(float(fl.mean()), 4), "OPPOSE": round(st["OPPOSE"] / len(R), 4), "NEEDS_CHECK": round(st["NEEDS_CHECK"] / len(R), 4),
                   "alert_new_rate": round(float(al.mean()), 4), "confirm_pending_rate": round(float(np.mean([r[f"{tag}_confirm"] for r in R])), 4),
                   "flag_on_inconsistent(내부 지표)": round(float(fl[y].mean()), 4), "flag_on_consistent(내부 지표)": round(float(fl[~y].mean()), 4),
                   "note": "경고 적절성 정답 없음 — 정밀도·불필요 경고율 평가 불가. 중간≠최종은 오진 아님."}
    m["sec_finish_mean"] = round(float(np.mean([r[f"{tag}_sec"] for r in R])), 2)
    m["prep_sec_mean"] = round(float(np.mean([r["prep_sec"] for r in R])), 2)
    return m


def compare(ra, ta, rb, tb, k=20):
    A_, _ = load(ra)
    B_, _ = load(rb)
    ids = sorted(set(_ok(A_)) & set(_ok(B_)))
    gain, loss, d, nc, same = [], [], [], [], 0
    lost_top20, doc_moves = [], Counter()
    for i in ids:
        a, b = A_[i][f"{ta}_comp_rank"], B_[i][f"{tb}_comp_rank"]
        dd = 0
        for j, (x, y) in enumerate(zip(a, b)):
            ha, hb = x is not None and x < k, y is not None and y < k
            same += x == y
            if hb and not ha:
                gain.append(f"{i}#{A_[i]['comp_idx'][j]}")
            if ha and not hb:
                loss.append(f"{i}#{A_[i]['comp_idx'][j]}")
            dd += hb - ha
            if A_[i][f"{ta}_comp_in_doctor"][j]:
                doc_moves["up" if (y if y is not None else 999) < (x if x is not None else 999) else "down" if (y if y is not None else 999) > (x if x is not None else 999) else "same"] += 1
        d.append(dd)
        nc.append(len(a))
    d, nc = np.array(d, float), np.array(nc, float)
    rng = np.random.default_rng(RNG_SEED)
    idx = rng.integers(0, len(d), (2000, len(d)))
    bs = d[idx].sum(1) / nc[idx].sum(1)
    return {"A": [ra, ta], "B": [rb, tb], "n_cases": len(ids), "n_components": int(nc.sum()), f"newly_hit@{k}": len(gain), f"lost@{k}": len(loss),
            "identical_rank": same, "diff_micro": round(float(d.sum() / nc.sum()), 4), "ci95": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)],
            "doctor_matched_rank_change": dict(doc_moves), "gained_ids": gain[:40], "lost_ids": loss[:40]}


def same(ra, ta, rb, tb):
    A_, _ = load(ra)
    B_, _ = load(rb)
    ids = sorted(set(_ok(A_)) & set(_ok(B_)))
    diff = Counter()
    ex = {}
    for i in ids:
        sa = {k: v for k, v in A_[i][f"{ta}_sig"].items() if k != "full_order"}
        sb = {k: v for k, v in B_[i][f"{tb}_sig"].items() if k != "full_order"}
        for k in sa:
            if sa[k] != sb.get(k):
                diff[k] += 1
                ex.setdefault(k, i)
        if A_[i][f"{ta}_comp_rank"] != B_[i][f"{tb}_comp_rank"]:
            diff["comp_rank"] += 1
            ex.setdefault("comp_rank", i)
    return {"A": [ra, ta], "B": [rb, tb], "n_cases_compared": len(ids), "n_cases_A": len(A_), "n_cases_B": len(B_), "cases_differing_by_field": dict(diff),
            "identical_all": not diff, "example_case": ex}


def trace(run, tag):
    rows, _ = load(run)
    R = [rows[i] for i in _ok(rows)]
    G = []
    for r in R:
        for j, g in enumerate(r[f"{tag}_fr_gold"]):
            g = dict(g)
            g.update({"case": r["id"], "rank60": r[f"{tag}_comp_rank"][j], "in_all": r[f"{tag}_comp_in_all"][j], "in_doctor": r[f"{tag}_comp_in_doctor"][j],
                      "multi": r["multi"], "cui_doc": r[f"{tag}_comp_cui_in_doctor"][j], "route_prep": r["comp_cand_routes"][j]})
            G.append(g)
    out = {"n_components": len(G)}
    # 첫 실패 단계(성공 = 상위 20) — 감사 F 분류를 추적 자료로 세분
    def stage(g):
        if g["rank60"] is not None and g["rank60"] < 20:
            return "PASS"
        if g["rank60"] is not None:
            return "F6_rank21_60"
        if not g["in_all"]:
            return "F0F1_not_generated"
        if g["full_rank"] is not None:
            return "F7_cut_at_60(정렬 목록 61위 이하)"
        if g["pre_dedup_rank"] is not None:
            return "F2_dedup_removed"
        if g["in_hier_aux"]:
            return "F2_hier_aux"
        if g["in_strong"] and not g["in_scored"]:
            return "F2_no_ordinal_support(근거 비교 대상·지지 0)"
        if not g["in_strong"]:
            return "F2_lit_only_or_finish_only"
        return "F9_unresolved"
    st = Counter(stage(g) for g in G)
    out["first_fail_stage"] = dict(st)
    nos = [g for g in G if stage(g).startswith("F2_no_ordinal")]
    out["no_support_detail"] = {"n": len(nos), "has_numeric": sum(1 for g in nos if g.get("n_num", 0) > 0),
                                "numeric_kinds": dict(Counter(k for g in nos for k in g.get("num_kinds", []))),
                                "lab_dir_pos>0": sum(1 for g in nos if g.get("lab_dir_pos", 0) > 0),
                                "route_class": dict(Counter("+".join(g.get("route_class", [])) for g in nos).most_common(8))}
    ranked = [g for g in G if "wins" in g]
    for lab, sel in (("PASS", lambda g: stage(g) == "PASS"), ("F6", lambda g: stage(g).startswith("F6")), ("F7", lambda g: stage(g).startswith("F7"))):
        S_ = [g for g in ranked if sel(g)]
        if not S_:
            continue
        out[f"score_{lab}"] = {"n": len(S_), "ordinal_median": float(np.median([g["ordinal"] for g in S_])), "n_sup_median": float(np.median([g["n_sup"] for g in S_])),
                               "max_grade_dist": dict(Counter(g["max_grade"] for g in S_)),
                               "share_pairs_no_common_numeric": round(float(np.sum([g["pairs_no_common_numeric"] for g in S_]) / max(np.sum([g["n_pairs"] for g in S_]), 1)), 4),
                               "ties_share": round(float(np.sum([g["ties"] for g in S_]) / max(np.sum([g["n_pairs"] for g in S_]), 1)), 4),
                               "vs_top1_median[dord,dnum,λdprior,ncommon]": [float(np.median([g["vs_top1"][i] for g in S_ if "vs_top1" in g])) for i in range(4)] if any("vs_top1" in g for g in S_) else None,
                               "vs_rank20_median": [float(np.median([g["vs_rank20"][i] for g in S_ if "vs_rank20" in g])) for i in range(4)] if any("vs_rank20" in g for g in S_) else None,
                               "share_vs_rank20_lost_by_ordinal": round(float(np.mean([g["vs_rank20"][0] < 0 for g in S_ if "vs_rank20" in g])), 4) if any("vs_rank20" in g for g in S_) else None,
                               "share_vs_rank20_dprior_negative": round(float(np.mean([g["vs_rank20"][2] < 0 for g in S_ if "vs_rank20" in g])), 4) if any("vs_rank20" in g for g in S_) else None,
                               "route_class_top": dict(Counter("+".join(g.get("route_class", [])) for g in S_).most_common(6))}
    # 사례 단위 점수 척도
    C_ = [r[f"{tag}_fr_case"] for r in R]
    out["case_scale"] = {"n_scored_median": float(np.median([c["n_scored"] for c in C_])), "n_strong_median": float(np.median([c["n_strong"] for c in C_])),
                         "top1_ordinal_median": float(np.median([c.get("top1_ordinal", 0) for c in C_])), "ordinal_med_of_scored_median": float(np.median([c.get("ordinal_min_med_max", [0, 0, 0])[1] for c in C_])),
                         "dedup_removed_mean": round(float(np.mean([c["n_dedup_removed"] for c in C_])), 2), "numsup_mean": round(float(np.mean([c["n_numsup"] for c in C_])), 1),
                         "hier_aux_mean": round(float(np.mean([c["n_hier_aux"] for c in C_])), 1), "seed_excluded_cases": sum(1 for c in C_ if c["seed_excluded"]),
                         "route_class_top60_total": dict(sum((Counter(c["route_class_top60"]) for c in C_), Counter()))}
    # 추가 질환 시제품(평가 전용)
    for name, sel in (("addl_s8", lambda g: g["multi"] and not g["in_doctor"]), ("addl_cui", lambda g: g["multi"] and g["cui_doc"] is False)):
        S_ = [g for g in G if sel(g)]
        out[f"proto_{name}"] = {"n": len(S_), **{f"{L}@{k}": round(sum(1 for g in S_ if g[L] is not None and g[L] < k) / max(len(S_), 1), 4)
                                                for L in ("addA", "addB", "addC") for k in (5, 10, 20)}}
    return out


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "metrics":
        res = [metrics(args[i], args[i + 1]) for i in range(0, len(args), 2)]
    elif cmd == "compare":
        res = compare(*args)
    elif cmd == "same":
        res = same(*args)
    elif cmd == "trace":
        res = trace(*args)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))

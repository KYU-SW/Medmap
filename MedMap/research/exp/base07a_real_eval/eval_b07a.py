"""BASE-07A 봉인 결과 → 집계(봉인) → 공개본(가림). 에이전트는 공개본만 본다.
사용: python -I eval_b07a.py --sealed <봉인 json> --agg-out <봉인 폴더 안 집계 json> --public-out <공개 json>
비율은 분자·분모·(분모−분자) 모두 ≥10 일 때만 공개(그 밖 '가림'). 신뢰구간: 환자 단위 Wilson 95%, MET 비율 차 = 같은 환자 짝지은 붓스트랩 1,000회(seed 20261130)."""
from __future__ import annotations

import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b07apaths  # noqa: E402,F401
import public_08 as P8  # noqa: E402
import subject_b07a as SB  # noqa: E402

ALGS = {"A_AKI": lambda b: b["A_AKI"], "B1_EHMANN": lambda b: b["B_EHMANN"]["M1"], "B2_EHMANN": lambda b: b["B_EHMANN"]["M2"], "B3_EHMANN": lambda b: b["B_EHMANN"]["M3"],
        "C_NHS": lambda b: b["C_NHS"], "D1_CHEN": lambda b: b["D1_CHEN"]["AKI"], "D2_CHEN": lambda b: b["D2_CHEN"]["AKI"], "E_MIMIC": lambda b: b["E_MIMIC"]}
V3_PUBLIC = ["ED24:SCR:A", "ED24:SCR:F", "ED24:SCR:G", "ED24:SCR:H", "ED24:AKI_DETAIL:48H_CRITERION", "ED24:AKI_DETAIL:7D_BASELINE_CRITERION",
             "ED24:AKI_DETAIL:N_INDEX_SCR_GE_2", "ED24:CKD_DETAIL:CHRONICITY_DATA", "ED24:CKD_DETAIL:SCR_STEADY_STATE_CONFIRMED", "ED24:CKD_DETAIL:G_CATEGORY",
             "ED24:CKD_DETAIL:A_CATEGORY", "ED24:CKD_DETAIL:G_AND_A", "ED24:EGFR_REPORTED_DETAIL:RECORD_IN_FRAME", "ED24:EGFR_REPORTED_DETAIL:NUMERIC_INTERPRETABLE",
             "ED24:EGFR_REPORTED_DETAIL:LOWER_BOUND_ONLY", "ED24:EGFR_REPORTED_DETAIL:UNIT_MISSING", "ED24:UACR:F", "ED24:ELECTROLYTES:F_ANY", "ED24:ELECTROLYTES:F_ALL4",
             "RETRO:AKI_DETAIL:48H_CRITERION", "RETRO:AKI_DETAIL:7D_BASELINE_CRITERION", "RETRO:CKD_DETAIL:G_CATEGORY"]


def wilson(k, n):
    if n == 0:
        return None
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def paired_boot(xs, ys, B=1000, seed=20261130):
    rnd = random.Random(seed)
    n = len(xs)
    if n == 0:
        return None
    diffs = []
    for _ in range(B):
        idx = [rnd.randrange(n) for _ in range(n)]
        diffs.append(sum(xs[i] for i in idx) / n - sum(ys[i] for i in idx) / n)
    diffs.sort()
    return [round(diffs[int(0.025 * B)], 4), round(diffs[int(0.975 * B) - 1], 4)]


def aggregate(sealed: dict) -> dict:
    res = sealed["_patient_level_sealed"]
    c = Counter(sealed["flow"])
    c["COHORT:dev_renal_adults:ALL:N"] = sealed["n_cohort"]
    for k in V3_PUBLIC:
        y = sealed["v3_counts"].get(f"{k}:YES", 0)
        c[f"V3:{k}:YES"] = y if not (0 < sealed["n_cohort"] - y < 10) else -1      # 전체−YES 가 1~9 면(작은 '아니오' 집단) 공개 안 함 → -1 은 공개 단계에서 가림
    rates, cis = {}, {}
    met = {a: [] for a in ALGS}
    for s, r in res.items():
        b, ft = r["base"], r["feat"]
        for k in ("departed_before_T", "krt_before", "age_capped"):
            c[f"STRAT:{k}:{'YES' if r[k] else 'NO'}:N"] += 1
        c[f"STRAT:pending_scr:{'YES' if ft['pending_scr'] else 'NO'}:N"] += 1
        c[f"STRAT:scr_in_ed24:{'YES' if ft['scr_in_ed24'] else 'NO'}:N"] += 1
        a = b["A_AKI"]["status"]
        for name, g in ALGS.items():
            x = g(b)
            st = x["status"]
            c[f"ALG:{name}:{st}:N"] += 1
            met[name].append(1 if st == "MET" else 0)
            if name != "A_AKI":
                c[f"XT:{name}:{a}:{st}:N"] += 1
                if a == "MET" and st == "MET" and x.get("stage") and b["A_AKI"].get("stage"):
                    c[f"STG:{name}:{b['A_AKI']['stage']}:{x['stage']}:N"] += 1
                if {a, st} <= {"MET", "NOT_MET"} and a != st:
                    c[f"CAUSE:{name}:{SB.cause(a, st, ft)}:N"] += 1
            if r["aki_code"] is not None:
                c[f"ICD:{name}:{st}:{'CODE' if r['aki_code'] else 'NOCODE'}:N"] += 1
        eb = b["B_EHMANN"]
        if eb["has_ed_scr"] and eb["has_prior_180d"]:
            for m in ("M1", "M2", "M3"):
                c[f"ORIGSEL:EHMANN:{m}:{eb[m]['status']}:N"] += 1
                c[f"ORIGSEL:EHMANN_XT:{m}:{a}:{eb[m]['status']}:N"] += 1
        if r["age_gt20"] and b["D1_CHEN"]["AKI"].get("why") not in ("INDEX_LE_1_3", "NO_FRAME_SCR"):
            for v in ("D1_CHEN", "D2_CHEN"):
                c[f"ORIGSEL:CHEN:{v}:{b[v]['AKI']['status']}:N"] += 1
        ac = b["A_CKD"]["status"]
        c[f"ALG:A_CKD:{ac}:N"] += 1
        for v in ("D1_CHEN", "D2_CHEN"):
            c[f"XT:{v}_CKD:{ac}:{b[v]['CKD']['status']}:N"] += 1
        if ac == "MET":
            c[f"CKDCAT:A:G:{b['A_CKD'].get('G') or 'WITHHELD'}:N"] += 1
            c[f"CKDCAT:A:A:{b['A_CKD'].get('A') or 'NONE'}:N"] += 1
        F = r.get("F")
        if F is not None:
            if "error" in F:
                c[f"F:ERROR:{F['error']}:N"] += 1
                continue
            c[f"XTF:AKI:{a}:{F['F_AKI']}:N"] += 1
            if a == "MET" and F["F_AKI"] == "MET":
                c[f"XTF:STAGE:{b['A_AKI']['stage']}:{F['F_AKI_stage'] or 'NA'}:N"] += 1
            if {a, F["F_AKI"]} <= {"MET", "NOT_MET", "UNDETERMINED"} and a != F["F_AKI"]:
                c[f"CAUSE:F_AKI:{a}->{F['F_AKI']}:{SB.cause(a, F['F_AKI'], ft)}:N"] += 1
            c[f"XTF:CKD:{ac}:{F['F_CKD']}:N"] += 1
            if ac == "MET" and F["F_CKD"] == "MET":
                c[f"XTF:G:{b['A_CKD'].get('G') or 'WITHHELD'}:{F['F_G'] or 'WITHHELD'}:N"] += 1
                c[f"XTF:A:{b['A_CKD'].get('A') or 'NONE'}:{F['F_A'] or 'NONE'}:N"] += 1
            if r["aki_code"] is not None:
                c[f"ICD:F_MEDMAP:{F['F_AKI']}:{'CODE' if r['aki_code'] else 'NOCODE'}:N"] += 1
            for k in ("G_leaks", "G_dangling_ids", "G_finding_rows", "G_candidates", "G_safety_items", "G_safety_metformin_without_record", "G_pending_info"):
                c[f"GSUM:{k}:ALL:N"] += F[k]
            for cat, n in F["G_categories"].items():
                c[f"GCAT:{cat}:ALL:N"] += n
            c["GSUM:patients_reviewed:ALL:N"] += 1
            for iss in F["interp_issues"]:
                c[f"ISSUE:{iss}:ALL:N"] += 1
        H = r.get("H")
        if H is not None:
            if "error" in H:
                c[f"H:ERROR:{H['error']}:N"] += 1
                continue
            c["HSUM:patients:ALL:N"] += 1
            for m in ("B", "C", "D"):
                for k in ("n", "rerequest_valid", "pending_rerecommend"):
                    c[f"HSUM:{m}:{k}:N"] += H[m][k]
            c[f"HSUM:repeat_kept_when_aki_met:{H['repeat_kept_when_aki_met']}:N"] += 1
            c[f"HSUM:retro_judgment_changed:{H['retro_judgment_changed']}:N"] += 1
            c["HSUM:D_tied_groups:ALL:N"] += H["D_tied_groups"]
            for it, (st, shown) in H["retro_performed"].items():
                c[f"HRETRO:{it}:{'SHOWN' if shown else 'NOT_SHOWN'}:{st}:N"] += 1
            for it in H["D_top"]:
                c[f"HTOP:{it}:ALL:N"] += 1
            for it in H["D_safety"]:
                c[f"HSAF:{it}:ALL:N"] += 1
    # 비율·구간(봉인 계산 — 공개는 아래 조건)
    for name in ALGS:
        if name == "A_AKI":
            continue
        agree = c[f"XT:{name}:MET:MET:N"] + c[f"XT:{name}:NOT_MET:NOT_MET:N"]
        det = agree + c[f"XT:{name}:MET:NOT_MET:N"] + c[f"XT:{name}:NOT_MET:MET:N"]
        tp, fn = c[f"XT:{name}:MET:MET:N"], c[f"XT:{name}:MET:NOT_MET:N"]
        tn, fp = c[f"XT:{name}:NOT_MET:NOT_MET:N"], c[f"XT:{name}:NOT_MET:MET:N"]
        rates[f"{name}:agreement_determinate"] = (agree, det)
        rates[f"{name}:kdigo_concordance_sensitivity"] = (tp, tp + fn)
        rates[f"{name}:kdigo_concordance_specificity"] = (tn, tn + fp)
        rates[f"{name}:undetermined_rate"] = (c[f"ALG:{name}:UNDETERMINED:N"], len(res))
        cis[f"{name}:met_rate_minus_A"] = paired_boot(met[name], met["A_AKI"])
    rates["A_AKI:undetermined_rate"] = (c["ALG:A_AKI:UNDETERMINED:N"], len(res))
    fa = sum(c[f"XTF:AKI:{x}:{x}:N"] for x in ("MET", "NOT_MET", "UNDETERMINED"))
    fn_ = sum(v for k, v in c.items() if k.startswith("XTF:AKI:"))
    rates["F_vs_A:AKI_3class_agreement"] = (fa, fn_)
    fc = sum(c[f"XTF:CKD:{x}:{x}:N"] for x in ("MET", "ABNORMAL_UNPROVEN", "NOT_MET", "UNDETERMINED"))
    rates["F_vs_A:CKD_4class_agreement"] = (fc, sum(v for k, v in c.items() if k.startswith("XTF:CKD:")))
    st_agree = sum(v for k, v in c.items() if k.startswith("XTF:STAGE:") and k.split(":")[2] == k.split(":")[3])
    rates["F_vs_A:AKI_stage_agreement_both_met"] = (st_agree, sum(v for k, v in c.items() if k.startswith("XTF:STAGE:")))
    g_agree = sum(v for k, v in c.items() if k.startswith("XTF:G:") and k.split(":")[2] == k.split(":")[3])
    rates["F_vs_A:G_agreement_both_met"] = (g_agree, sum(v for k, v in c.items() if k.startswith("XTF:G:")))
    cells = {}
    S = ("MET", "NOT_MET", "UNDETERMINED")
    for name in ALGS:
        if name == "A_AKI":
            continue
        xt = lambda a_, b_: f"XT:{name}:{a_}:{b_}:N"     # noqa: E731
        cells[f"{name}:agreement_determinate"] = ([xt("MET", "MET"), xt("NOT_MET", "NOT_MET")], [xt(a_, b_) for a_ in ("MET", "NOT_MET") for b_ in ("MET", "NOT_MET")])
        cells[f"{name}:kdigo_concordance_sensitivity"] = ([xt("MET", "MET")], [xt("MET", "MET"), xt("MET", "NOT_MET")])
        cells[f"{name}:kdigo_concordance_specificity"] = ([xt("NOT_MET", "NOT_MET")], [xt("NOT_MET", "NOT_MET"), xt("NOT_MET", "MET")])
        cells[f"{name}:undetermined_rate"] = ([xt(a_, "UNDETERMINED") for a_ in S], [xt(a_, b_) for a_ in S for b_ in S])
        cells[f"{name}:A_undetermined_rate"] = ([xt("UNDETERMINED", b_) for b_ in S], [xt(a_, b_) for a_ in S for b_ in S])
    fk = sorted(k for k in c if k.startswith("XTF:AKI:"))
    cells["F_vs_A:AKI_3class_agreement"] = ([f"XTF:AKI:{x}:{x}:N" for x in S if f"XTF:AKI:{x}:{x}:N" in c], fk)
    ck = sorted(k for k in c if k.startswith("XTF:CKD:"))
    cells["F_vs_A:CKD_4class_agreement"] = ([f"XTF:CKD:{x}:{x}:N" for x in ("MET", "ABNORMAL_UNPROVEN", "NOT_MET", "UNDETERMINED") if f"XTF:CKD:{x}:{x}:N" in c], ck)
    sk = sorted(k for k in c if k.startswith("XTF:STAGE:"))
    cells["F_vs_A:AKI_stage_agreement_both_met"] = ([k for k in sk if k.split(":")[2] == k.split(":")[3]], sk)
    gk = sorted(k for k in c if k.startswith("XTF:G:"))
    cells["F_vs_A:G_agreement_both_met"] = ([k for k in gk if k.split(":")[2] == k.split(":")[3]], gk)
    return {"counts": dict(c), "rates_raw": {k: list(v) for k, v in rates.items()}, "rate_cells": cells, "paired_bootstrap_ci_met_rate_diff": cis,
            "n_cohort": sealed["n_cohort"], "n_sample_F": sealed["n_sample_F"], "n_sample_H": sealed["n_sample_H"]}


def table_of(k: str) -> str:
    """공개 표 단위(같은 표 안에서만 보완 가림). XT·XTF·STG 는 비교 대상별, 나머지는 첫 두 성분."""
    p = k.split(":")
    if p[0] in ("XT", "STG", "CAUSE", "ICD", "ORIGSEL"):
        return ":".join(p[:2])
    if p[0] == "XTF":
        return ":".join(p[:2])
    return p[0]


# 재구성 방지: 같은 개수를 다른 표에서 합으로 다시 드러내지 않도록, 교차표(XT)가 있는 알고리즘의 상태 합계 표(ALG)는 공개하지 않는다(교차표 행·열 합과 겹침)
NOT_PUBLIC_PREFIX = ("ALG:", "ORIGSEL:EHMANN")     # 상태 합계·Ehmann 원 선정 표 = 교차표의 합·판정 부분과 같아 공개 안 함(역산 방지)


def relations(raw: dict, agg: dict) -> list:
    """표 사이 합계 관계(합(lhs) = 합(rhs) — 한쪽 가림을 다른 쪽으로 역산할 수 있는 관계). 상수 쪽은 '공개 상수'로 표시."""
    R = []
    S = ("MET", "NOT_MET", "UNDETERMINED")
    for name in ALGS:
        if name == "A_AKI":
            continue
        for st in S:
            R.append(([f"XT:{name}:{a}:{st}:N" for a in S], [f"ICD:{name}:{st}:{x}:N" for x in ("CODE", "NOCODE")]))
            R.append(([f"XT:{name}:{st}:{b}:N" for b in S], [f"ICD:A_AKI:{st}:{x}:N" for x in ("CODE", "NOCODE")]))
        R.append(([f"XT:{name}:MET:NOT_MET:N", f"XT:{name}:NOT_MET:MET:N"], [k for k in raw if k.startswith(f"CAUSE:{name}:")]))
        R.append(([f"XT:{name}:MET:MET:N"], [k for k in raw if k.startswith(f"STG:{name}:")]))
        R.append(([k for k in raw if k.startswith(f"XT:{name}:")], ["CONST:n_cohort"]))
    for st in S:
        R.append(([k for k in raw if k.startswith("XTF:AKI:") and k.split(":")[3] == st], [f"ICD:F_MEDMAP:{st}:{x}:N" for x in ("CODE", "NOCODE")]))
    R.append(([k for k in raw if k.startswith("XTF:AKI:") and k.split(":")[2] != k.split(":")[3]], [k for k in raw if k.startswith("CAUSE:F_AKI")]))
    R.append((["XTF:AKI:MET:MET:N"], [k for k in raw if k.startswith("XTF:STAGE:")]))
    R.append((["XTF:CKD:MET:MET:N"], [k for k in raw if k.startswith("XTF:G:")]))
    R.append((["XTF:CKD:MET:MET:N"], [k for k in raw if k.startswith("XTF:A:")]))
    R.append(([k for k in raw if k.startswith("XTF:AKI:")], ["GSUM:patients_reviewed:ALL:N"]))
    R.append((["GSUM:patients_reviewed:ALL:N"] + [k for k in raw if k.startswith("F:ERROR:")], ["CONST:n_sample_F"]))
    for k in [k for k in raw if k.startswith("STRAT:")]:
        p = k.split(":")
        R.append(([f"STRAT:{p[1]}:YES:N", f"STRAT:{p[1]}:NO:N"], ["CONST:n_cohort"]))
    for v in ("D1_CHEN", "D2_CHEN"):
        R.append(([k for k in raw if k.startswith(f"XT:{v}_CKD:")], ["CONST:n_cohort"]))
    return [(sorted(set(l)), sorted(set(r))) for l, r in R]


def protect_relations(counts: dict, rels: list, tables: dict) -> dict:
    """관계식 하나에서 가린 칸이 정확히 1개이고 나머지가 모두 공개(또는 공개 상수)면 역산 가능 → 반대쪽 공개 칸 중 가장 작은 것을 더 가린 뒤 그 표의 보완 가림을 다시 적용(반복)."""
    c = dict(counts)
    changed = True
    while changed:
        changed = False
        for l, r in rels:
            keys = [k for k in l + r if not k.startswith("CONST:")]
            present = [k for k in keys if k in c]
            masked = [k for k in present if c[k] == P8.MASK]
            if len(masked) != 1:
                continue
            m = masked[0]
            other = r if m in l else l
            vis = [k for k in other if k in c and isinstance(c[k], int) and c[k] > 0]
            if not vis:
                vis = [k for k in (l + r) if k in c and isinstance(c[k], int) and c[k] > 0]
            if not vis:
                continue
            t = min(vis, key=lambda k: c[k])
            c[t] = P8.MASK
            tb = table_of(t)
            c.update(P8.complementary({k: c[k] for k in c if table_of(k) == tb}))
            changed = True
    return c


def public(agg: dict) -> dict:
    """BASE-07A RUN_02 변경: ① 보완 가림을 표 단위로(이전: 모든 키를 성분 제거 묶음으로 섞어 무관한 표끼리 연쇄 가림)
    ② 비율은 '공개된 칸'만으로 계산 — 분자·분모를 이루는 칸 중 하나라도 가려졌으면 비율도 가림(가린 칸 역산 방지)
    ③ 교차표와 겹치는 상태 합계 표는 공개하지 않음."""
    raw = {k: v for k, v in agg["counts"].items() if isinstance(v, int) and not k.startswith(NOT_PUBLIC_PREFIX)}
    v3_hidden = [k for k, v in raw.items() if k.startswith("V3:") and v == -1]
    raw = {k: (1 if k in v3_hidden else v) for k, v in raw.items()}                     # 1 로 바꿔 1~9 가림 규칙에 걸리게 함(값 자체는 공개 안 됨)
    tables = {}
    for k, v in raw.items():
        tables.setdefault(table_of(k), {})[k] = v
    counts = {}
    for t, d in tables.items():
        counts.update(P8.count_table(d))
    counts = protect_relations(counts, relations(raw, agg), tables)
    pub = {"note": "BASE-07A 공개 집계 — 표 단위 1~9 가림·같은 표 보완 가림('<10' = 가린 칸, 실제 값이 10 미만이라는 뜻만은 아님). 일치 지표는 독립 KDIGO 구현 대비 '규칙 구현 일치도'이며 진단 정확도 아님",
           "counts": counts}
    rt = {}
    for k, (num_keys, den_keys) in agg["rate_cells"].items():
        cells = set(num_keys) | set(den_keys)
        if any(counts.get(x) == P8.MASK for x in cells) or not cells:
            rt[k] = P8.MASK
            continue
        num = sum(counts.get(x, 0) for x in num_keys)
        den = sum(counts.get(x, 0) for x in den_keys)
        rt[k] = {"num": num, "den": den, "rate": round(num / den, 4), "wilson95": wilson(num, den)} if den else P8.MASK
    pub["rates"] = rt
    pub["paired_bootstrap_ci_met_rate_diff_vs_A"] = agg["paired_bootstrap_ci_met_rate_diff"]
    for k in ("n_cohort", "n_sample_F", "n_sample_H"):
        pub[k] = agg[k] if agg[k] >= P8.MIN else P8.MASK
    return pub


def check(pub: dict) -> list:
    bad = []
    by = {}
    for k, v in pub["counts"].items():
        by.setdefault(table_of(k), {})[k] = v
    for t, d in by.items():
        bad += [f"counts:{t}:{x}" for x in P8.check({"flow": d})]
        if P8.complementary(d) != d:
            bad.append(f"counts:{t}:SINGLE_MASKED_IN_FAMILY")
    for k, v in pub["rates"].items():
        if isinstance(v, dict) and v["den"] - v["num"] not in (0,) and (0 < v["num"] < P8.MIN or 0 < v["den"] - v["num"] < P8.MIN):
            bad.append(f"rate_small:{k}")
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sealed", required=True)
    ap.add_argument("--agg-out", required=True)
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args(argv)
    agg = aggregate(json.loads(Path(a.sealed).read_text(encoding="utf-8")))
    Path(a.agg_out).write_text(json.dumps(agg, ensure_ascii=False, indent=1), encoding="utf-8")
    pub = public(agg)
    bad = check(pub)
    if bad:
        print("PUBLIC_CHECK_FAILED", len(bad))
        return 2
    Path(a.public_out).write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PUBLIC_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())

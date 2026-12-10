"""BASE-07B-2 봉인 결과 → 집계(봉인) → 공개본(가림). 에이전트는 공개본만 본다. BASE-07A eval_b07a 의 가림 규칙 재사용
(표 단위 1~9 가림 + 같은 표 보완 가림 + 표 사이 합계 관계 보호 + 비율은 공개 칸만) + BASE-07A 공개본과 차이 1~9 쌍 점검.
사용: python -I eval_b07b2.py --sealed <봉인 json> --agg-out <봉인 집계> --public-out <공개 json>"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b07b2paths  # noqa: E402,F401
import eval_b07a as EA  # noqa: E402
import public_08 as P8  # noqa: E402

B07A_PUBLIC = HERE.parent / "base07a_real_eval" / "outputs" / "b07a_public_RUN_B07A_02.json"
D_SHORT = {"MET": "MET", "ABNORMAL_UNPROVEN": "ABN", "OBSERVED_NOT_MET_OTHER_MARKERS_NOT_ASSESSED": "OBS_NOT_MET_ALL",
           "OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN": "OBS_NOT_MET_PARTIAL", "UNDETERMINED": "UNDET"}


def aggregate(sealed: dict) -> dict:
    c = Counter()
    res = sealed["_patient_level_sealed"]
    nF = sealed["n_sample_F"]
    for s, o in res.items():
        if "subject_error" in o:
            c[f"ERR:subject:{o['subject_error']}:N"] += 1
            continue
        C = o["C"]
        if "error" in C:
            c[f"ERR:medmap:{C['error']}:N"] += 1
            continue
        c[f"XC:CKD_C_vs_A:{o['A_CKD']}:{C['F_CKD']}:N"] += 1                                   # 수정 전(BASE-07A 재현)
        d = D_SHORT[o["D_CKD"]["overall"]]
        c[f"XD:CKD_D_vs_A2:{D_SHORT[o['A2_CKD']['overall']]}:{d}:N"] += 1                      # 수정 후(둘 다 기준 분리)
        c[f"XDA:CKD_D_vs_A:{o['A_CKD']}:{d}:N"] += 1                                          # 수정 후 MedMap 대 원래 A
        c[f"XG:GFR_CRIT_D_vs_A2:{o['A2_CKD']['criteria']['gfr_lt_60_ge_3mo']}:{o['D_CKD']['criteria']['gfr_lt_60_ge_3mo']}:N"] += 1
        c[f"XAKI:A_vs_C:{o['A_AKI']}:{C['F_AKI']}:N"] += 1
        if o["A_AKI"] != C["F_AKI"]:
            c[f"CAUSE1:AKI:{o['cause_v1_AKI']}:N"] += 1
            c[f"CAUSE2:AKI:{o['cause_v2_AKI']}:N"] += 1
        if o["A_CKD"] != C["F_CKD"]:
            c[f"CAUSE2:CKD:{o['cause_v2_CKD']}:N"] += 1
        for x in o["egfr_records"]:
            import egfr_breakdown_b07b as EB
            c[f"EGFR:record:{EB.classify(x)}:N"] += 1
            c[f"EGFRS:with_scr_same_time:{'YES' if x['with_scr_same_time'] else 'NO'}:N"] += 1
        c[f"EGFRP:patients_with_record:{'YES' if o['egfr_records'] else 'NO'}:N"] += 1
        f = o.get("findings") or {}
        c["FIND:all:ALL:N"] += f.get("n_findings", 0)
        for k, v in (f.get("G_by_concept_status") or {}).items():
            concept, st = k.split("|", 1)
            g = "EGFR_NO_VALUE" if concept.endswith("EGFR") and st in ("NO_VALUE", "NO_VALUE_RECORD", "EMPTY") else ("EGFR_OTHER" if concept.endswith("EGFR") else "OTHER")
            c[f"GSRC:{g}:ALL:N"] += v
        for k, v in (f.get("trace_problems") or {}).items():
            c[f"TRACE:{k}:ALL:N"] += v
        sf = o.get("safety") or {}
        c[f"SAF:inputs_known:{'YES' if sf.get('safety_inputs_known') else 'NO'}:N"] += 1
        c[f"SAF:items_gt0:{'YES' if sf.get('safety_items') else 'NO'}:N"] += 1
        if "H_cands" in o and "error" not in o["H_cands"]:
            h = o["H_cands"]
            c["HC:candidates_before:ALL:N"] += h["before_n"]
            c["HC:candidates_after:ALL:N"] += h["after_n"]
            c[f"HU:uo_before:{'YES' if h['uo_before'] else 'NO'}:N"] += 1
            c[f"HU2:uo_after:{'YES' if h['uo_after'] else 'NO'}:N"] += 1
            c["HD:uo_diag_needs_before:ALL:N"] += h["uo_diag_needs_before"]
            c["HD:uo_diag_needs_after:ALL:N"] += h["uo_diag_needs_after"]
    rates = {"G_share_all": (["GSRC:EGFR_NO_VALUE:ALL:N", "GSRC:EGFR_OTHER:ALL:N", "GSRC:OTHER:ALL:N"], ["FIND:all:ALL:N"]),
             "G_share_excluding_egfr_no_value": (["GSRC:EGFR_OTHER:ALL:N", "GSRC:OTHER:ALL:N"], ["FIND:all:ALL:N"])}
    return {"counts": dict(c), "n_sample_F": nF, "n_sample_H": sealed["n_sample_H"], "rate_cells": rates}


def table_of(k):
    return ":".join(k.split(":")[:2])


def public(agg: dict) -> dict:
    raw = dict(agg["counts"])
    tables = {}
    for k, v in raw.items():
        tables.setdefault(table_of(k), {})[k] = v
    counts = {}
    for t, d in tables.items():
        counts.update(P8.count_table(d))
    rels = []
    for pre in ("XC:CKD_C_vs_A", "XD:CKD_D_vs_A2", "XDA:CKD_D_vs_A", "XG:GFR_CRIT_D_vs_A2", "XAKI:A_vs_C"):
        rels.append(([k for k in raw if k.startswith(pre + ":")], ["CONST:n_sample_F_ok"]))
    for st in set(k.split(":")[2] for k in raw if k.startswith("XC:")):          # 원래 A 행 합 = 수정 전후 두 표에서 같음
        rels.append(([k for k in raw if k.startswith(f"XC:CKD_C_vs_A:{st}:")], [k for k in raw if k.startswith(f"XDA:CKD_D_vs_A:{st}:")]))
    for st in set(k.split(":")[3] for k in raw if k.startswith("XDA:")):          # D 열 합 = 두 표에서 같음
        rels.append(([k for k in raw if k.startswith("XDA:") and k.split(":")[3] == st], [k for k in raw if k.startswith("XD:") and k.split(":")[3] == st]))
    rels.append(([k for k in raw if k.startswith("XAKI:") and k.split(":")[2] != k.split(":")[3]], [k for k in raw if k.startswith("CAUSE1:AKI:")]))
    rels.append(([k for k in raw if k.startswith("CAUSE1:AKI:")], [k for k in raw if k.startswith("CAUSE2:AKI:")]))
    rels.append(([k for k in raw if k.startswith("XC:") and k.split(":")[2] != k.split(":")[3]], [k for k in raw if k.startswith("CAUSE2:CKD:")]))
    rels.append(([k for k in raw if k.startswith("EGFR:record:")], [k for k in raw if k.startswith("EGFRS:")]))
    for p in ("SAF:inputs_known", "SAF:items_gt0", "EGFRP:patients_with_record"):
        rels.append(([k for k in raw if k.startswith(p + ":")], ["CONST:n_sample_F_ok"]))
    rels.append(([k for k in raw if k.startswith("HU:")], [k for k in raw if k.startswith("HU2:")]))
    rels = [(sorted(set(l)), sorted(set(r))) for l, r in rels if l or r]
    counts = protect(counts, rels)
    rt = {}
    for k, (nk, dk) in agg["rate_cells"].items():
        cells = set(nk) | set(dk)
        if any(counts.get(x) == P8.MASK for x in cells):
            rt[k] = P8.MASK
            continue
        num, den = sum(counts.get(x, 0) for x in nk), sum(counts.get(x, 0) for x in dk)
        rt[k] = {"num": num, "den": den, "rate": round(num / den, 4)} if den else P8.MASK
    return {"note": "BASE-07B-2 공개 집계(BASE-07A 표본 재사용) — 표 단위 1~9 가림·보완 가림·표 사이 관계 보호. 일치 = 규칙 구현 일치도(진단 정확도 아님)",
            "counts": counts, "rates": rt, "n_sample_F": agg["n_sample_F"] if agg["n_sample_F"] >= P8.MIN else P8.MASK,
            "n_sample_H": agg["n_sample_H"] if agg["n_sample_H"] >= P8.MIN else P8.MASK}


def protect(c, rels):
    c = dict(c)
    changed = True
    while changed:
        changed = False
        for l, r in rels:
            keys = [k for k in l + r if not k.startswith("CONST:") and k in c]
            masked = [k for k in keys if c[k] == P8.MASK]
            if len(masked) != 1:
                continue
            other = r if masked[0] in l else l
            vis = [k for k in other if k in c and isinstance(c[k], int) and c[k] > 0] or [k for k in keys if isinstance(c[k], int) and c[k] > 0]
            if not vis:
                continue
            t = min(vis, key=lambda k: c[k])
            c[t] = P8.MASK
            tb = table_of(t)
            c.update(P8.complementary({k: c[k] for k in c if table_of(k) == tb}))
            changed = True
    return c


def check(pub: dict) -> list:
    bad = []
    by = {}
    for k, v in pub["counts"].items():
        by.setdefault(table_of(k), {})[k] = v
    for t, d in by.items():
        bad += [f"counts:{t}:{x}" for x in P8.check({"flow": d})]
        if P8.complementary(d) != d:
            bad.append(f"counts:{t}:SINGLE_MASKED_IN_FAMILY")
    return bad


def cross_release(pub: dict) -> list:
    """BASE-07A 공개본 칸과 차이가 1~9 인 쌍(같은 표본의 다른 정의가 작은 집단을 드러내는지 사람 점검용 목록)."""
    try:
        old = json.loads(B07A_PUBLIC.read_text())["counts"]
    except (OSError, ValueError, KeyError):
        return ["B07A_PUBLIC_UNREADABLE"]
    out = []
    for k, v in pub["counts"].items():
        if not isinstance(v, int):
            continue
        for k2, v2 in old.items():
            if isinstance(v2, int) and 0 < abs(v - v2) < P8.MIN:
                out.append([k, k2, v - v2])
    return out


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
    xr = cross_release(pub)
    Path(a.agg_out).with_name("cross_release_sealed.json").write_text(json.dumps(xr, ensure_ascii=False), encoding="utf-8")
    pub["cross_release_pairs_diff_1_9"] = len(xr)
    Path(a.public_out).write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PUBLIC_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())

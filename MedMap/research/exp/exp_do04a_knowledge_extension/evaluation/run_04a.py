"""EXP-DO-04A 2×2 비교(K0/K1 × I0/I1) + 지식·검사 활용 지표. 합성 전용 — 실데이터 차단 가드 설치가 첫 동작.

I0 = 04-B1(모듈별 독립 단순 추론), I1 = 04-B6(통합 논증 + 제약), I1s = 04-B3(통합 단순 — '단순 전체 규칙 엔진으로 같은 효과?' 확인).
엔진은 md04(04 v3 코드) 무수정. K1 에서만 검사 해석 계층(md04a.labs)이 원 검사를 literal 로 옮긴다(같은 원 입력).
사용: ~/ai_env/bin/python -I evaluation/run_04a.py --out outputs/run_<ts>
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
from md04a import loader as LD  # noqa: E402
import _common as C  # noqa: E402  (04 tests/_common: 02A·02B 실데이터 차단 가드)
from md04a import labs as LB  # noqa: E402
from md04.pipeline import action_categories, run_method  # noqa: E402

CELLS = {"I0": "B1", "I1": "B6", "I1s": "B3"}


def knowledge():
    return LD.k0_k1(list(C.core_modules()))


def run_case(K, rec):
    out = {}
    recs = {"K0": rec}
    recK1, audit = LB.interpret(rec)
    recs["K1"] = recK1
    for k in ("K0", "K1"):
        for i, m in CELLS.items():
            out[(k, i)] = run_method(m, K[k], recs[k])
    out["rec"], out["recK1"], out["audit"] = rec, recK1, audit
    return out


def classify_change(a, b, field="action_cat"):
    return {"status": [a["status"], b["status"]]} if a["status"] != b["status"] else {}


def summ(res):
    return {"status": {m: d.status for m, d in sorted(res.decisions.items())}, "action_cat": action_categories(res.actions),
            "held": sorted(res.held), "alerts_shown": sum(1 for x in res.alerts if x[3] == "SHOWN"),
            "alerts_held": sum(1 for x in res.alerts if x[3] == "HELD")}


def diff(a, b):
    """공통 모듈 판단(K0·K1 에서 모듈 구성이 다른 것은 'modules' 로 따로 표시)과 행동 범주 차이."""
    d = {}
    common = set(a["status"]) & set(b["status"])
    st = {m: [a["status"][m], b["status"][m]] for m in sorted(common) if a["status"][m] != b["status"][m]}
    if st:
        d["status"] = st
    if a["action_cat"] != b["action_cat"]:
        keys = sorted(set(a["action_cat"]) | set(b["action_cat"]))
        d["action_cat"] = {x: [a["action_cat"].get(x), b["action_cat"].get(x)] for x in keys if a["action_cat"].get(x) != b["action_cat"].get(x)}
    if (a["alerts_shown"], a["alerts_held"]) != (b["alerts_shown"], b["alerts_held"]):
        d["alerts"] = [[a["alerts_shown"], a["alerts_held"]], [b["alerts_shown"], b["alerts_held"]]]
    return d


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r)) if rows else ["empty"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list, tuple)) else v for k, v in r.items()})


def all_cases():
    from cases_04a import cases
    out = [(cid, cat, rec, exp) for cid, cat, rec, exp in cases()]
    from md04.adapter03a import record_from_kg
    store, _ = C.core03a()
    for sid, s in sorted(C.scenarios03a().items()):
        out.append((f"P03A-{sid}", "COPD_PE_03A", record_from_kg(store, C.kg_of(s, store)), []))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.perf_counter()
    K = knowledge()
    rows, exp_rows, lab_rows = [], [], []
    for cid, cat, rec, exp in all_cases():
        ctx = run_case(K, rec)
        S = {cell: summ(ctx[cell]) for cell in ctx if isinstance(cell, tuple)}
        comps = {"K0I0->K1I0(지식)": (("K0", "I0"), ("K1", "I0")), "K0I1->K1I1(지식,통합엔진)": (("K0", "I1"), ("K1", "I1")),
                 "K1I0->K1I1(통합)": (("K1", "I0"), ("K1", "I1")), "K1I1s->K1I1(논증 vs 단순)": (("K1", "I1s"), ("K1", "I1"))}
        r = {"case": cid, "category": cat, "modules_only_in_K0": sorted(set(S[("K0", "I1")]["status"]) - set(S[("K1", "I1")]["status"])),
             "modules_only_in_K1": sorted(set(S[("K1", "I1")]["status"]) - set(S[("K0", "I1")]["status"]))}
        for name, (x, y) in comps.items():
            r[name] = diff(S[x], S[y]) or None
        for cell, s in S.items():
            r[f"{cell[0]}{cell[1]}_actions"] = s["action_cat"]
            r[f"{cell[0]}{cell[1]}_status"] = s["status"]
        rows.append(r)
        for desc, fn in exp:
            try:
                ok, err = bool(fn(ctx)), ""
            except Exception as e:
                ok, err = False, repr(e)
            exp_rows.append({"case": cid, "category": cat, "check": desc, "pass": ok, "error": err})
        LB.mark_rule_use(ctx["audit"], K["K1"])
        for name, au in ctx["audit"].items():
            lab_rows.append({"case": cid, "concept": name, "L0_raw": au.raw_present, "L1_contract": au.contract_ok, "L2_standard": au.standard_linked,
                             "L3_record": au.in_record, "L4_engine_input": au.engine_input, "L5_rule_used": au.rule_used,
                             "issues": au.issues, "literals": sorted(set(au.literals))})
    write_csv(out / "cells_2x2.csv", rows)
    write_csv(out / "expectations.csv", exp_rows)
    write_csv(out / "lab_levels.csv", lab_rows)
    # 지식 지표
    ri = LD.review_index()
    kn = []
    for (mid, rid), (rs, k, src) in sorted(ri.items()):
        kn.append({"module": mid, "rule": rid, "review_status": rs, "relation_type": k.get("relation_type"), "purpose": k.get("clinical_purpose"),
                   "source": src.get("id"), "has_location": bool(src.get("location")), "executable": rs in LD.EXECUTABLE})
    write_csv(out / "knowledge_rules.csv", kn)
    meta = {"seconds": round(time.perf_counter() - t0, 2), "realdata": "NONE", "cells": CELLS,
            "md04_sha256": hashlib.sha256(b"".join(p.read_bytes() for p in sorted((LD.D04 / "md04").glob("*.py")))).hexdigest(),
            "knowledge_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in sorted((ROOT / "knowledge").rglob("*.yaml"))},
            "n_cases": len(rows), "n_checks": len(exp_rows), "n_pass": sum(r["pass"] for r in exp_rows)}
    (out / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "DONE").write_text("ok\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()

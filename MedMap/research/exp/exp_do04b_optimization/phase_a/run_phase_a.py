"""PHASE A 실행: 수정 전·후 반례, 행동 조합, C23 3단계 경고 평가, 공정 비교(F1~F6), 검사 활용 L5a~e.
기대값은 이 파일 안 EXPECT_* 로 실행 전에 고정(2026-11-25). 합성 전용.
사용: ~/ai_env/bin/python -I phase_a/run_phase_a.py --out outputs/phase_a_<ts>
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D04A = ROOT.parent / "exp_do04a_knowledge_extension"
for p in (str(ROOT), str(D04A), str(D04A / "evaluation")):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
from md04a import loader as LD  # noqa: E402
import _common as C  # noqa: E402  (실데이터 차단 가드)
from md04a import labs as L1  # noqa: E402
from phase_a import labs_v2 as L2  # noqa: E402
from phase_a import fix_eval as FX  # noqa: E402
import cases_04a as CA  # noqa: E402
from md04.model import Module  # noqa: E402
from md04.pipeline import run_method, action_categories  # noqa: E402


def wcsv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r)) or ["empty"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list, tuple, set)) else v for k, v in r.items()})


def DD(eid, v, u, ref=500, ru="ng/mL", basis="FEU", rb="FEU", kind="VTE_EXCLUSION_CUTOFF", neg=None, method=None, ref_method=None, **k):
    e = CA.LAB(eid, "DDIMER", v, u, ref_high=ref, ref_source="SYN-LAB", basis=basis, ref_basis=rb, method=method, **k)
    p = dict(e.provenance)
    p.update({kk: vv for kk, vv in (("ref_unit", ru), ("ref_kind", kind), ("negative_if", neg), ("ref_method", ref_method)) if vv})
    return replace(e, provenance=tuple(sorted(p.items())))


EG = CA.EG
N = "MM:DDIMER_RESULT_NEGATIVE"
P = "egfr_persistent_lt_60_ge_3mo"
# (id, 설명, 사건, 확인 literal, 기대 사실값(v2 기준, 실행 전 고정))
EXPECT_LAB = [
    ("A", "1.0 mg/L FEU vs 500 ng/mL FEU", [DD("a", 1.0, "mg/L")], N, "FALSE"),
    ("B", "0.2 mg/L FEU vs 500 ng/mL FEU", [DD("b", 0.2, "mg/L")], N, "TRUE"),
    ("C", "FEU 값 vs DDU 기준", [DD("c", 300, "ng/mL", rb="DDU")], N, "UNKNOWN"),
    ("D", "검사값 단위 누락", [DD("d", 300, None)], N, "UNKNOWN"),
    ("E", "기준값 단위 누락", [DD("e", 300, "ng/mL", ru=None)], N, "UNKNOWN"),
    ("F", "검사 방법 불일치", [DD("f", 300, "ng/mL", method="assayA", ref_method="assayB")], N, "UNKNOWN"),
    ("G", "기준과 같은 값(연산자 없음)", [DD("g", 500, "ng/mL")], N, "UNKNOWN"),
    ("G2", "기준과 같은 값(음성 = '<')", [DD("g2", 500, "ng/mL", neg="<")], N, "FALSE"),
    ("H1", "NaN", [DD("h1", float("nan"), "ng/mL")], N, "UNKNOWN"),
    ("H2", "음수", [DD("h2", -1.0, "ng/mL")], N, "UNKNOWN"),
    ("H3", "infinity", [DD("h3", float("inf"), "ng/mL")], N, "UNKNOWN"),
    ("I", "결과 대기", [CA.LAB("i", "DDIMER", status="PENDING")], N, "UNKNOWN"),
    ("J", "판단 시점 이후 결과", [DD("j", 300, "ng/mL", minutes=30)], N, "UNKNOWN"),
    ("K", "정상 범위만(배제 기준 아님)", [DD("k", 300, "ng/mL", kind="LAB_NORMAL_RANGE")], N, "UNKNOWN"),
    ("L", "완전한 배제 기준 입력(사전확률 미확인)", [DD("l", 300, "ng/mL")], N, "TRUE"),
    ("E1", "eGFR 정상 반복 검사", [CA.LAB("g0", "EGFR", 80, EG, days=-120), CA.LAB("g1", "EGFR", 85, EG)], P, "FALSE"),
    ("E2", "과거 검사만 단위 오류", [CA.LAB("g0", "EGFR", 50, "mg/dL", days=-120), CA.LAB("g1", "EGFR", 50, EG)], P, "UNKNOWN"),
    ("E3", "최신 검사만 단위 오류", [CA.LAB("g0", "EGFR", 50, EG, days=-120), CA.LAB("g1", "EGFR", 50, "mg/dL")], P, "UNKNOWN"),
    ("E4", "중간 정상 회복", [CA.LAB("g0", "EGFR", 50, EG, days=-120), CA.LAB("gm", "EGFR", 75, EG, days=-60), CA.LAB("g1", "EGFR", 50, EG)], P, "UNKNOWN"),
    ("E5", "기간 부족(80일)", [CA.LAB("g0", "EGFR", 50, EG, days=-80), CA.LAB("g1", "EGFR", 50, EG)], P, "UNKNOWN"),
    ("E6", "경계(정확히 3달력월)", [CA.LAB("g0", "EGFR", 50, EG, days=-92), CA.LAB("g1", "EGFR", 50, EG)], P, "TRUE"),
    ("E7", "같은 사건 중복 기록", [CA.LAB("g0", "EGFR", 50, EG, days=-120), CA.LAB("g1", "EGFR", 50, EG, key="K1"), CA.LAB("g1b", "EGFR", 50, EG, key="K1")], P, "TRUE"),
    ("E8", "판단 시점 이후 검사", [CA.LAB("g0", "EGFR", 50, EG, days=-120), CA.LAB("g1", "EGFR", 50, EG, minutes=30)], P, "UNKNOWN"),
    ("E9", "비정상 수치(NaN)", [CA.LAB("g0", "EGFR", 50, EG, days=-120), CA.LAB("g1", "EGFR", float("nan"), EG)], P, "UNKNOWN"),
    ("E10", "bool 값", [CA.LAB("g1", "EGFR", True, EG)], "egfr_lt_30", "UNKNOWN"),
    ("E11", "근거 하나 정정(supersedes)", [CA.LAB("g0", "EGFR", 50, EG, days=-120), CA.LAB("g1", "EGFR", 50, EG),
                                           replace(CA.LAB("g0c", "EGFR", 72, EG, days=-120, minutes=10), provenance=(("lab_concept", "EGFR"), ("supersedes", "g0")))], P, "UNKNOWN"),
]
# E11: 과거 g0(50)을 g0c(72, 정상)로 정정 → 연속 구간은 최신 1건뿐 → 미확인(UNKNOWN)


def lab_rows():
    rows = []
    for cid, desc, evs, lit, exp in EXPECT_LAB:
        rec = CA.R([CA.COPD()] + evs)
        b, _ = L1.interpret(rec)
        a, _au, reg, excl = L2.interpret(rec)
        fb, fa = b.fact(lit), a.fact(lit)
        rows.append({"id": cid, "desc": desc, "literal": lit, "before_04A": f"{fb.value}/{fb.reason}", "after_v2": f"{fa.value}/{fa.reason}",
                     "expected_after": exp, "pass": fa.value == exp, "reproduced_defect": fb.value != exp,
                     "derived": [(d.derived_evidence_id, d.source_event_ids, str(d.available_at), d.derivation_reason) for d in reg.values() if d.literal == lit],
                     "excluded_corrections": excl})
    return rows


EXPECT_C23 = {"candidates_retained": ["X", "Y"], "conclusions_kept": ["cue:X", "sup:Y"], "evidence_shown": [("X", "x_lab"), ("Y", "y_lab")],
              "evidence_may_hold": [("X", "x_cue"), ("Y", "y_cue")]}


def c23_rows():
    sys.path.insert(0, str(LD.D04))
    from cases.abstract_cases import cases
    c23 = {c.cid: c for c in cases()}["C23"]
    rows = []
    for pol in ("B1", "B3", "B5", "B6"):
        res = run_method(pol, c23.modules, c23.record)
        r = FX.alert_three_level(EXPECT_C23, res, c23.record, c23.modules)
        rows.append({"policy": pol, **r})
    # 모두 보류 가짜 정책: 경고 전부 HELD
    res = run_method("B1", c23.modules, c23.record)
    res.alerts = [(a[0], a[1], a[2], "HELD") for a in res.alerts]
    rows.append({"policy": "SHAM_ALL_HOLD", **FX.alert_three_level(EXPECT_C23, res, c23.record, c23.modules)})
    return rows


def combo_rows():
    sys.path.insert(0, str(LD.D04))
    from cases.abstract_cases import cases
    cs = {c.cid: c for c in cases()}
    rows = []
    for cid in ("C17", "C18", "C19"):
        c = cs[cid]
        for m in ("B4", "B6"):
            res = run_method(m, c.modules, c.record)
            rows.append({"case": cid, "method": m, "before_action_cat": action_categories(res.actions), "after_action_cat": FX.fixed_action_categories(res),
                         "combination": FX.combination_status(res.csp)})
    return rows


# ── 공정 비교 ──
def variants(K1):
    ckd = next(m for m in K1 if m.module_id == "ckd04a")
    t2d = next(m for m in K1 if m.module_id == "t2d04a")
    others = [m for m in K1 if m.module_id not in ("ckd04a", "t2d04a")]
    merged = Module("t2d_ckd_merged", "0.2.0+merged", "MM:T2D", [replace(r, module_id="t2d_ckd_merged") for r in ckd.rules + t2d.rules],
                    [replace(c, module_id="t2d_ckd_merged") for c in t2d.constraints], scope="F3 변형: 같은 규칙을 한 모듈에")
    dx_copies = [replace(r, rule_id=r.rule_id + "_dx", conditions=tuple("dx_ckd" if x == "state:MM:CKD_PRESENT" else x for x in r.conditions))
                 for r in t2d.rules if "state:MM:CKD_PRESENT" in r.conditions]
    t2d_c = replace(t2d, version=t2d.version + "+readdx", rules=list(t2d.rules) + dx_copies)
    return {"split": others + [ckd, t2d], "merged": others + [merged], "readdx": others + [ckd, t2d_c]}


EXPECT_FAIR = {
    "F1_lab_layer": "검사 원 사건이 없는 사례에서는 변화 0",
    "F2_knowledge_copd_pe": "COPD·PE 변화는 ECOPD 상태(CX01–05) 또는 호흡곤란 악화(PX01)가 있는 사례에만",
    "F3_merged_I0_eq_split_I1": "DM·CKD 사례 전부에서 merged I0 행동 = split I1 행동",
    "F3_readdx_I0_eq_split_I1_when_dx": "dx_ckd 가 있는 사례에서 readdx I0 행동 = split I1 행동, DC03(dx 없음·지속 eGFR)만 다름",
    "F5_action_ontology": "행동 범주 변화 0(행동 정의 선행조건이 규칙 조건과 중복)",
    "F6_alert_display": "판단·행동 범주 동일, 경고 표시·보류만 다를 수 있음",
}


def fair_rows():
    base = list(C.core_modules())
    K = LD.k0_k1(base)
    V = variants(K["K1"])
    cs = [(cid, cat, rec) for cid, cat, rec, _e in __import__("cases_04a").cases()]
    rows = []
    k1_noont = LD.extend_03a(base) + LD.load_new_modules(with_action_constraints=False)
    copd_pe_k0 = [m for m in K["K0"] if m.module_id in ("copd", "pe")]
    copd_pe_k1 = [m for m in K["K1"] if m.module_id in ("copd", "pe")]
    for cid, cat, rec in cs:
        r2, _au, _reg, _x = L2.interpret(rec)
        has_lab = any(e.kind == "LAB" for e in rec.events)
        A = lambda mods, r, m="B6": FX.fixed_action_categories(run_method(m, mods, r))  # noqa: E731
        S = lambda mods, r, m="B6": {k: d.status for k, d in run_method(m, mods, r).decisions.items()}  # noqa: E731
        f1 = (A(V["split"], rec), A(V["split"], r2))
        f2 = (A(copd_pe_k0, r2), A(copd_pe_k1, r2), S(copd_pe_k0, r2), S(copd_pe_k1, r2))
        f3 = {"split_I0": A(V["split"], r2, "B1"), "split_I1": A(V["split"], r2), "merged_I0": A(V["merged"], r2, "B1"),
              "readdx_I0": A(V["readdx"], r2, "B1"), "readdx_I1": A(V["readdx"], r2)}
        f5 = (A(V["split"], r2), A(k1_noont, r2))
        b5, b3 = run_method("B5", V["split"], r2), run_method("B3", V["split"], r2)
        f6 = {"status_same": {k: d.status for k, d in b5.decisions.items()} == {k: d.status for k, d in b3.decisions.items()},
              "actions_same": FX.fixed_action_categories(b5) == FX.fixed_action_categories(b3),
              "alerts": [[sum(a[3] == "SHOWN" for a in b3.alerts), sum(a[3] == "HELD" for a in b3.alerts)],
                         [sum(a[3] == "SHOWN" for a in b5.alerts), sum(a[3] == "HELD" for a in b5.alerts)]]}
        k0dm = [m for m in K["K0"] if m.module_id == "t2d_ckd_pharmacotherapy"]
        dc05_fair = A(k0dm, r2) if cid == "DC05" else None
        rows.append({"case": cid, "category": cat, "has_raw_lab": has_lab,
                     "F1_changed": f1[0] != f1[1], "F1": f1,
                     "F2_changed": f2[0] != f2[1] or {k: v for k, v in f2[2].items()} != {k: f2[3][k] for k in f2[2] if k in f2[3]}, "F2": f2[:2],
                     "F3": f3, "F3_merged_eq": f3["merged_I0"] == f3["split_I1"], "F3_readdx_eq": f3["readdx_I0"] == f3["split_I1"],
                     "F5_changed": f5[0] != f5[1], "F6": f6, "DC05_K0_with_labs_v2": dc05_fair})
    return rows


def l5_rows():
    K = LD.k0_k1(list(C.core_modules()))["K1"]
    rows = []
    for cid, cat, rec, _e in __import__("cases_04a").cases():
        r2, audit, reg, _x = L2.interpret(rec)
        res = run_method("B6", K, r2)
        lits = {c: sorted(set(a.literals) | ({"rome_moderate_criteria_met"} if c in ("RR", "HR", "SAO2", "CRP", "DYSPNEA_VAS") else set()))
                for c, a in audit.items()}
        raw = {c: a.source_events for c, a in audit.items()}
        lv = FX.lab_levels(lits, K, res, lambda ids, rec=rec: L2.interpret(FX.strip_events(rec, ids))[0], lambda r: run_method("B6", K, r), raw)
        for c, v in lv.items():
            rows.append({"case": cid, "concept": c, "issues": audit[c].issues, **v})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    res = {}
    for name, fn in (("lab_defects.csv", lab_rows), ("c23_three_level.csv", c23_rows), ("action_combination.csv", combo_rows),
                     ("fair_comparison.csv", fair_rows), ("lab_l5.csv", l5_rows)):
        rows = fn()
        wcsv(out / name, rows)
        res[name] = len(rows)
    (out / "expectations_fixed.json").write_text(json.dumps({"EXPECT_C23": EXPECT_C23, "EXPECT_FAIR": EXPECT_FAIR,
                                                             "EXPECT_LAB": [(x[0], x[1], x[3], x[4]) for x in EXPECT_LAB]}, ensure_ascii=False, indent=1, default=str),
                                                 encoding="utf-8")
    (out / "DONE").write_text(json.dumps(res) + "\n", encoding="utf-8")
    print(res)


if __name__ == "__main__":
    main()

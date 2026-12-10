"""b19rv 집계: (1) 기존 F5_combo F0 와 사례별 동일성 (2) 상태별 근거 분포 (3) A~F 분류 (4) SUPPORTED 집중 분석.
사용: python -I analyze_rv.py <rv 출력 폴더 이름> [<기존 rows.jsonl>]
출력: metrics/<이름>_repro.json · <이름>_summary.json · <이름>_tables.md · <이름>_cases.csv(개념 ID·수치만)
정의(사전 고정 — 결과 보고 조정 금지):
  임상 지지 = EXACT·HIER·DATA_CC(환자 소견·검사) · 언급 = MENTION·MENTION_SUSPECTED(그 질환 자체의 기록 언급, 독립 임상 근거 아님)
  기준 = CRITERION(BASE-09 진단 기준 충족) · B05 = BASE-05 지지 소견 수(관측 중복 확인 불가 — 따로 셈)
  독립 관측 = 임상 지지의 고유 소견 수(n_sup_clin_uniq_f) — 같은 소견에 여러 출처 관계가 붙어도 1
  일반 소견 = GENERIC_SEEDS 또는 특이도 ic < 0.5(참고 기준, 엔진 기본 규칙 아님 — 0.3·0.7 민감도 함께)
  직접 = EXACT 이면서 일반 소견 아님, 또는 검사 유래(lab_derived) EXACT
  A 지식 없음(n_prof=0) · B 지식 있음·임상 지지 0 · C 임상 지지 있으나 일반/간접뿐(HIER·DATA_CC·일반 소견) · D 직접 임상 지지 · E 진단 기준 충족(CRITERION ≥1)
  F 반대 근거 ≥1(A~E 와 겹침 — 별도 표시)
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

A = Path(__file__).resolve().parents[1]
NAME = sys.argv[1]
OLD = Path(sys.argv[2]) if len(sys.argv) > 2 else A.parent / "b19_freq_20261206" / "outputs" / "F5_combo" / "rows.jsonl"
STATES = ["SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE", "NO_DOCTOR_JUDGMENT"]
CMP_KEYS = ["review", "alert_new", "confirm", "doctor_rank", "top10", "comp_rank", "comp_in_all", "comp_in_doctor", "n_cand_all", "n_cand_ranked", "trace"]


def load(p):
    return {r["id"]: r for r in (json.loads(x) for x in Path(p).read_text().splitlines()) if "error" not in r}


def is_generic(s, thr):
    return s.get("generic_seed") or (s.get("ic") is not None and s["ic"] < thr)


def classify(rv, thr=0.5):
    if rv.get("n_prof", 0) == 0:
        return "A"
    sup = rv.get("support", [])
    clin = [s for s in sup if s["m"] in ("EXACT", "HIER", "DATA_CC")]
    if rv.get("n_sup_crit", 0) > 0:
        return "E"
    direct = [s for s in clin if s["m"] == "EXACT" and (not is_generic(s, thr) or s.get("lab_derived"))]
    if direct:
        return "D"
    if clin:
        return "C"
    return "B"


def q(xs):
    xs = sorted(xs)
    if not xs:
        return "-"
    return f"{statistics.median(xs):g} [{xs[len(xs) // 4]:g}–{xs[(3 * len(xs)) // 4]:g}]"


def main():
    new, old = load(A / "outputs" / NAME / "rows.jsonl"), load(OLD)
    # (1) 재현성
    rep = {"n_new": len(new), "n_old": len(old), "ids_equal": set(new) == set(old), "diff": defaultdict(list)}
    for i in sorted(set(new) & set(old)):
        for k in CMP_KEYS:
            a, b = new[i].get(f"F0_{k}"), old[i].get(f"F0_{k}")
            if json.loads(json.dumps(a)) != json.loads(json.dumps(b)):
                rep["diff"][k].append(i)
        sa, sb = new[i].get("F0_sig") or {}, old[i].get("F0_sig") or {}
        for k in sorted(set(sa) | set(sb)):
            if json.loads(json.dumps(sa.get(k))) != json.loads(json.dumps(sb.get(k))):
                rep["diff"][f"sig.{k}"].append(i)
    rep["diff"] = {k: v for k, v in rep["diff"].items()}
    rep["n_cases_any_diff"] = len({i for v in rep["diff"].values() for i in v})
    rep["identical"] = rep["ids_equal"] and rep["n_cases_any_diff"] == 0
    (A / "metrics" / f"{NAME}_repro.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))

    # (2)~(4)
    rows = []
    for i, r in sorted(new.items()):
        rv = r["F0_rv"]
        st = rv["state"]
        sup = rv.get("support", [])
        clin = [s for s in sup if s["m"] in ("EXACT", "HIER", "DATA_CC")]
        uniq = {s["f"]: s for s in clin}
        n_u = len(uniq)
        gen5 = [s for s in uniq.values() if is_generic(s, 0.5)]
        direct = [s for s in uniq.values() if s["m"] == "EXACT" and (not is_generic(s, 0.5) or s.get("lab_derived"))]
        unex = rv.get("unexplained", [])
        unex_sig = [u for u in unex if not u["generic_seed"] and u["ic"] >= 0.5]
        alt_ex = {a: v for a, v in (rv.get("alt_explain") or {}).items() if v}
        matched = any(r.get("F0_comp_in_doctor") or [])
        rows.append({
            "id": i, "state": st, "doctor_matches_final": matched, "consistent": r.get("consistent"),
            "h_kind": rv.get("h_kind"), "n_prof": rv.get("n_prof", 0), "n_rel_total": rv.get("n_rel_total", 0),
            "n_sup_all": rv.get("n_sup_all", 0), "n_clin_items": len(clin), "n_clin_indep": n_u,
            "n_clin_eid": rv.get("n_sup_clin_uniq_eid", 0),
            "n_exact": sum(s["m"] == "EXACT" for s in uniq.values()), "n_hier": sum(s["m"] == "HIER" for s in uniq.values()),
            "n_datacc": sum(s["m"] == "DATA_CC" for s in uniq.values()), "n_lab_derived": sum(bool(s.get("lab_derived")) for s in uniq.values()),
            "n_generic": len(gen5), "n_direct": len(direct),
            "n_mention": rv.get("n_sup_mention", 0), "n_mention_eid": rv.get("n_sup_mention_uniq_eid", 0),
            "n_crit": rv.get("n_sup_crit", 0), "n_b05": rv.get("n_sup_b05", 0),
            "n_oppose": len(rv.get("oppose", [])), "oppose_kinds": "|".join(sorted({o["why"] for o in rv.get("oppose", [])})),
            "n_numeric": sum((rv.get("numeric_kinds") or {}).values()), "n_numeric_lab": (rv.get("numeric_kinds") or {}).get("LAB", 0),
            "n_lab_dir_gt1": len(rv.get("lab_dir_gt1", [])),
            "n_unexpl": len(unex), "n_unexpl_sig": len(unex_sig), "n_alt_explaining": len(alt_ex),
            "h_rank": rv.get("h_rank"), "alt_ranks": "|".join(str(x) for x in rv.get("alt_ranks", [])),
            "n_prof_strong": rv.get("n_prof_strong", 0), "n_strong_unasked": rv.get("n_strong_unasked", 0),
            "n_strong_present": rv.get("n_strong_present", 0), "n_strong_absent": rv.get("n_strong_absent", 0),
            "n_present_findings": rv.get("n_present_findings", 0), "n_labs": rv.get("n_labs", 0),
            "n_questions": rv.get("n_questions", 0), "confirm": rv.get("confirm"), "alert_new": rv.get("alert_new"),
            "cls": classify(rv) if st != "NO_DOCTOR_JUDGMENT" else "N/A",
            "cls_thr03": classify(rv, 0.3) if st != "NO_DOCTOR_JUDGMENT" else "N/A",
            "cls_thr07": classify(rv, 0.7) if st != "NO_DOCTOR_JUDGMENT" else "N/A",
            "only_mention": n_u == 0 and rv.get("n_sup_crit", 0) == 0 and rv.get("n_sup_b05", 0) == 0 and rv.get("n_sup_mention", 0) > 0,
            "only_hier": n_u > 0 and all(s["m"] == "HIER" for s in uniq.values()),
            "only_generic": n_u > 0 and len(gen5) == n_u,
        })
    with open(A / "metrics" / f"{NAME}_cases.csv", "w", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    S = {}
    by = defaultdict(list)
    for x in rows:
        by[x["state"]].append(x)
    S["state_counts"] = {s: len(by[s]) for s in STATES}
    S["per_state"] = {}
    for s in STATES:
        xs = by[s]
        if not xs:
            continue
        n = len(xs)
        S["per_state"][s] = {
            "n": n,
            "cls": dict(sorted(Counter(x["cls"] for x in xs).items())),
            "cls_thr03": dict(sorted(Counter(x["cls_thr03"] for x in xs).items())),
            "cls_thr07": dict(sorted(Counter(x["cls_thr07"] for x in xs).items())),
            "F_oppose_ge1": sum(x["n_oppose"] > 0 for x in xs),
            "clin_indep_0": sum(x["n_clin_indep"] == 0 for x in xs),
            "clin_indep_1": sum(x["n_clin_indep"] == 1 for x in xs),
            "clin_indep_ge2": sum(x["n_clin_indep"] >= 2 for x in xs),
            "zero_without_mention(clin0&crit0&b05 0)": sum(x["n_clin_indep"] == 0 and x["n_crit"] == 0 and x["n_b05"] == 0 for x in xs),
            "only_mention": sum(x["only_mention"] for x in xs),
            "has_mention": sum(x["n_mention"] > 0 for x in xs),
            "only_generic": sum(x["only_generic"] for x in xs),
            "only_hier": sum(x["only_hier"] for x in xs),
            "has_direct": sum(x["n_direct"] > 0 for x in xs),
            "has_lab_derived_or_lab_numeric": sum(x["n_lab_derived"] > 0 or x["n_lab_dir_gt1"] > 0 for x in xs),
            "has_crit": sum(x["n_crit"] > 0 for x in xs),
            "unexpl_sig_ge1": sum(x["n_unexpl_sig"] > 0 for x in xs),
            "unexpl_sig_ge1_no_alt_explaining": sum(x["n_unexpl_sig"] > 0 and x["n_alt_explaining"] == 0 for x in xs),
            "alt_explaining_but_h_ranked_higher": sum(x["n_alt_explaining"] > 0 for x in xs),
            "strong_unasked_ge1": sum(x["n_strong_unasked"] > 0 for x in xs),
            "questions_ge1": sum(x["n_questions"] > 0 for x in xs),
            "alert_new": sum(bool(x["alert_new"]) for x in xs),
            "confirm": sum(bool(x["confirm"]) for x in xs),
            "doctor_matches_final": sum(x["doctor_matches_final"] for x in xs),
            "median_iqr": {k: q([x[k] for x in xs]) for k in ("n_prof", "n_rel_total", "n_clin_items", "n_clin_indep", "n_exact", "n_hier", "n_datacc", "n_direct",
                                                             "n_generic", "n_mention", "n_crit", "n_oppose", "n_numeric", "n_unexpl", "n_unexpl_sig",
                                                             "n_strong_unasked", "n_present_findings", "n_questions")},
        }
    # 최종 진단 일치 여부별(같은 정의: 의사 판단 집합에 정답 성분 포함) — '잘못된 판단' 아님
    S["by_state_x_match"] = {s: {"match": sum(x["doctor_matches_final"] for x in by[s]), "nomatch": sum(not x["doctor_matches_final"] for x in by[s])} for s in STATES if by[s]}
    S["by_cls_x_match"] = {c: {"match": sum(x["doctor_matches_final"] for x in rows if x["cls"] == c), "nomatch": sum(not x["doctor_matches_final"] for x in rows if x["cls"] == c)}
                           for c in sorted({x["cls"] for x in rows})}
    S["insufficient_h_kind"] = dict(Counter(x["h_kind"] for x in by["INSUFFICIENT"]))
    (A / "metrics" / f"{NAME}_summary.json").write_text(json.dumps(S, ensure_ascii=False, indent=1))
    print(json.dumps({"repro_identical": rep["identical"], "n_diff_cases": rep["n_cases_any_diff"], "diff_keys": {k: len(v) for k, v in rep["diff"].items()}}, ensure_ascii=False))
    print(json.dumps(S, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

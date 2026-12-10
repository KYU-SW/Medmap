"""EXP-DO-04 비교 실험(합성 + 공개 비환자 지식만). 실데이터 없음 — 첫 동작으로 실데이터 차단 가드 설치.

사용: ~/ai_env/bin/python -I evaluation/run_comparison.py --out outputs/run_<ts> [--quick]
산출(전부 이 스크립트가 생성, 보고서 숫자는 report.py 가 이 파일들에서 계산):
  E1 extraction.csv   사례 × 추출 전략(A, B1·B2·B3 깊이 제한, C, D, E) 구조·의미 보존 지표
  E2 methods.csv      사례 × 비교군(B0~B7) 판단·행동·보류·경고·충돌 유형·시간 + B1 대비 변화와 원인 태그
  E3 alerts.csv       사례 × 경고 처리(NAIVE, B1 RAW, A 표시 묶음, B 중복 제거, C 비적용 차단, D 논증 보류, 모두 보류 가짜 정책) + 안전 점검
  E4 tms.csv          증분 vs 전체 재계산(사례 갱신 + 무작위 60 seed × 3 갱신) 동일성·재계산 규칙 비율·시간
  E5 maintenance.csv  유지보수 변경 실험 A~F
  E6 scaling.csv      규모(모듈 수 × 모듈당 규칙 수)별 시간·메모리·논증·공격·제약 수
  E7 knowledge_vs_algorithm.csv  지식 확장(K0 03A 지식 / K1 + 담당 D 모듈) × 알고리즘 효과 분리
  run_meta.json, DONE
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import sys
import time
import tracemalloc
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"     # 이 실행기는 합성 전용 — 실데이터 실행 경로 자체가 없다
import _common as C  # noqa: E402  (02A·02B 실데이터 차단 가드 설치)

from cases.abstract_cases import E, M, R, REC, cases, t  # noqa: E402
from md04 import alerts as AL  # noqa: E402
from md04.activation import run_per_module  # noqa: E402
from md04.pipeline import METHODS, run_method, summary  # noqa: E402
from md04.rulegraph import build_graph, extract  # noqa: E402
from md04.tms import TMS  # noqa: E402

STRATS = [("A", None), ("B", 1), ("B", 2), ("B", 3), ("C", None), ("D", None), ("E", None)]


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list, tuple, set)) else v)
                        for k, v in r.items()})


def all_cases():
    """(사례 id, 모듈, 기록, 출처 구분) — 추상 합성 + 03A COPD/PE 합성 시나리오 + 담당 D 모듈 사례(있으면)."""
    out = [(c.cid, c.modules, c.record, "ABSTRACT") for c in cases()]
    from md04.adapter03a import record_from_kg
    store, _ = C.core03a()
    mods = list(C.core_modules())
    for sid, s in sorted(C.scenarios03a().items()):
        out.append((f"P03A-{sid}", mods, record_from_kg(store, C.kg_of(s, store)), "COPD_PE_03A"))
    out += d_module_cases()
    return out


def d_module_cases():
    p = ROOT / "evaluation" / "d_module_cases.py"
    if not p.exists():
        return []
    import importlib.util
    spec = importlib.util.spec_from_file_location("d_module_cases", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return [(cid, mods, rec, "GUIDELINE_MODULE_D") for cid, mods, rec in mod.cases()]


def _claims_b5(mods, rec, extraction, depth=None):
    r = run_method("B5", mods, rec, extraction=extraction, depth=depth or 2, measure_memory=True)
    return r


# ── E1 ──
def e1_extraction(cs):
    rows = []
    for cid, mods, rec, kind in cs:
        full = _claims_b5(mods, rec, "A")
        g = build_graph(mods)
        per = run_per_module(mods, rec)
        merged = type(next(iter(per.values())))()
        for r in per.values():
            merged.rules.update(r.rules)
        fg = g.stats()
        for s, d in STRATS:
            name = s if d is None else f"B{d}"
            t0 = time.perf_counter()
            res = _claims_b5(mods, rec, s, d)
            el = time.perf_counter() - t0
            gs = res.graph_stats
            # 의미 보존: 전체 그래프 결과와 결론 상태 비교(전체에서 정의된 결론만)
            keys = sorted(set(full.claims))
            diff = [k for k in keys if res.claims.get(k, "ABSENT_FROM_SUBGRAPH") != full.claims[k]]
            dec_diff = [m for m in full.decisions if full.decisions[m].status != res.decisions[m].status]
            from md04.pipeline import action_categories
            act_diff = sorted(set(action_categories(full.actions).items()) ^ set(action_categories(res.actions).items()))
            # 필요한 반박 누락: 전체에서 성립(또는 보류)한 결론을 공격하는 규칙 중 부분 그래프에 없는 것
            ev_full = [k for k, v in full.established.items() if v]
            ev_kept = [k for k in ev_full if res.established.get(k)]
            rows.append({"case": cid, "kind": kind, "strategy": name, "nodes_full": fg["nodes"], "edges_full": fg["edges"], "rules_full": fg["rules"],
                         "nodes": gs["nodes"], "edges": gs["edges"], "rules": gs["rules"], "executable_rules": gs["executable_rules"],
                         "established_full": len(ev_full), "established_preserved": len(ev_kept),
                         "claims_compared": len(keys), "claims_changed": len(diff), "changed_claims": diff,
                         "attack_full": full.af_stats["attacks"], "attack_sub": res.af_stats["attacks"],
                         "attack_count_diff": full.af_stats["attacks"] - res.af_stats["attacks"],
                         "decision_changed": dec_diff, "action_changed": [list(x) for x in act_diff],
                         "seconds": round(el, 6), "peak_kib": round(res.peak_kib, 1)})
    return rows


# ── E2 ──
CAUSE = {"B2": ("B1", "INTEGRATION"), "B3": ("B2", "ACCESS_SCOPE"), "B4": ("B2", "REASONING_CONSTRAINT"), "B5": ("B3", "REASONING_ARGUMENT"),
         "B6": ("B5", "REASONING_CONSTRAINT_IN_ARGUMENT"), "B7": ("B6", "INCREMENTAL(같아야 함)")}


def b0_summary(cid, rec_kind):
    if rec_kind != "COPD_PE_03A":
        return None
    from md03a.integration import integrate_m3, run_modules
    store, mis = C.core03a()
    s = C.scenarios03a()[cid.split("-", 1)[1]]
    kg = C.kg_of(s, store)
    t0 = time.perf_counter()
    a = run_modules(store, mis, kg)
    m3 = integrate_m3(store, kg, a, mis)
    return {"status": {m: a[m].assessment_status for m in sorted(a)}, "disposition": dict(sorted(m3["dispositions"].items())),
            "actions": {}, "held": [], "alerts_shown": len(m3["alerts"]), "alerts_held": 0,
            "conflict_types": sorted({c.get("type", "?") if isinstance(c, dict) else "?" for c in m3["conflicts"]}),
            "seconds": time.perf_counter() - t0, "note": "03A M3 GROUPED 경고(질병 단위) — 단위가 달라 경고 수는 직접 비교 금지"}


def b7_summary(mods, rec):
    t0 = time.perf_counter()
    tms = TMS(list(mods), rec)
    el = time.perf_counter() - t0
    claims = tms.claims()
    acts = {c: {"ACCEPTED": "RECOMMENDED", "UNDECIDED": "UNDECIDED_REVIEW", "REJECTED": "REJECTED_BY_ARGUMENT"}.get(s, s)
            for c, s in claims.items() if c.startswith("do:")}
    return {"actions": dict(sorted(acts.items())), "seconds": el, "claims": claims}


def e2_methods(cs):
    rows = []
    for cid, mods, rec, kind in cs:
        res = {}
        b0 = b0_summary(cid, kind)
        if b0:
            rows.append({"case": cid, "kind": kind, "method": "B0", **b0, "diff_vs_ref": None, "cause": "BASELINE_03A_R1"})
        for m in METHODS:
            r = run_method(m, mods, rec)
            res[m] = summary(r)
            res[m]["seconds"] = r.seconds
            res[m]["claims"] = r.claims
        b7 = b7_summary(mods, rec)
        b6_claims = res["B6"]["claims"]
        b7_same = all(b7["claims"].get(k) == v for k, v in b6_claims.items() if k in b7["claims"])
        for m in METHODS:
            ref = CAUSE.get(m)
            diff = None
            if ref:
                a, b = res[ref[0]], res[m]
                diff = {k: [a[k], b[k]] for k in ("status", "action_cat", "held", "alerts_shown", "alerts_held") if a[k] != b[k]}
            rows.append({"case": cid, "kind": kind, "method": m, "status": res[m]["status"], "disposition": res[m]["disposition"],
                         "actions": res[m]["actions"], "held": res[m]["held"], "review": res[m]["review"], "alerts_shown": res[m]["alerts_shown"],
                         "alerts_held": res[m]["alerts_held"], "conflict_types": res[m]["conflict_types"], "graph": res[m]["graph"],
                         "af": res[m]["af"], "seconds": round(res[m]["seconds"], 6), "diff_vs_ref": diff or None,
                         "action_cat": res[m]["action_cat"],
                         "cause": (("DISPLAY_POLICY(경고 표시·보류만)" if not ({"status", "action_cat"} & set(diff)) else ref[1]) if ref and diff
                                   else ("NO_CHANGE" if ref else "REFERENCE"))})
        rows.append({"case": cid, "kind": kind, "method": "B7", "actions": b7["actions"], "seconds": round(b7["seconds"], 6),
                     "diff_vs_ref": None if b7_same else "B7_NE_B6_ON_SHARED_CLAIMS",
                     "cause": "INCREMENTAL(같아야 함)", "note": "B7 은 추출 없이 통합 규칙 전체를 성분 분할 — B6 와 공통 결론 상태 비교"})
    return rows


# ── E3 ──
def e3_alerts(cs):
    rows = []
    for cid, mods, rec, kind in cs:
        b1 = run_method("B1", mods, rec)
        b5 = run_method("B5", mods, rec)
        from md04.merge import integrate
        im = integrate(mods).modules
        naive = AL.naive_units(im, rec)
        u1 = AL.units(im, rec, b1.established)
        rejected = {k for k, v in b5.established.items() if not v}
        all_rule_keys = {f"{m.module_id}/{r.rule_id}" for m in im for r in m.rules}
        rej = {k for k in all_rule_keys if k not in b5.established and k not in b5.held and b1.established.get(k)}
        u5 = AL.units(im, rec, b5.established, b5.held, rej | rejected)
        u_allhold = AL.units(im, rec, {}, {k for k, v in b1.established.items() if v})
        base = {"case": cid, "kind": kind}
        cnt = lambda us, s="SHOWN": sum(1 for u in us if u["state"] == s)  # noqa: E731
        for pol, us, disp in (("NAIVE_IGNORE_CONDITIONS", naive, b1.dispositions), ("B1_RAW", u1, b1.dispositions),
                              ("D_ARGUMENT_HOLD(B5)", u5, b5.dispositions), ("SHAM_ALL_HOLD", u_allhold, b1.dispositions)):
            sf = AL.safety(u1, us, b5.claims, b1.dispositions, disp, rec)
            rows.append({**base, "policy": pol, "units_shown": cnt(us), "units_held": cnt(us, "HELD"), "units_rejected": cnt(us, "REJECTED"),
                         "display_groups(A)": AL.display_grouping(us), "dedup_units(B)": AL.dedup(us), **sf,
                         "safety_pass": sf["important_lost"] == 0 and sf["candidates_wrongly_removed"] == 0 and sf["unknown_treated_as_evidence"] == 0})
        rows.append({**base, "policy": "C_NONAPPLICABLE_BLOCKED", "units_shown": cnt(naive) - cnt(u1), "note": "NAIVE − B1_RAW(같은 단위)"})
        rows.append({**base, "policy": "E_CLINICAL_APPROPRIATENESS", "units_shown": None, "note": "NOT_EVALUABLE(전문가 검토 없음)"})
    return rows


# ── E4 ──
def _rand_case(seed):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_md04 import _rand_case as rc
    return rc(seed)


def e4_tms(n_seeds):
    rows = []
    for seed in range(n_seeds):
        mods, rec, upd = _rand_case(seed)
        t0 = time.perf_counter()
        tms = TMS(mods, rec)
        t_init = time.perf_counter() - t0
        for k, u in enumerate(upd):
            t1 = time.perf_counter()
            tms.add_events(u)
            t_inc = time.perf_counter() - t1
            t2 = time.perf_counter()
            full = TMS(mods, tms.record)
            t_full = time.perf_counter() - t2
            lg = tms.log[-1]
            rows.append({"seed": seed, "update": k, "equal_claims": tms.claims() == full.claims(), "equal_established": tms.established() == full.established(),
                         "recomputed_rules": lg["recomputed_rules"], "total_rules": len(tms.rules), "recomputed_components": lg["recomputed_components"],
                         "total_components": lg["total_components"], "t_incremental": round(t_inc, 6), "t_full": round(t_full, 6), "t_init": round(t_init, 6),
                         "history_entries": sum(len(v) for v in tms.history.values())})
    for c in cases():
        if not c.updates:
            continue
        tms = TMS(c.modules, c.record)
        for desc, evs in c.updates:
            if not evs:
                continue
            tms.add_events(evs)
            full = TMS(c.modules, tms.record)
            rows.append({"seed": c.cid, "update": desc, "equal_claims": tms.claims() == full.claims(),
                         "equal_established": tms.established() == full.established(), "recomputed_rules": tms.log[-1]["recomputed_rules"],
                         "total_rules": len(tms.rules), "history": {k: v for k, v in tms.history.items()}})
    return rows


# ── E5 ──
def _case_modules():
    return {c.cid: {m.module_id for m in c.modules} for c in cases()}


def _regress(mods_before, mods_after, rec):
    a = {m: summary(run_method(m, mods_before, rec)) for m in ("B3", "B5", "B6")}
    b = {m: summary(run_method(m, mods_after, rec)) for m in ("B3", "B5", "B6")}
    return {m: {k: [a[m][k], b[m][k]] for k in ("status", "actions", "held") if a[m][k] != b[m][k]} for m in a}


def _rule_diff(m0, m1):
    k0 = {(r.module_id, r.rule_id, r.content_key(), r.status, r.source) for r in m0.rules}
    k1 = {(r.module_id, r.rule_id, r.content_key(), r.status, r.source) for r in m1.rules}
    return len(k0 ^ k1)


def e5_maintenance():
    from dataclasses import replace
    code_hash = hashlib.sha256(b"".join(p.read_bytes() for p in sorted((ROOT / "md04").glob("*.py")))).hexdigest()
    cmap = _case_modules()
    base = {c.cid: c for c in cases()}
    X = base["C01"].modules[0]
    Y = base["C01"].modules[1]
    rec = REC([E("e1", "s_shared"), E("e2", "t_lab_neg", kind="LAB"), E("e3", "c_low_pretest"), E("e4", "s_y_only")])
    exps = []
    Z = M("Z", "Z", [R("z1", ("s_shared",), "cue:Z"), R("z2", ("s_z",), "do:z")])
    exps.append(("A_ADD_MODULE", [X, Y], [X, Y, Z], "Z"))
    X2 = replace(X, version="1.1")
    X2.rules = [replace(r, conditions=("c_other",)) if r.rule_id == "x_weak" else r for r in X.rules]
    exps.append(("B_MODIFY_RULE", [X, Y], [X2, Y], "X"))
    X3 = replace(X, version="1.2")
    X3.rules = [replace(r, source=(("id", "SYN-v2"), ("note", "출처 버전 변경(합성)"))) if r.rule_id == "x_cue" else r for r in X.rules]
    exps.append(("C_SOURCE_VERSION_CHANGE", [X, Y], [X3, Y], "X"))
    X4 = replace(X, version="1.3")
    X4.rules = [replace(r, status="DEPRECATED") if r.rule_id == "x_lab" else r for r in X.rules]
    exps.append(("D_DEPRECATE_RULE", [X, Y], [X4, Y], "X"))
    X5 = replace(X, version="1.4", concept_map={"s_shared": "STD:S1"})
    Y5 = replace(Y, version="1.4", concept_map={"s_shared": "STD:S1"})
    exps.append(("E_SHARED_CONCEPT_CHANGE", [X, Y], [X5, Y5], "X,Y"))
    rows = []
    for name, before, after, changed in exps:
        tms = TMS(list(before), rec)
        t0 = time.perf_counter()
        for m in after:
            if m not in before:
                tms.replace_module(m)
        t_inc = time.perf_counter() - t0
        t1 = time.perf_counter()
        full = TMS(list(after), rec)
        t_full = time.perf_counter() - t1
        ch = set(changed.split(","))
        changed_rel = sum(_rule_diff(b, a) for b in before for a in after if a.module_id == b.module_id and a is not b) + sum(
            len(a.rules) for a in after if a.module_id not in {b.module_id for b in before})
        reg = _regress(before, after, rec)
        rerun_modules = sorted({m.module_id for m in after if m.module_id in ch or any(
            {x.lstrip("-") for r in m.rules for x in r.premises + r.conditions} & {x.lstrip("-") for mm in after if mm.module_id in ch for r in mm.rules
                                                                                  for x in r.premises + r.conditions + (r.conclusion,)} for _ in [0])})
        tests = sorted(c for c, ms in cmap.items() if ms & ch)
        rows.append({"experiment": name, "changed_modules": changed, "engine_code_changes": 0, "engine_code_sha256": code_hash[:16],
                     "changed_knowledge_relations": changed_rel, "modules_to_rerun": rerun_modules, "affected_cases(tests)": tests,
                     "regression_diffs": {k: v for k, v in reg.items() if v}, "incremental_equals_full": tms.claims() == full.claims(),
                     "t_incremental": round(t_inc, 6), "t_full": round(t_full, 6), "recomputed_rules_last": tms.log[-1]["recomputed_rules"],
                     "total_rules": len(tms.rules), "stale_knowledge_reused": False})
    # F 환자 정보 하나 갱신
    tms = TMS([X, Y], rec)
    t0 = time.perf_counter()
    tms.add_events([E("u1", "s_y_only", "ABSENT", available_at=t(-1))])
    t_inc = time.perf_counter() - t0
    t1 = time.perf_counter()
    full = TMS([X, Y], tms.record)
    rows.append({"experiment": "F_PATIENT_UPDATE", "changed_modules": "-", "engine_code_changes": 0, "engine_code_sha256": code_hash[:16],
                 "changed_knowledge_relations": 0, "modules_to_rerun": ["Y"], "incremental_equals_full": tms.claims() == full.claims(),
                 "t_incremental": round(t_inc, 6), "t_full": round(time.perf_counter() - t1, 6), "recomputed_rules_last": tms.log[-1]["recomputed_rules"],
                 "total_rules": len(tms.rules)})
    return rows


# ── E6 ──
def gen_scale(n_mod, n_rule, seed, shared_frac=0.2, conflict_frac=0.1):
    rnd = random.Random(seed)
    shared = [f"sh{i}" for i in range(max(2, n_rule // 5))]
    mods, evs = [], []
    for i in range(n_mod):
        mid = f"M{i}"
        own = [f"{mid}_s{j}" for j in range(n_rule)]
        rules = []
        for j in range(n_rule):
            p = rnd.choice(shared) if rnd.random() < shared_frac else rnd.choice(own)
            cond = (rnd.choice(own),) if rnd.random() < 0.3 else ()
            if rnd.random() < conflict_frac:
                concl = rnd.choice(["do:a", "-do:a", "do:b"])
            else:
                concl = rnd.choice([f"cue:{mid}", f"weak:{mid}", f"{mid}_m{rnd.randint(0, 3)}"])
            rules.append(R(f"r{j}", (p,), concl, cond=cond))
        mods.append(M(mid, mid, rules, cons=[{"id": "K", "type": "MUTEX", "actions": ["do:a", "do:b"]}] if i == 0 else ()))
        evs += [E(f"{mid}_e{k}", x, rnd.choice(["PRESENT", "PRESENT", "ABSENT", "PENDING"])) for k, x in enumerate(rnd.sample(own, max(1, n_rule // 4)))]
    evs += [E(f"sh_e{k}", x) for k, x in enumerate(shared[:2])]
    return mods, REC(evs)


def e6_scaling(grid, seeds):
    rows = []
    for n_mod, n_rule in grid:
        for seed in range(seeds):
            mods, rec = gen_scale(n_mod, n_rule, seed)
            for m in ("B1", "B3", "B5", "B6"):
                r = run_method(m, mods, rec, measure_memory=True)
                rows.append({"modules": n_mod, "rules_per_module": n_rule, "seed": seed, "method": m, "seconds": round(r.seconds, 6),
                             "peak_kib": round(r.peak_kib, 1), "graph_rules": r.graph_stats.get("rules"), "graph_nodes": r.graph_stats.get("nodes"),
                             "arguments": r.af_stats.get("arguments"), "attacks": r.af_stats.get("attacks"),
                             "preferred": r.af_stats.get("preferred_extensions"), "truncated": r.af_stats.get("truncated"),
                             "constraints": r.csp.n_constraints if r.csp else None})
            tracemalloc.start()
            t0 = time.perf_counter()
            tms = TMS(mods, rec)
            t_full = time.perf_counter() - t0
            t1 = time.perf_counter()
            tms.add_events([E("upd", "sh0", "ABSENT", available_at=t(-1))])
            t_inc = time.perf_counter() - t1
            _c, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            rows.append({"modules": n_mod, "rules_per_module": n_rule, "seed": seed, "method": "B7_TMS", "seconds": round(t_full, 6),
                         "t_incremental": round(t_inc, 6), "peak_kib": round(peak / 1024, 1), "recomputed_rules": tms.log[-1]["recomputed_rules"],
                         "graph_rules": len(tms.rules), "components": len(tms.comps)})
    return rows


# ── E7 ──
def e7_knowledge_vs_algorithm():
    rows = []
    d = d_module_cases()
    d_mods = d[0][1] if d else []
    from md04.adapter03a import record_from_kg
    store, _ = C.core03a()
    k0 = list(C.core_modules())
    for sid, s in sorted(C.scenarios03a().items()):
        rec = record_from_kg(store, C.kg_of(s, store))
        for kname, mods in (("K0_03A", k0), ("K1_03A+D", k0 + [m for m in d_mods if m.module_id not in {x.module_id for x in k0}])):
            if kname == "K1_03A+D" and not d_mods:
                continue
            for m in ("B1", "B3", "B5", "B6"):
                sm = summary(run_method(m, mods, rec))
                rows.append({"case": sid, "knowledge": kname, "method": m, "status_copd_pe": {k: v for k, v in sm["status"].items() if k in ("copd", "pe")},
                             "actions": sm["actions"], "held": sm["held"]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    meta = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "argv": sys.argv[1:], "python": sys.version.split()[0],
            "md04_sha256": hashlib.sha256(b"".join(p.read_bytes() for p in sorted((ROOT / "md04").glob("*.py")))).hexdigest(),
            "cases_sha256": hashlib.sha256((ROOT / "cases" / "abstract_cases.py").read_bytes()).hexdigest(), "realdata": "NONE"}
    cs = all_cases()
    meta["n_cases"] = {k: sum(1 for c in cs if c[3] == k) for k in sorted({c[3] for c in cs})}
    steps = [("extraction.csv", lambda: e1_extraction(cs)), ("methods.csv", lambda: e2_methods(cs)), ("alerts.csv", lambda: e3_alerts(cs)),
             ("tms.csv", lambda: e4_tms(10 if a.quick else 60)), ("maintenance.csv", e5_maintenance),
             ("scaling.csv", lambda: e6_scaling([(2, 10), (4, 10)] if a.quick else [(2, 10), (4, 10), (8, 10), (4, 40), (8, 40), (16, 20), (16, 40)],
                                                 1 if a.quick else 3)),
             ("knowledge_vs_algorithm.csv", e7_knowledge_vs_algorithm)]
    meta["steps"] = {}
    for name, fn in steps:
        s0 = time.perf_counter()
        rows = fn()
        write_csv(out / name, rows)
        meta["steps"][name] = {"rows": len(rows), "seconds": round(time.perf_counter() - s0, 2)}
        print(f"{name}: {len(rows)} rows {time.perf_counter() - s0:.1f}s", flush=True)
    meta["seconds"] = round(time.time() - t0, 2)
    (out / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "DONE").write_text("ok\n", encoding="utf-8")


if __name__ == "__main__":
    main()

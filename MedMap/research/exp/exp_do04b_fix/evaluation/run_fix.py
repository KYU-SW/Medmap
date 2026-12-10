"""EXP-DO-04B-FIX 회귀 실행기(합성 전용, 실데이터 경로 없음).
S1 기존·신규 사례(04B S1 과 같은 91개, 04A 사례는 labs_v3): FIX-B0 대 FIX-B6s(캐시 없음 / 모든 사례 공유 캐시) / FIX-INC, 그리고 04B-B0 대 FIX-B0(수정이 바꾼 사례)
S2 무작위 그래프 480(04B 격자 8 × seed 0~59): FIX-B0 대 B6s(공유 캐시)·INC
S3 증분 시나리오(04B S4 와 같은 구성 + 기록 정정·철회·가용 시점 정정): 증분 = 전체
S4 실제 지식(04A K1) 사례 처리 시간: 04B-B0 / FIX-B0 / 04B-B6s / FIX-B6s(COLD·WARM 중앙값) — FIX 추가 비용 확인용
사용: ~/ai_env/bin/python -I evaluation/run_fix.py --out outputs/run_<ts>
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.D04B / "evaluation"))
import run_04b as RB  # noqa: E402  (04B 사례·격자 재사용)
import cases_04a as CA  # noqa: E402
import cases_04b as CB  # noqa: E402
from md04b import engine as EN, compare as CP  # noqa: E402
from md04a import labs as LB  # noqa: E402
from md04bfix import labs_v3 as L3, kb_fix as KF, engine_fix as EF, compare_fix as CF  # noqa: E402

FIX_METHODS = ("04B-B6s",)


def wcsv(path, rows):
    RB.wcsv(path, rows)


def fix_case_sets():
    """run_04b.case_sets 와 같은 사례·순서, 04A 사례만 labs_v3 로 해석(나머지는 원 기록 그대로 — FixRecord 로 감쌈)."""
    out = []
    K = RB.k1()
    for cid, cat, rec, _ in CA.cases():
        out.append(("04A", cid, K, L3.interpret(rec)[0], rec))
    for st, cid, mods, rec in RB.case_sets():
        if st == "04A":
            continue
        out.append((st, cid, mods, rec, rec))
    order = {(s, c): i for i, (s, c, *_x) in enumerate(RB.case_sets())}
    return sorted(out, key=lambda x: order[(x[0], x[1])])


def s1():
    rows = []
    shared = {}
    stores = {}
    old_sets = {(s, c): r for s, c, m, r in RB.case_sets()}
    for st, cid, mods, rec, raw in fix_case_sets():
        key = id(mods)
        if key not in stores:
            s = KF.KnowledgeStore(mods, {"labs_spec": LB.spec()})
            stores[key] = (s, KF.build_kb(s))
        store, kb = stores[key]
        b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
        row = {"set": st, "case": cid, "total": b0.total}
        for m in FIX_METHODS:
            x = EF.evaluate(kb, store, rec, m, cache={})[0]
            xs = EF.evaluate(kb, store, rec, m, cache=shared)[0]
            row[f"{m[-3:]}_diff"] = sorted(CF.compare(b0, x))
            row[f"{m[-3:]}_shared_cache_diff"] = sorted(CF.compare(b0, xs))
            row[f"{m[-3:]}_class"] = CF.classify(CF.compare(b0, x))
            row[f"{m[-3:]}_selected"] = x.selected
            row[f"{m[-3:]}_fact_calls"] = x.fact_calls
            row[f"{m[-3:]}_fallback"] = x.fallback
        xi = EF.evaluate_inc(kb, store, rec, EF.IncFixState())[0]
        row["INC_diff"] = sorted(CF.compare(b0, xi))
        # 04B-B0(수정 전 전체 그래프) 대 FIX-B0: 수정이 바꾼 판단(행동 범주는 04B 평가용 보정 기준)
        old = EN.evaluate(EN.build_kb(mods), old_sets[(st, cid)], "04B-B0")
        d = CP.compare(old, b0)
        row["old_B0_vs_fix_B0"] = sorted(d)
        row["fix_final_vs_old_eval_actions"] = None if b0.final_actions == RB.FX.fixed_action_categories(old) else \
            [RB.FX.fixed_action_categories(old), b0.final_actions]
        row["action_safety"] = {a: s for a, (s, _) in b0.action_safety.items() if s != "FEASIBLE"}
        rows.append(row)
    return rows


def s2(seeds=60):
    rows = []
    shared = {}
    for gi, g in enumerate(RB.GRID):
        for seed in range(seeds):
            mods, rec = CB.random_graph(seed, **g)
            store = KF.KnowledgeStore(mods)
            kb = KF.build_kb(store)
            b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
            x = EF.evaluate(kb, store, rec, "04B-B6s", cache=shared)[0]
            xi = EF.evaluate_inc(kb, store, rec, EF.IncFixState())[0]
            rows.append({"grid": gi, "seed": seed, "B6s_diff": sorted(CF.compare(b0, x)), "INC_diff": sorted(CF.compare(b0, xi)),
                         "B6s_fallback": x.fallback, "cache_hits": x.cache_hits, "fact_calls": x.fact_calls,
                         "non_feasible_actions": sum(1 for s, _ in b0.action_safety.values() if s != "FEASIBLE")})
    return rows


def s3():
    from cases.abstract_cases import E, M, R, REC, t
    scen = []
    mx = M("X", "X", [R("x1", ("s1",), "cue:X"), R("x2", ("s2",), "cue:X"), R("x3", ("s3",), "do:a", exc=("ex",))])
    my = M("Y", "Y", [R("y1", ("u1",), "cue:Y"), R("y2", ("u2",), "do:b")])
    base = [E("a", "s1"), E("b", "s2"), E("c", "s3"), E("d", "u1")]
    upd = lambda evs, eid, **kw: [replace(e, **kw) if e.event_id == eid else e for e in evs]  # noqa: E731

    def prov(evs, eid, **kv):
        return [replace(e, provenance=tuple(sorted({**dict(e.provenance), **kv}.items()))) if e.event_id == eid else e for e in evs]
    scen.append(("INC-ADD", [mx, my], [base, base + [E("n1", "u2", available_at=t(-1))]]))
    scen.append(("INC-RETRACT-ONE", [mx, my], [base, base + [E("r1", "s1", "ABSENT", available_at=t(-1))]]))
    scen.append(("INC-RETRACT-ALL", [mx, my], [base, base + [E("r1", "s1", "ABSENT", available_at=t(-1)), E("r2", "s2", "ABSENT", available_at=t(-1))]]))
    scen.append(("INC-EXCEPTION", [mx, my], [base, base + [E("x", "ex", available_at=t(-1))]]))
    scen.append(("INC-DIAGNOSIS", [mx, my], [base, base + [E("dx", "dx:X", kind="DIAGNOSIS", available_at=t(-1))]]))
    scen.append(("FIX-RETRACTED-FLAG", [mx, my], [base, prov(base, "a", retracted="true"), prov(prov(base, "a", retracted="true"), "b", retracted="true")]))
    scen.append(("FIX-SUPERSEDE", [mx, my], [base, base + [E("a2", "s1", "ABSENT", provenance=(("supersedes", "a"),))]]))
    scen.append(("FIX-AVAILABLE-CORRECTED", [mx, my], [base, upd(base, "c", available_at=t(30)), base]))
    scen.append(("FIX-DOCUMENTED-AFTER", [mx, my], [base, prov(base, "d", documented_at=t(10).isoformat())]))
    scen.append(("FIX-SOURCE-ONLY", [mx, my], [base, upd(base, "a", source_doc="docB")]))
    for seed in range(20):
        mods, rec = CB.random_graph(seed, **RB.GRID[1])
        atoms = sorted({x.lstrip("-") for m in mods for r in m.rules for x in r.premises})
        rnd = random.Random(seed)
        steps, cur = [list(rec.events)], list(rec.events)
        for k in range(3):
            cur = cur + [E(f"u{seed}_{k}", rnd.choice(atoms), rnd.choice(["PRESENT", "ABSENT"]), available_at=t(-1))]
            steps.append(cur)
        scen.append((f"RND-{seed}", mods, steps))
    rows = []
    for name, mods, steps in scen:
        store = KF.KnowledgeStore(mods)
        kb = KF.build_kb(store)
        st = EF.IncFixState()
        for k, evs in enumerate(steps):
            rec = REC(evs)
            t0 = time.perf_counter()
            xi = EF.evaluate_inc(kb, store, rec, st)[0]
            ti = time.perf_counter() - t0
            t1 = time.perf_counter()
            b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
            tb = time.perf_counter() - t1
            d = CF.compare(b0, xi)
            rows.append({"scenario": name, "step": k, "equal_B0": not d, "diff": sorted(d), **st.log, "t_inc": round(ti, 6), "t_full_B0": round(tb, 6)})
    # 시점 변경·지식 변경(같은 버전 문자열)
    store = KF.KnowledgeStore([mx, my])
    kb = KF.build_kb(store)
    st = EF.IncFixState()
    EF.evaluate_inc(kb, store, REC(base), st)
    late = REC(base + [E("late", "u2", available_at=t(30))])
    r1 = EF.evaluate_inc(kb, store, late, st)[0]
    r2 = EF.evaluate_inc(kb, store, late.at(t(60)), st)[0]
    rows.append({"scenario": "INC-ASOF", "step": 0, "equal_B0": not CF.compare(EF.evaluate(kb, store, late.at(t(60)), "04B-B0")[0], r2), **st.log,
                 "note": f"판단 시점 이후 사건 미사용(이동 전): {r1.claims.get('do:b') != 'ACCEPTED'}"})
    mx2 = replace(mx, rules=[replace(r, status="DEPRECATED") if r.rule_id == "x2" else r for r in mx.rules])          # 버전 문자열 그대로
    store2 = KF.KnowledgeStore([mx2, my])
    r3 = EF.evaluate_inc(kb, store2, REC(base), st)[0]
    rows.append({"scenario": "INC-KNOWLEDGE-CHANGE-SAME-VERSION", "step": 0,
                 "equal_B0": not CF.compare(EF.evaluate(KF.build_kb(store2), store2, REC(base), "04B-B0")[0], r3), **st.log})
    return rows


def s4(reps=5):
    rows = []
    K = RB.k1()
    store = KF.KnowledgeStore(K, {"labs_spec": LB.spec()})
    kb_fix = KF.build_kb(store)
    kb_old = EN.build_kb(K)
    recs = [(c, L3.interpret(r)[0], RB.L2.interpret(r)[0]) for c, _, r, _ in CA.cases()]
    for name, fn in (("04B-B0", lambda r_fix, r_old, cache: EN.evaluate(kb_old, r_old, "04B-B0")),
                     ("FIX-B0", lambda r_fix, r_old, cache: EF.evaluate(kb_fix, store, r_fix, "04B-B0")),
                     ("04B-B6s", lambda r_fix, r_old, cache: EN.evaluate(kb_old, r_old, "04B-B6s", cache=cache)),
                     ("FIX-B6s", lambda r_fix, r_old, cache: EF.evaluate(kb_fix, store, r_fix, "04B-B6s", cache=cache))):
        cold, warm = [], []
        for _ in range(reps):
            cache = {}
            t0 = time.perf_counter()
            for _c, rf, ro in recs:
                fn(rf, ro, cache)
            cold.append(time.perf_counter() - t0)
            t0 = time.perf_counter()
            for _c, rf, ro in recs:
                fn(rf, ro, cache)
            warm.append(time.perf_counter() - t0)
        rows.append({"method": name, "cases": len(recs), "reps": reps, "cold_median_s": round(statistics.median(cold), 6),
                     "warm_median_s": round(statistics.median(warm), 6)})
    rows.append({"method": "knowledge_hash_seconds(load_only)", "cases": len(K), "reps": 1, "cold_median_s": round(store.hash_seconds, 6)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    meta = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "synthetic_only": True}
    summary = {}
    for name, fn in (("s1_semantic", s1), ("s2_random480", s2), ("s3_incremental", s3), ("s4_performance", s4)):
        t0 = time.perf_counter()
        rows = fn()
        wcsv(out / f"{name}.csv", rows)
        summary[name] = {"rows": len(rows), "seconds": round(time.perf_counter() - t0, 2)}
        print(name, summary[name], flush=True)
    meta["summary"] = summary
    (out / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "DONE").write_text("ok\n")


if __name__ == "__main__":
    main()

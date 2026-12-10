"""04B-TEMPORAL 평가 실행기(합성 전용). 사용: ~/ai_env/bin/python -I evaluation/run_temporal.py --out outputs/run_<ts>
R1 필수 반례(scenarios_t) — 단계별 TEMP-B0 대 B1(04B-FIX 증분)·TEMP-B2~B5, 고정 기대
R2 04B-FIX 회귀: FIX 캐시 반례 17(기본→변경) + 기존·신규 사례 91(단일 시점) — TEMP 방식 대 TEMP-B0, 그리고 TEMP-B0 대 FIX-B0(시간 정책 변경 효과)
R3 고정 seed 다단계 무작위(프로필 8 × seed 20 × 6시점)
R4 결함 주입 9종(평가 코드에서 mock.patch 로만 — 정상 코드에 주입 기능 없음)
R5 성능: 같은 다단계 입력에서 재계산 비율·처리시간·메모리·캐시 크기
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
import tracemalloc
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.D04B / "evaluation"))
sys.path.insert(0, str(_paths.FIX / "evaluation"))
import run_04b as RB  # noqa: E402
import cases_04b as CB  # noqa: E402
from cases.abstract_cases import M, R as RULE  # noqa: E402
from md04bfix import kb_fix as KF, engine_fix as EF, scenarios as FSC  # noqa: E402
from mdtemp import scenarios_t as SC, pipeline_t as PT, inc_t as IT, compare_t as CT, record_t as RT, timecond as TC  # noqa: E402

MODES = IT.MODES


def raw(pid, as_of, evs):
    return SimpleNamespace(patient_id=pid, as_of=as_of, events=tuple(evs))


def check(r, rec, exp):
    bad = []
    for k, v in exp.items():
        kind, key = k.split(":", 1)
        got = {"fact": lambda: rec.fact(key).value, "claim": lambda: r.claims.get(key), "final": lambda: r.final_actions.get(key),
               "safety": lambda: (r.action_safety.get(key) or (None,))[0]}[kind]()
        ok = (got != v[1:]) if isinstance(v, str) and v.startswith("!") else got == v
        if not ok:
            bad.append([k, v, got])
    return bad


def reuse_ok(log, want):
    rc, sel = log.get("recomputed_rules"), log.get("selected")
    return {"ALL": rc == 0, "PARTIAL": rc is not None and 0 < rc < sel, "NONE": log.get("reused_rules") == 0}[want]


def stores_kbs():
    st = {k: KF.KnowledgeStore(m, {"time_spec": ts}) for k, (m, ts) in ((k, SC.kb_spec(k)) for k in ("main", "v2", "cond", "unsup"))}
    return st, {k: KF.build_kb(s) for k, s in st.items()}


def run_scenarios(modes=MODES, with_b1=True):
    stores, kbs = stores_kbs()
    rows = []
    for c in SC.cases():
        states = {m: IT.TempState() for m in modes}
        b1 = EF.IncFixState()
        for i, st in enumerate(c["steps"]):
            kb, store = kbs[st["kb"]], stores[st["kb"]]
            rec = PT.interpret(raw(st["events"][0].patient_id, SC.t(st["at"]), st["events"]), SC.kb_spec(st["kb"])[1])
            b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
            row = {"case": c["id"], "step": i, "at": st["at"], "expect_fail": check(b0, rec, st["expect"])}
            if with_b1:
                x1 = EF.evaluate_inc(kb, store, rec, b1)[0]
                row["B1_diff"], row["B1_recomputed"], row["B1_selected"] = sorted(CT.compare(b0, x1)), b1.log.get("recomputed_rules"), b1.log.get("selected")
            for m in modes:
                x = IT.evaluate(kb, store, rec, states[m], m, st["scope"])[0]
                want = st["reuse"].get(m) if isinstance(st["reuse"], dict) else st["reuse"]
                row[m] = {"diff": sorted(CT.compare(b0, x)), "expect_fail": check(x, rec, st["expect"]), "recomputed": states[m].log.get("recomputed_rules"),
                          "selected": states[m].log.get("selected"), "reset": states[m].log.get("reset_reason"),
                          "reuse_want": want, "reuse_ok": None if want is None else reuse_ok(states[m].log, want)}
            rows.append(row)
    return rows


def summarize_scen(rows, modes=MODES):
    s = {"steps": len(rows), "B0_expect_fail": sum(bool(r["expect_fail"]) for r in rows)}
    for m in modes:
        s[m] = {"diff_steps": sum(bool(r[m]["diff"]) for r in rows), "expect_fail": sum(bool(r[m]["expect_fail"]) for r in rows),
                "reuse_expect_fail": [[r["case"], r["step"]] for r in rows if r[m]["reuse_ok"] is False]}
    if "B1_diff" in rows[0]:
        s["B1"] = {"diff_steps": sum(bool(r["B1_diff"]) for r in rows)}
    return s


# ── R2 FIX 회귀 ───────────────────────────────────────────────────────────────────────────
def fix_regression():
    out = {"cache_cases": [], "cases91": []}
    store = KF.KnowledgeStore(FSC.kb_modules())
    kb = KF.build_kb(store)
    for cid, desc, base, chg, (pid, as_of), exp in FSC.cache_cases():
        rb = PT.interpret(raw("P1", FSC.T0, base))
        rc = PT.interpret(raw(pid, as_of, chg))
        b0 = EF.evaluate(kb, store, rc, "04B-B0")[0]
        row = {"id": cid, "desc": desc}
        for m in MODES:
            st = IT.TempState()
            IT.evaluate(kb, store, rb, st, m)
            row[m] = sorted(CT.compare(b0, IT.evaluate(kb, store, rc, st, m)[0]))
        out["cache_cases"].append(row)
    import run_fix as RF
    stores = {}
    for sname, cid, mods, rec, rawrec in RF.fix_case_sets():
        if id(mods) not in stores:
            s = KF.KnowledgeStore(mods)
            stores[id(mods)] = (s, KF.build_kb(s))
        s, k = stores[id(mods)]
        trec = PT.interpret(raw(rawrec.patient_id, rawrec.as_of, rawrec.events)) if sname == "04A" else RT.as_temporal(rec)
        b0t = EF.evaluate(k, s, trec, "04B-B0")[0]
        b0f = EF.evaluate(k, s, rec, "04B-B0")[0]
        row = {"set": sname, "case": cid, "TEMP_B0_vs_FIX_B0": sorted(CT.compare(b0f, b0t)),
               "time_uncertain_events": len(getattr(trec, "uncertain_reasons", {}))}
        for m in MODES:
            row[m] = sorted(CT.compare(b0t, IT.evaluate(k, s, trec, IT.TempState(), m)[0]))
        out["cases91"].append(row)
    return out


# ── R3 다단계 무작위 ──────────────────────────────────────────────────────────────────────
PROFILES = {"static": dict(grid=1, late=0.0), "few": dict(grid=1, late=0.1), "some": dict(grid=1, late=0.4), "most": dict(grid=1, late=0.8),
            "timecond": dict(grid=1, late=0.2, tc=True), "independent": dict(grid=0, late=0.4), "connected": dict(grid=2, late=0.4),
            "corrections": dict(grid=1, late=0.3, corr=True)}
STEPS = 6


def multistep(seed, profile):
    p = PROFILES[profile]
    mods, rec = CB.random_graph(seed, **RB.GRID[p["grid"]])
    rnd = random.Random(seed * 101 + len(profile))
    T0 = rec.as_of
    evs = []
    for e in rec.events:
        if rnd.random() < p["late"]:
            k = rnd.randint(1, STEPS - 1)
            e = replace(e, available_at=T0 + timedelta(hours=k) - timedelta(minutes=rnd.choice([0, 1, 30])), observed_at=e.observed_at)
        evs.append(e)
    if p.get("corr"):
        for e in list(evs):
            r = rnd.random()
            if r < 0.1:
                evs = [prov_set(x, retracted="true", retracted_at=(T0 + timedelta(hours=rnd.randint(1, STEPS - 1))).isoformat()) if x is e else x for x in evs]
            elif r < 0.2 and e.status in ("PRESENT", "ABSENT"):
                at = T0 + timedelta(hours=rnd.randint(1, STEPS - 1))
                evs.append(replace(e, event_id=e.event_id + "_corr", status="ABSENT" if e.status == "PRESENT" else "PRESENT", available_at=at,
                                   observed_at=e.observed_at, source_event_key=None, provenance=(("supersedes", e.event_id),)))
    spec = []
    if p.get("tc"):
        atoms = sorted({e.concept for e in evs})[:4]
        for i, a in enumerate(atoms):
            spec.append({"literal": f"tc:r{i}", "kind": "VALID_WITHIN_LAST" if i % 2 else "DURATION_SINCE_FIRST", "anchor": a, "hours": rnd.choice([1, 2, 3])})
        mods = list(mods) + [M("TC", "TC", [RULE(f"tc{i}", (s["literal"],), f"cue:TC{i % 2}") for i, s in enumerate(spec)])]
    return mods, spec, rec.patient_id, T0, evs


def prov_set(e, **kv):
    return replace(e, provenance=tuple(sorted({**dict(e.provenance), **kv}.items())))


def run_multistep(seeds=20, modes=MODES, profiles=tuple(PROFILES), timing=True):
    rows = []
    for prof in profiles:
        for seed in range(seeds):
            mods, spec, pid, T0, evs = multistep(seed, prof)
            store = KF.KnowledgeStore(mods, {"time_spec": spec})
            kb = KF.build_kb(store)
            states = {m: IT.TempState() for m in modes}
            b1 = EF.IncFixState()
            for k in range(STEPS):
                rec = PT.interpret(raw(pid, T0 + timedelta(hours=k), evs), spec)
                t = time.perf_counter()
                b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
                tb0 = time.perf_counter() - t
                t = time.perf_counter()
                x1 = EF.evaluate_inc(kb, store, rec, b1)[0]
                tb1 = time.perf_counter() - t
                row = {"profile": prof, "seed": seed, "step": k, "total": b0.total, "B0_t": tb0, "B1_t": tb1, "B1_diff": sorted(CT.compare(b0, x1)),
                       "B1_recomputed": b1.log.get("recomputed_rules"), "B1_selected": b1.log.get("selected")}
                for m in modes:
                    t = time.perf_counter()
                    x = IT.evaluate(kb, store, rec, states[m], m)[0]
                    row[m] = {"t": time.perf_counter() - t, "diff": sorted(CT.compare(b0, x)), **{kk: states[m].log.get(kk) for kk in
                              ("recomputed_rules", "reused_rules", "selected", "components", "components_recomputed", "components_reused_without_signature",
                               "signature_calls", "changed_concepts", "cache_entries", "reset_reason", "fallback_full", "t_select", "t_worklist", "t_signature",
                               "t_merge_output", "t_safety_output")}}
                rows.append(row)
    return rows


def summarize_multi(rows, modes=MODES):
    out = {}
    for prof in PROFILES:
        rs = [r for r in rows if r["profile"] == prof and r["step"] > 0]
        if not rs:
            continue
        d = {"steps": len(rs), "B1_diff_steps": sum(bool(r["B1_diff"]) for r in rs),
             "B1_recompute_per_total": sum(r["B1_recomputed"] for r in rs) / sum(r["total"] for r in rs),
             "B1_recompute_per_selected": sum(r["B1_recomputed"] for r in rs) / max(1, sum(r["B1_selected"] for r in rs)),
             "B0_median_ms": 1000 * statistics.median(r["B0_t"] for r in rs), "B1_median_ms": 1000 * statistics.median(r["B1_t"] for r in rs)}
        for m in modes:
            d[m] = {"diff_steps": sum(bool(r[m]["diff"]) for r in rs),
                    "recompute_per_total": sum(r[m]["recomputed_rules"] for r in rs) / sum(r["total"] for r in rs),
                    "recompute_per_selected": sum(r[m]["recomputed_rules"] for r in rs) / max(1, sum(r[m]["selected"] for r in rs)),
                    "steps_zero_recompute": sum(r[m]["recomputed_rules"] == 0 for r in rs),
                    "median_ms": 1000 * statistics.median(r[m]["t"] for r in rs),
                    "signature_calls": sum(r[m]["signature_calls"] for r in rs),
                    "comp_reused_without_signature": sum(r[m]["components_reused_without_signature"] for r in rs),
                    "max_cache_entries": max(r[m]["cache_entries"] for r in rs), "resets_or_fallback": sum(bool(r[m]["reset_reason"] or r[m]["fallback_full"]) for r in rs)}
        out[prof] = d
    return out


# ── R4 결함 주입 ──────────────────────────────────────────────────────────────────────────
def _no_scope(rec, scope):
    return ("ANY",)


def _never_reset(p, sc, kb, rec):
    return "" if p is None or rec.as_of >= p["as_of"] else "AS_OF_BACKWARD"


_sel_memo = {}


def _stale_select(kb, crec):
    k = crec.patient_id
    if k not in _sel_memo:
        _sel_memo[k] = EN_select(kb, crec)
    return _sel_memo[k]


def EN_select(kb, crec):
    from md04b import engine as EN
    return EN.select_closure(kb, crec)


def _changed_no_derived(prev, rec, contents):
    keep = {k: v for k, v in contents.items() if not k.startswith(("DER:", "TIME:"))}
    old = {k: v for k, v in prev["contents"].items() if not k.startswith(("DER:", "TIME:"))}
    p2 = dict(prev, contents=old)
    return ORIG_CHANGED(p2, rec, keep)


ORIG_CHANGED = IT.changed_concepts
ORIG_EVAL_TC = TC.evaluate


def _changed_no_boundary(prev, rec, contents):
    keep = {k: v for k, v in contents.items() if not k.startswith("TIME:")}
    old = {k: v for k, v in prev["contents"].items() if not k.startswith("TIME:")}
    return ORIG_CHANGED(dict(prev, contents=old, points=[]), rec, keep)


def _tc_no_expiry(rec, spec):
    out = ORIG_EVAL_TC(rec, spec)
    for lit, st in out.items():
        if st.reason.startswith("EXPIRED"):
            out[lit] = TC.TimeState(lit, "PRESENT", st.parents, None, True, "WITHIN_LAST(돌연변이)", st.since)
    return out


def _no_khash(kb, store):
    return kb, ""


def injections():
    far = datetime(1900, 1, 1, tzinfo=timezone.utc)
    return {
        "F1 시간 경계 무효화 제거(작업 목록·시간 파생 내용 비교 무시)": [mock.patch.object(IT, "changed_concepts", _changed_no_boundary)],
        "F2 미래 기록 차단 제거": [mock.patch.object(RT, "is_future", lambda t, a: False)],
        "F3 정정 시점 검사 제거": [mock.patch.object(RT, "correction_known", lambda t, a: t != "INVALID" and t is not None)],
        "F4 철회 시점 검사 제거": [mock.patch.object(RT, "retraction_applies", lambda ra, a: True)],
        "F5 파생 근거 무효화 제거": [mock.patch.object(IT, "changed_concepts", _changed_no_derived)],
        "F6 환자·방문 구분 제거": [mock.patch.object(IT, "scope_of", _no_scope), mock.patch.object(IT, "reset_reason", _never_reset)],
        "F7 새 규칙 선택 갱신 제거": [mock.patch.object(IT, "select", _stale_select)],
        "F8 시간 조건 만료 무시": [mock.patch.object(TC, "evaluate", _tc_no_expiry)],
        "F9 지식 내용 해시 검사 제거": [mock.patch.object(IT, "ensure_current", _no_khash), mock.patch.object(IT, "reset_reason", _never_reset),
                                  mock.patch.object(IT, "cache_key", lambda kb, mode, sc, rk, fp: ("K", mode, sc, rk, fp))],
    }, far


def run_injections():
    inj, _ = injections()
    out = {}
    for name, patches in inj.items():
        _sel_memo.clear()
        for p in patches:
            p.start()
        try:
            rows = run_scenarios(modes=("TEMP-B4",), with_b1=False)
            ms = run_multistep(seeds=3, modes=("TEMP-B4",), profiles=("timecond", "corrections", "some"))
        finally:
            for p in patches:
                p.stop()
        det = {"scenario_diff": sum(bool(r["TEMP-B4"]["diff"]) for r in rows), "scenario_expect_fail": sum(bool(r["TEMP-B4"]["expect_fail"]) for r in rows),
               "scenario_reuse_fail": sum(r["TEMP-B4"]["reuse_ok"] is False for r in rows), "random_diff": sum(bool(r["TEMP-B4"]["diff"]) for r in ms)}
        det["detected"] = bool(det["scenario_diff"] or det["scenario_expect_fail"] or det["random_diff"] or
                               any(r["TEMP-B4"]["reuse_ok"] is False for r in rows if r["case"] in ("S14", "S15", "S28", "S29", "S30")))
        det["cases"] = sorted({r["case"] for r in rows if r["TEMP-B4"]["diff"] or r["TEMP-B4"]["expect_fail"]})
        out[name] = det
    return out


# ── R5 메모리 ─────────────────────────────────────────────────────────────────────────────
def memory():
    out = {}
    for name in ("04B-B0", "TEMP-B2", "TEMP-B4"):
        tracemalloc.start()
        if name == "04B-B0":
            for seed in range(5):
                mods, spec, pid, T0, evs = multistep(seed, "some")
                s = KF.KnowledgeStore(mods, {"time_spec": spec})
                kb = KF.build_kb(s)
                for k in range(STEPS):
                    EF.evaluate(kb, s, PT.interpret(raw(pid, T0 + timedelta(hours=k), evs), spec), "04B-B0")
        else:
            run_multistep(seeds=5, modes=(name,), profiles=("some",))
        out[name] = round(tracemalloc.get_traced_memory()[1] / 1024, 1)
        tracemalloc.stop()
    out["note"] = "peak KiB(tracemalloc, 시간 측정과 분리). TEMP 행은 B0·B1 도 함께 실행된 run_multistep 안 측정이라 상한값"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    meta = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "synthetic_only": True}
    for name, fn in (("r1_scenarios", run_scenarios), ("r2_fix_regression", fix_regression), ("r3_multistep", run_multistep),
                     ("r4_injection", run_injections), ("r5_memory", memory)):
        t = time.perf_counter()
        res = fn()
        (out / f"{name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        meta[name] = round(time.perf_counter() - t, 1)
        print(name, meta[name], flush=True)
    summ = {"r1": summarize_scen(json.loads((out / "r1_scenarios.json").read_text())),
            "r3": summarize_multi(json.loads((out / "r3_multistep.json").read_text()))}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "run_meta.json").write_text(json.dumps(meta, indent=1))
    (out / "DONE").write_text("ok\n")


if __name__ == "__main__":
    main()

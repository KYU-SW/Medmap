"""PHASE B 대규모 성능(추상 합성 그래프 — 의학 지식 아님). 구성은 실행 전 고정(2026-11-27, 아래 SIZE·STRUCT·CHANGE).
방법: PERF-B0 전체(04B-B0, 규칙 ≤ 1,100 에서만), PERF-B1 B6s 매 시점, PERF-B2 04B-FIX 증분, PERF-B3 TEMP-B3(R2 기록), PERF-B4 TEMP-B3 + 관리 비용 최적화(opt).
모든 방법 = 같은 R2 파이프라인 기록·지식·행동 안전 정책·근거 출력. 정확성: 매 단계 B6s(04B 에서 B0 와 의미 동일 확인됨) 와 비교, B0 를 돌린 구성은 B0 와도 비교.
시간: 방법별 독립 상태로 단계 순서 실행. 반복 R 회(작은 구성 3, 큰 구성 1). 평가 1회 상한 LIMIT_S 초(SIGALRM) — 초과는 TIMEOUT 기록, 그 방법의 남은 단계 생략.
사용: ~/ai_env/bin/python -I evaluation/perf.py --out outputs/perf_<ts> [--only SIZE|STRUCT|CHANGE] [--smoke]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import zlib
import signal
import sys
import time
import tracemalloc
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
import cases_04b as CB  # noqa: E402
from cases.abstract_cases import M, R as RULE  # noqa: E402
from md04.tms import _uf_components  # noqa: E402
from md04b import engine as EN  # noqa: E402
from md04bfix import kb_fix as KF, engine_fix as EF  # noqa: E402
from mdtemp import compare_t as CT, inc_t as IT  # noqa: E402
from mdr2 import pipeline_r2 as P2, inc_r2 as I2  # noqa: E402

STRUCTS = {"A": dict(density="sparse", shared=0.02, cross=0.0, chain=0, exc_rate=0.05, contra_rate=0.05),
           "B": dict(density="medium", shared=0.2, cross=0.1, chain=0, exc_rate=0.1, contra_rate=0.1),
           "C": dict(density="medium", shared=0.2, cross=0.3, chain=0, exc_rate=0.1, contra_rate=0.1),
           "D": dict(density="dense", shared=0.5, cross=0.4, chain=0, exc_rate=0.1, contra_rate=0.1),
           "E": dict(density="medium", shared=0.2, cross=0.1, chain=0, exc_rate=0.3, contra_rate=0.3),
           "F": dict(density="medium", shared=0.2, cross=0.1, chain=6, exc_rate=0.1, contra_rate=0.1)}
SIZES = {"S100": (2, 50), "S500": (8, 60), "S1000": (16, 60), "S3000": (32, 100), "S6000": (64, 100), "S10000": (100, 100)}
FRAC = {"T-B": 0.01, "T-C": 0.05, "T-D": 0.10, "T-E": 0.25, "T-F": 0.50}
# 실행 전 고정 구성: (그룹, 크기, 구조, 변화 유형, seed 목록)
SIZE = [("SIZE", s, "B", ch, [0, 1]) for s in ("S100", "S500", "S1000", "S3000") for ch in ("T-A", "T-C", "T-F")] + \
       [("SIZE", "S6000", "B", ch, [0]) for ch in ("T-A", "T-C", "T-F")] + [("SIZE", "S10000", "B", "T-A", [0])]
STRUCT = [("STRUCT", "S1000", st, ch, [0, 1]) for st in "ACDEF" for ch in ("T-A", "T-C", "T-E")]
CHANGE = [("CHANGE", "S1000", "B", ch, [0, 1]) for ch in ("T-B", "T-D", "T-E", "T-G", "T-H", "T-I", "T-J", "T-K", "T-L")] + \
         [("CHANGE", "S3000", "B", ch, [0]) for ch in ("T-B", "T-G", "T-H", "T-K")]
METHODS = ("PERF-B0", "PERF-B1", "PERF-B2", "PERF-B3", "PERF-B4")
STEPS = 3
LIMIT_S = 600


class Timeout(Exception):
    pass


def _alarm(_s, _f):
    raise Timeout()


def raw(pid, as_of, evs):
    return SimpleNamespace(patient_id=pid, as_of=as_of, events=tuple(evs))


def build(size, struct, change, seed):
    n_mod, rp = SIZES[size]
    mods, rec = CB.random_graph(seed, n_mod=n_mod, rules_per=rp, **STRUCTS[struct])
    mods = list(mods)
    T0, pid = rec.as_of, rec.patient_id
    rnd = random.Random(seed * 7919 + zlib.crc32(change.encode()) % 1000)      # v2: 고정 해시(v1 은 hash() — 프로세스마다 달라 재현 불가)
    base = list(rec.events)
    N = len(base)
    known = {e.concept for e in base}
    pool = sorted({a for m in mods for r in m.rules for a in (x.lstrip("-") for x in r.premises + r.conditions) if a not in known})
    rnd.shuffle(pool)
    spec = []
    steps = [list(base)]
    stores = None
    cur = list(base)

    def at(k):
        return T0 + timedelta(hours=k) - timedelta(minutes=1)

    def add(k, atoms):
        return [replace(base[0], event_id=f"n{k}_{i}", concept=a, status="PRESENT", available_at=at(k), observed_at=at(k), source_event_key=None,
                        provenance=()) for i, a in enumerate(atoms)]

    def corr(k, n):
        cands = [e for e in cur if e.status in ("PRESENT", "ABSENT") and not e.event_id.endswith("_c")]
        pick = rnd.sample(cands, min(n, len(cands)))
        return [replace(e, event_id=e.event_id + f"_c{k}", status="ABSENT" if e.status == "PRESENT" else "PRESENT", available_at=at(k),
                        source_event_key=None, provenance=(("supersedes", e.event_id),)) for e in pick]

    note = ""
    for k in range(1, STEPS):
        new = []
        if change in FRAC:
            n = max(1, math.ceil(FRAC[change] * N))
            if change == "T-B":
                new = add(k, pool[:n])
            else:
                new = add(k, pool[:n // 2]) + corr(k, n - n // 2)
            pool = pool[n:]
        elif change == "T-H":
            n = max(1, math.ceil(0.05 * N))
            rs = rnd.sample([e for e in cur if not e.provenance], min(n, len(cur)))
            ids = {e.event_id for e in rs}
            cur = [replace(e, provenance=(("retracted", "true"), ("retracted_at", at(k).isoformat()))) if e.event_id in ids else e for e in cur]
            new = corr(k, n)
        elif change == "T-I":
            plain = EF.usable_record(P2.interpret(raw(pid, T0, base)))
            kb0 = EN.build_kb(mods)
            sel = {kb0.rules[i].module_id for i in EN.select_closure(kb0, EN.CountingRecord(plain))}
            idle = [m for m in mods if m.module_id not in sel]
            if idle and k == 1:
                atoms = sorted({x.lstrip("-") for r in idle[0].rules[:3] for x in r.premises + r.conditions})
                new = add(k, [a for a in atoms if a not in known])
                note = f"activated_module={idle[0].module_id}"
            elif not idle:
                note = "NO_IDLE_MODULE"
        elif change == "T-J":
            use = {}
            for m in mods:
                for r in m.rules:
                    for x in r.premises + r.conditions:
                        use.setdefault(x.lstrip("-"), set()).add(m.module_id)
            shared = [a for a in pool if len(use.get(a, ())) >= 2][:max(1, N // 20)]
            if k == 1:
                new = add(k, shared)
            else:
                cur = [replace(e, provenance=(("retracted", "true"), ("retracted_at", at(k).isoformat()))) if e.event_id.startswith("n1_") else e for e in cur]
        elif change == "T-K":
            plain = EF.usable_record(P2.interpret(raw(pid, T0, base)))
            kb0 = EN.build_kb(mods)
            rules = [kb0.rules[i] for i in EN.select_closure(kb0, EN.CountingRecord(plain))]
            comps, _ = _uf_components(rules)
            big = max(comps.values(), key=len) if comps else []
            mb = {r.module_id for r in big}
            ok = [a for a in pool if all(r.module_id not in mb for m in mods for r in m.rules if a in {x.lstrip("-") for x in r.premises + r.conditions})]
            n = max(1, math.ceil(0.05 * N))
            new = add(k, ok[:n])
            pool = [a for a in pool if a not in ok[:n]]
            note = f"big_component_rules={len(big)} candidates={len(ok)}"
        elif change == "T-G" and k == 1:
            anchors = sorted(known)[:5]
            spec = [{"literal": f"tc:g{i}", "kind": "VALID_WITHIN_LAST", "anchor": a, "hours": 1} for i, a in enumerate(anchors)]
            mods.append(M("TC", "TC", [RULE(f"tc{i}", (s["literal"],), f"cue:TC{i}") for i, s in enumerate(spec)]))
        elif change == "T-L" and k == 1:
            m0 = mods[0]
            r0 = m0.rules[0]
            stores = {k: replace(m0, rules=[replace(r0, conditions=tuple(r0.conditions) + ("zz_new",))] + list(m0.rules[1:]))}
        cur = cur + new
        steps.append(list(cur))
    if change == "T-G":
        steps = [list(base) for _ in range(STEPS)]
    kstores = [KF.KnowledgeStore(mods, {"time_spec": spec}) for _ in range(STEPS)]
    if stores:
        for k in range(1, STEPS):
            kstores[k] = KF.KnowledgeStore([stores[1]] + mods[1:], {"time_spec": spec})
    changed = [0] + [len(set(steps[k]) ^ set(steps[k - 1])) for k in range(1, STEPS)]
    return {"pid": pid, "T0": T0, "steps": steps, "spec": spec, "kstores": kstores, "N": N, "changed_events": changed, "note": note}


def run_method(method, cfg, recs, kbs):
    st_t, st_f = IT.TempState(), EF.IncFixState()
    out = []
    for k, rec in enumerate(recs):
        store = cfg["kstores"][k]
        kb = kbs[k]
        signal.alarm(LIMIT_S)
        t = time.perf_counter()
        try:
            if method == "PERF-B0":
                r = EF.evaluate(kb, store, rec, "04B-B0")[0]
                log = {}
            elif method == "PERF-B1":
                r = EF.evaluate(kb, store, rec, "04B-B6s")[0]
                log = {}
            elif method == "PERF-B2":
                r = EF.evaluate_inc(kb, store, rec, st_f)[0]
                log = dict(st_f.log)
            else:
                r = I2.evaluate(kb, store, rec, st_t, "TEMP-B3", (), opt=(method == "PERF-B4"))[0]
                log = dict(st_t.log)
            dt = time.perf_counter() - t
            signal.alarm(0)
        except Timeout:
            out.append({"step": k, "status": "TIMEOUT", "t": LIMIT_S})
            break
        out.append({"step": k, "status": "OK", "t": dt, "res": r, "log": log, "timings": dict(r.timings)})
    signal.alarm(0)
    return out


def run_cfg(group, size, struct, change, seed, reps):
    cfg = build(size, struct, change, seed)
    t = time.perf_counter()
    recs = [P2.interpret(raw(cfg["pid"], cfg["T0"] + timedelta(hours=k), cfg["steps"][k]), cfg["spec"]) for k in range(STEPS)]
    t_interp = (time.perf_counter() - t) / STEPS
    kbs, t_kb = [], []
    for s in cfg["kstores"]:
        t = time.perf_counter()
        kbs.append(KF.build_kb(s))
        t_kb.append(time.perf_counter() - t)
    total = len(kbs[0].rules)
    methods = [m for m in METHODS if m != "PERF-B0" or total <= 1100]
    rows = []
    ref = {}
    for m in methods:
        times = {}
        for rep in range(reps):
            res = run_method(m, cfg, recs, kbs)
            for x in res:
                times.setdefault(x["step"], []).append(x["t"])
            if rep == 0:
                keep = res
        for x in keep:
            row = {"group": group, "size": size, "struct": struct, "change": change, "seed": seed, "method": m, "step": x["step"], "status": x["status"],
                   "total_rules": total, "events": cfg["N"], "changed_events": cfg["changed_events"][x["step"]], "note": cfg["note"],
                   "t_median": sorted(times[x["step"]])[len(times[x["step"]]) // 2], "t_min": min(times[x["step"]]), "t_max": max(times[x["step"]]),
                   "reps": len(times[x["step"]]), "t_interpret_per_step": t_interp, "t_kb_build": t_kb[x["step"]]}
            if x["status"] == "OK":
                r = x["res"]
                row.update({"selected": r.selected, "fired": r.fired, "fact_calls": r.fact_calls, "arg_rules": getattr(r, "arg_rules", None),
                            "fallback": r.fallback, "log": {k: v for k, v in x["log"].items() if not isinstance(v, (dict, list))},
                            "engine_timings": {k: v for k, v in x["timings"].items() if isinstance(v, (int, float))}})
                ref.setdefault(m, {})[x["step"]] = r
            rows.append(row)
    for row in rows:
        if row["status"] != "OK":
            continue
        r = ref[row["method"]][row["step"]]
        b6 = ref.get("PERF-B1", {}).get(row["step"])
        b0 = ref.get("PERF-B0", {}).get(row["step"])
        row["diff_vs_B6s"] = sorted(CT.compare(b6, r)) if b6 is not None else None
        row["diff_vs_B0"] = sorted(CT.compare(b0, r)) if b0 is not None else None
    return rows


def memory_pass():
    out = {}
    cfg = build("S1000", "B", "T-C", 0)
    recs = [P2.interpret(raw(cfg["pid"], cfg["T0"] + timedelta(hours=k), cfg["steps"][k]), cfg["spec"]) for k in range(STEPS)]
    kbs = [KF.build_kb(s) for s in cfg["kstores"]]
    for m in ("PERF-B1", "PERF-B2", "PERF-B3", "PERF-B4"):
        tracemalloc.start()
        run_method(m, cfg, recs, kbs)
        out[m] = round(tracemalloc.get_traced_memory()[1] / 1024, 1)
        tracemalloc.stop()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only")
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    signal.signal(signal.SIGALRM, _alarm)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    plan = {"SIZE": SIZE, "STRUCT": STRUCT, "CHANGE": CHANGE}
    if a.only:
        plan = {a.only: plan[a.only]}
    if a.smoke:
        plan = {"SMOKE": [("SMOKE", "S1000", "B", "T-C", [0]), ("SMOKE", "S3000", "B", "T-A", [0])]}
    (out / "plan.json").write_text(json.dumps(plan, indent=1))
    f = open(out / "rows.jsonl", "w")
    for grp, items in plan.items():
        for (g, size, struct, change, seeds) in items:
            for seed in seeds:
                t = time.perf_counter()
                reps = 3 if SIZES[size][0] * SIZES[size][1] <= 1100 else 1
                for row in run_cfg(g, size, struct, change, seed, reps):
                    f.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")
                f.flush()
                print(f"{g} {size} {struct} {change} seed={seed} {time.perf_counter() - t:.1f}s", flush=True)
    f.close()
    if not a.smoke:
        (out / "memory.json").write_text(json.dumps(memory_pass(), indent=1))
    (out / "DONE").write_text("ok\n")


if __name__ == "__main__":
    main()

"""§22 성능 감사(합성 입력만). 03A M3 통합 시간·02B 버전 해시 재계산을 실제 프로파일링하고, r1/perf_cache 개선 전후를
(1) 출력 동일성(판정·출처·활성 규칙·충돌·경고·판단층 KG·M0) (2) 시간 (3) 메모리(tracemalloc 최대)로 비교한다.
입력: 03A 합성 시나리오 12 + 변형 5, R1 dry-run 사례(01A 합성 행). 실데이터 가드 설치(감사 훅).
출력: outputs/perf_audit_<ts>.json. 실행: ~/ai_env/bin/python -B perf/profile_r1.py
"""
from __future__ import annotations

import cProfile
import hashlib
import io
import json
import os
import pstats
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

os.environ["DO03A_R1_UNDER_TEST"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from r1 import _paths  # noqa: E402,F401
from md03a.guards import install_all  # noqa: E402

install_all()
from md03a.baselines_m0 import run_m0  # noqa: E402
from md03a.integration import integrate_m3, run_modules  # noqa: E402
from md03a.module_loader import default_modules, index_modules  # noqa: E402
from ontology.migrate_relations import build_core_store  # noqa: E402
from ontology.patient_kg import build_patient_kg  # noqa: E402
from r1._paths import load_03a_scenarios  # noqa: E402
scenarios, variants = load_03a_scenarios().scenarios, load_03a_scenarios().variants
from r1.perf_cache import HashCachedStore, cached_relations  # noqa: E402

REPEAT = 5


def canon(store, s, kg, a, m3, m0) -> str:
    ik = m3["integrated_kg"]
    d = {"kg": {"version": kg.ontology_version, "nodes": sorted((k, n.node_type, n.attrs) for k, n in kg.nodes.items()),
                "edges": sorted((e.src, e.predicate, e.dst, e.attrs) for e in kg.edges), "excluded": sorted((e, w) for e, w, _o in kg.excluded),
                "obs": sorted((o.obs_id, o.concept_id, o.usable, o.mapping_reason) for o in kg.observations.values())},
         "assess": {m: x.to_dict() for m, x in sorted(a.items())},
         "m3": {k: v for k, v in m3.items() if k not in ("integration_seconds", "integrated_kg")},
         "ik": {"nodes": sorted(ik.nodes.items(), key=lambda kv: kv[0]), "edges": sorted(map(repr, ik.assessment_edges)), "timeline": ik.timeline},
         "m0": m0}
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False, default=repr).encode()).hexdigest()


def r1_cases():
    import run_r1 as R
    return R.dry_run_cases()


def one_pass(store, mis, scs, tag):
    rec = []
    for s in scs:
        t = time.perf_counter()
        kg = build_patient_kg(store, f"SYN-{s.sid}", f"ENC-{s.sid}", s.as_of, s.evidences, s.hypotheses, s.measurements)
        t_kg = time.perf_counter() - t
        t = time.perf_counter()
        a = run_modules(store, mis, kg)
        t_mod = time.perf_counter() - t
        t = time.perf_counter()
        m3 = integrate_m3(store, kg, a, mis)
        t_m3 = time.perf_counter() - t
        t = time.perf_counter()
        m0 = run_m0(store, kg)
        t_m0 = time.perf_counter() - t
        active = sorted((m, r.assertion_id) for m, x in a.items() for r in x.triggered_rules)
        rec.append({"sid": s.sid, "hash": canon(store, s, kg, a, m3, m0), "kg_ms": 1000 * t_kg, "modules_ms": 1000 * t_mod, "m3_ms": 1000 * t_m3,
                    "m0_ms": 1000 * t_m0, "active_rules": len(active), "statuses": {m: x.assessment_status for m, x in a.items()},
                    "n_conflicts": len(m3["conflicts"]), "n_alerts": len(m3["alerts"])})
    return rec


def r1_pass(store, mis, tag):
    from r1.copd_mapping import StandardMappingTable
    from r1.structural import run_case, timepoints
    tb = StandardMappingTable()
    out = []
    for c in r1_cases():
        for tp, T in timepoints(c):
            s = run_case(store, mis, c, tp, T, tb)
            tm = s.pop("timing_s")
            out.append({"key": f"{c.case_key}|{tp}", "hash": hashlib.sha256(json.dumps(s, sort_keys=True, default=repr).encode()).hexdigest(),
                        "total_ms": 1000 * tm["total"], "m3_ms": 1000 * tm["m3"], "kg_ms": 1000 * tm["kg"], "m0_ms": 1000 * tm["m0"]})
    return out


def med(xs):
    return round(statistics.median(xs), 3)


def profile_top(fn, n=12):
    pr = cProfile.Profile()
    pr.enable()
    fn()
    pr.disable()
    s = io.StringIO()
    st = pstats.Stats(pr, stream=s).sort_stats("cumulative")
    rows = []
    for (f, ln, name), (cc, nc, tt, ct, _c) in sorted(st.stats.items(), key=lambda kv: -kv[1][3])[:60]:
        if any(x in f for x in ("md03a", "ontology", "knowledge_loader", "coexistence_audit", "yaml", "hashlib", "json")):
            rows.append({"func": f"{Path(f).name}:{ln}:{name}", "calls": nc, "cum_ms": round(1000 * ct, 1), "self_ms": round(1000 * tt, 1)})
    return rows[:n]


def run(label, store, mis, ctx):
    scs = scenarios() + list(variants().values())
    with ctx() as stat:
        one_pass(store, mis, scs, label)                     # 예열(첫 호출 import 비용 제외)
        reps = [one_pass(store, mis, scs, label) for _ in range(REPEAT)]
        tracemalloc.start()
        one_pass(store, mis, scs, label)
        _cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        prof = profile_top(lambda: one_pass(store, mis, scs, label))
        r1 = [r1_pass(store, mis, label) for _ in range(3)]
        st = dict(stat) if isinstance(stat, dict) else {}
    by = {}
    for rep in reps:
        for r in rep:
            by.setdefault(r["sid"], []).append(r)
    summ = {sid: {"hash": rs[0]["hash"], "hash_stable": len({x["hash"] for x in rs}) == 1, "kg_ms": med([x["kg_ms"] for x in rs]),
                  "modules_ms": med([x["modules_ms"] for x in rs]), "m3_ms": med([x["m3_ms"] for x in rs]), "m0_ms": med([x["m0_ms"] for x in rs]),
                  "active_rules": rs[0]["active_rules"], "statuses": rs[0]["statuses"], "n_conflicts": rs[0]["n_conflicts"],
                  "n_alerts": rs[0]["n_alerts"]} for sid, rs in by.items()}
    allr = [r for rep in reps for r in rep]
    r1flat = [x for rr in r1 for x in rr]
    return {"label": label, "per_scenario": summ,
            "overall_median_ms": {k: med([r[k] for r in allr]) for k in ("kg_ms", "modules_ms", "m3_ms", "m0_ms")},
            "tracemalloc_peak_mib": round(peak / 2 ** 20, 2), "profile_top_cumulative": prof, "loader_stat": st,
            "store_hash_stat": {"computed": getattr(store, "n_hash_computed", None), "served": getattr(store, "n_hash_served", None)},
            "r1_pipeline": {"hashes": {x["key"]: x["hash"] for x in r1[0]}, "hash_stable": all(
                {a["key"]: a["hash"] for a in rr} == {a["key"]: a["hash"] for a in r1[0]} for rr in r1),
                "median_ms": {k: med([x[k] for x in r1flat]) for k in ("total_ms", "m3_ms", "kg_ms", "m0_ms")}}}


def main():
    from contextlib import nullcontext
    import knowledge_loader as KL
    from ontology.m3m4_adapter import kb_structure
    base, _ = build_core_store()
    mis = index_modules(base, default_modules())
    t = time.perf_counter()
    for _ in range(20):
        base.version_hash()
    vh_ms = 1000 * (time.perf_counter() - t) / 20
    t = time.perf_counter()
    for _ in range(10):
        KL.load_relations()
    lr_ms = 1000 * (time.perf_counter() - t) / 10
    before = run("BEFORE(03A·02B 원본 경로)", base, mis, nullcontext)
    cs = HashCachedStore.from_store(base)
    mis2 = index_modules(cs, default_modules())
    kb0 = kb_structure(KL.load_relations())
    after = run("AFTER(r1.perf_cache: HashCachedStore + cached_relations)", cs, mis2, cached_relations)
    kb1 = kb_structure(KL.load_relations())
    same = {sid: before["per_scenario"][sid]["hash"] == after["per_scenario"][sid]["hash"] for sid in before["per_scenario"]}
    r1same = before["r1_pipeline"]["hashes"] == after["r1_pipeline"]["hashes"]
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "repeat": REPEAT, "store_size": {"concepts": len(base.concepts),
           "assertions": len(base.assertions), "sources": len(base.sources)},
           "micro": {"store_version_hash_ms": round(vh_ms, 3), "load_relations_ms": round(lr_ms, 3)},
           "before": before, "after": after,
           "equivalence": {"scenarios_identical": all(same.values()), "per_scenario": same, "r1_pipeline_identical": r1same,
                           "kb_unchanged_after_cached_run": kb0 == kb1, "cached_store_verify": cs.verify(),
                           "store_version_equal": cs.version_hash() == base.version_hash()}}
    p = HERE / "outputs" / f"perf_audit_{time.strftime('%Y%m%d_%H%M%S')}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"path": str(p), "micro": out["micro"], "before": before["overall_median_ms"], "after": after["overall_median_ms"],
                      "r1_before": before["r1_pipeline"]["median_ms"], "r1_after": after["r1_pipeline"]["median_ms"],
                      "peak_mib": [before["tracemalloc_peak_mib"], after["tracemalloc_peak_mib"]], "equivalence": out["equivalence"]},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

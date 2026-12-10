"""확장성 측정(산출물 15). 실제 공식 개념(HPO 전체 계층)과 합성 부하(SYNTHETIC_LOAD)를 구분해 기록한다.

- 합성 부하의 관계는 무작위 구조이며 의학 지식이 아니다(evidence_type=SYNTHETIC_LOAD, permitted_use=UNVALIDATED).
- 단계적 확대: 각 단계 전 시스템 RAM 사용률을 확인하고, 직전 단계 메모리로 다음 단계를 추정해 70% 를 넘을 것 같으면 중단.
- 환자 데이터 없음(합성 근거만). 실행: nohup ~/ai_env/bin/python scalability/bench_scalability.py > logs/bench_<시각>.log 2>&1 &
"""
from __future__ import annotations

import gc
import json
import pickle
import random
import sys
import time
import tracemalloc
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "exp_do02_common"))
sys.dont_write_bytecode = True
from ontology import data_guard  # noqa: E402

data_guard.install(block_official_raw=False)

from contract import (AssertionStatus, ClinicalEvidence, MappingStatus, PermittedUse, TimeAvailability,  # noqa: E402
                      ValidationStatus)
from ontology import query as Q  # noqa: E402
from ontology.patient_kg import build_patient_kg  # noqa: E402
from ontology.schema import CodeMapping, Concept, KnowledgeAssertion  # noqa: E402
from ontology.store import MODULE_DIR, OntologyStore, load_module  # noqa: E402

HPO = Path.home() / "medmap" / "data" / "hpo" / "hp.obo"
OUT = ROOT / "scalability" / f"results_{time.strftime('%Y%m%d_%H%M%S')}.json"
RAM_LIMIT_PCT = 70.0
T0 = datetime(2100, 1, 1, 12, tzinfo=timezone.utc)


def ram_pct() -> float:
    info = {}
    with open("/proc/meminfo", encoding="ascii") as f:
        for line in f:
            k, v = line.split(":", 1)
            info[k] = int(v.split()[0])
    return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"]), info["MemTotal"] * 1024, info["MemAvailable"] * 1024


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def _a(aid, s, p, o, ev_type, use, src="SRC:BENCH") -> KnowledgeAssertion:
    return KnowledgeAssertion(aid, aid, s, p, o, src, "-", "-", ev_type, "bench", "bench", "bench", "bench",
                              "SYNTHETIC_TEST_ONLY" if ev_type == "SYNTHETIC_LOAD" else "UNVALIDATED", use, "2026-11-24", "2026-11-24")


def timed(fn, reps=1):
    t = time.perf_counter()
    for _ in range(reps):
        r = fn()
    return (time.perf_counter() - t) / reps, r


def depth_stats(store: OntologyStore) -> dict:
    memo = {}

    def depth(c):
        if c in memo:
            return memo[c]
        stack, order = [c], []
        while stack:
            x = stack.pop()
            if x in memo:
                continue
            ps = [p for p, _ in store.parents.get(x, ())]
            pend = [p for p in ps if p not in memo]
            if pend:
                stack.append(x)
                stack.extend(pend)
                if x in order:
                    memo[x] = 0              # 순환 방어
                order.append(x)
            else:
                memo[x] = 1 + max((memo[p] for p in ps), default=-1)
        return memo[c]
    ds = [depth(c) for c in store.concepts]
    return {"max_depth": max(ds), "mean_depth": round(sum(ds) / len(ds), 2)}


def bench_real_hpo() -> dict:
    """실제 공식 개념: HPO 전체 [Term](obsolete 제외) + is_a. 라벨은 메모리에만(결과 파일에 저장 안 함)."""
    gc.collect()
    tracemalloc.start()
    t = time.perf_counter()
    terms, cur = {}, None
    with open(HPO, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line == "[Term]":
                cur = {"id": None, "name": "", "is_a": [], "obs": False}
            elif line.startswith("[") and line.endswith("]"):
                cur = None
            elif cur is not None and line.startswith("id: "):
                cur["id"] = line[4:]
                terms[cur["id"]] = cur
            elif cur is not None and line.startswith("name: "):
                cur["name"] = line[6:]
            elif cur is not None and line.startswith("is_a: "):
                cur["is_a"].append(line[6:].split(" ! ")[0])
            elif cur is not None and line.startswith("is_obsolete: true"):
                cur["obs"] = True
    parse_s = time.perf_counter() - t
    s = OntologyStore("hpo-real")
    t = time.perf_counter()
    live = {k: v for k, v in terms.items() if not v["obs"]}
    for k, v in live.items():
        s.add_concept(Concept(k, "Phenotype", v["name"], codes=(CodeMapping("HPO", k, "EXACT_MATCH", "hp.obo"),), module="hpo"))
    n = 0
    for k, v in live.items():
        for p in v["is_a"]:
            if p in live:
                s.add_assertion(_a(f"HPO-ISA-{n}", k, "IS_A", p, "OFFICIAL_TERMINOLOGY_HIERARCHY", "ACTIVE_FOR_REASONING", "SRC:HPO"))
                n += 1
    build_s = time.perf_counter() - t
    cur_b, peak_b = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    leaves = [c for c in s.concepts if not s.children.get(c)]
    rng = random.Random(1)
    sample = rng.sample(leaves, min(200, len(leaves)))
    q2_s, _ = timed(lambda: [Q.q2_supertypes(s, c) for c in sample])
    q1_s, r1 = timed(lambda: Q.q1_subtypes(s, "HP:0000118"))
    h_s, _ = timed(s.version_hash)
    res = {"kind": "REAL_OFFICIAL_CONCEPTS", "source": "HPO hp/releases/2026-09-01", "concepts": len(s.concepts), "isa": n,
           "parse_s": round(parse_s, 3), "build_s": round(build_s, 3), "tracemalloc_peak_MB": round(peak_b / 2 ** 20, 1),
           "tracemalloc_current_MB": round(cur_b / 2 ** 20, 1), "pickle_MB": round(len(pickle.dumps(s.to_dict())) / 2 ** 20, 1),
           "q2_ancestors_per_leaf_ms": round(1000 * q2_s / len(sample), 3), "q1_descendants_of_root_s": round(q1_s, 3),
           "q1_root_result_size": len(r1.items), "version_hash_s": round(h_s, 3), **depth_stats(s)}
    return res


def synth_store(n_concepts: int, seed: int = 7) -> OntologyStore:
    """합성 부하: 질병(1/4)·소견(3/4) 개념, 질병 5진 트리 IS_A, 질병당 CAN_EXPLAIN 3개(무작위). 의학 지식 아님."""
    rng = random.Random(seed)
    s = OntologyStore(f"synthetic-{n_concepts}")
    nd = n_concepts // 4
    nf = n_concepts - nd
    for i in range(nd):
        s.add_concept(Concept(f"SYN:D{i}", "Disease", f"syn disease {i}", synthetic=True, module="bench"))
    for i in range(nf):
        s.add_concept(Concept(f"SYN:F{i}", "Symptom", f"syn finding {i}", synthetic=True, module="bench",
                              codes=(CodeMapping("SYNCODE", f"F{i}", "EXACT_MATCH", "synthetic"),)))
    k = 0
    for i in range(1, nd):
        s.add_assertion(_a(f"SYN-ISA-{k}", f"SYN:D{i}", "IS_A", f"SYN:D{(i - 1) // 5}", "SYNTHETIC_LOAD", "UNVALIDATED"))
        k += 1
    for i in range(nd):
        for f in rng.sample(range(nf), 3):
            s.add_assertion(_a(f"SYN-CE-{k}", f"SYN:D{i}", "CAN_EXPLAIN", f"SYN:F{f}", "SYNTHETIC_LOAD", "UNVALIDATED"))
            k += 1
    return s


def bench_synthetic(n: int) -> dict:
    gc.collect()
    tracemalloc.start()
    t = time.perf_counter()
    s = synth_store(n)
    build_s = time.perf_counter() - t
    cur_b, peak_b = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    U = ("UNVALIDATED",)
    nd = n // 4
    rng = random.Random(3)
    leaves = [f"SYN:D{i}" for i in rng.sample(range(nd // 2, nd), min(200, nd // 2))]
    q2_s, _ = timed(lambda: [Q.q2_supertypes(s, c, include=U) for c in leaves])
    q1_s, r1 = timed(lambda: Q.q1_subtypes(s, "SYN:D0", include=U))
    q3_s, _ = timed(lambda: [Q.q3_explainable_findings(s, c, include=U) for c in leaves])
    pairs = [(f"SYN:D{rng.randrange(nd)}", f"SYN:D{rng.randrange(nd)}") for _ in range(50)]
    q4_s, _ = timed(lambda: [Q.q4_shared_findings(s, a, b, include=U) for a, b in pairs])
    evs = []
    for i in range(1000):
        at = T0 - timedelta(minutes=rng.randint(1, 600))
        evs.append(ClinicalEvidence(f"E{i}", f"SYNCODE:F{rng.randrange(n - nd)}", "Symptom", "x", "x", AssertionStatus.PRESENT,
                                    TimeAvailability.AVAILABLE_AS_OF, at, at, at, f"DOC{i % 50}", "SYNTHETIC", "bench",
                                    MappingStatus.EXACT_MATCH, ValidationStatus.SYNTHETIC_TEST_ONLY, PermittedUse.ACTIVE_FOR_REASONING))
    kg_s, kg = timed(lambda: build_patient_kg(s, "SYN", "E", T0, evs))
    h_s, _ = timed(s.version_hash)
    ser = len(json.dumps(s.to_dict(), ensure_ascii=False, default=str).encode())
    res = {"kind": "SYNTHETIC_LOAD", "concepts": len(s.concepts), "assertions": len(s.assertions), "build_s": round(build_s, 3),
           "tracemalloc_peak_MB": round(peak_b / 2 ** 20, 1), "json_MB": round(ser / 2 ** 20, 1),
           "q2_ancestors_per_leaf_ms": round(1000 * q2_s / len(leaves), 3), "q1_descendants_of_root_s": round(q1_s, 3),
           "q1_root_result_size": len(r1.items), "q3_lookup_per_query_ms": round(1000 * q3_s / len(leaves), 3),
           "q4_shared_per_pair_ms": round(1000 * q4_s / len(pairs), 3), "patient_kg_1000_evidence_s": round(kg_s, 3),
           "patient_kg_observations": len(kg.observations), "version_hash_s": round(h_s, 3), **depth_stats(s)}
    del s, kg
    gc.collect()
    return res


def bench_module_add() -> dict:
    sys.path.insert(0, str(ROOT))
    from ontology.migrate_relations import build_core_store
    t = time.perf_counter()
    s, _ = build_core_store()
    core_s = time.perf_counter() - t
    out = {"kind": "REAL_MODULES", "core_plus_migration_s": round(core_s, 3), "core_concepts": len(s.concepts),
           "core_assertions": len(s.assertions)}
    for m in ("lung_cancer.yaml", "ckd_iron_deficiency.yaml", "other_combinations.yaml"):
        t = time.perf_counter()
        r = load_module(s, MODULE_DIR / m)
        out[f"add_{m}_s"] = round(time.perf_counter() - t, 4)
        out[f"add_{m}_counts"] = r
    return out


def main():
    results = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "ram_limit_pct": RAM_LIMIT_PCT, "steps": []}
    pct, total, avail = ram_pct()
    log(f"RAM used {pct:.1f}% total {total / 2 ** 30:.1f}GB")
    results["steps"].append(bench_module_add())
    log(results["steps"][-1])
    results["steps"].append(bench_real_hpo())
    log(results["steps"][-1])
    prev_mb = None
    for n in (1_000, 10_000, 100_000, 300_000):
        pct, total, avail = ram_pct()
        est = (prev_mb or 0) * 3.5 * 2 ** 20
        if pct > RAM_LIMIT_PCT or (prev_mb and 100.0 * (total - avail + est) / total > RAM_LIMIT_PCT):
            results["steps"].append({"kind": "SYNTHETIC_LOAD", "concepts": n, "skipped": f"RAM guard (used {pct:.1f}%, est +{est / 2 ** 20:.0f}MB)"})
            log("skip", n)
            break
        r = bench_synthetic(n)
        r["ram_used_pct_before"] = round(pct, 1)
        results["steps"].append(r)
        prev_mb = r["tracemalloc_peak_MB"]
        log(r)
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    results["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    log("wrote", OUT)


if __name__ == "__main__":
    main()

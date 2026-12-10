"""2단계 검증 실행: (1) 합성 9개 검사·결함 주입 결과 기록 (2) 실제 표본 체류에서 그래프 경로 = 표 경로 일치 검사 (3) 실제 자료의 관계 구조 요약.

실제 표본: hadm_id 있는 ED 체류 중 seed 고정 무작위 N 건(검사·판독문 → Ev). 환자 행은 출력하지 않는다(집계만).
"""
from __future__ import annotations

import sys
import time
from collections import Counter

import polars as pl

import graph_change as GC
from pilot_common import OUT, SEALED, cell, dump, pct

SEED, N_SAMPLE = 20261111, 2000
EPOCH = pl.datetime(2000, 1, 1)


def mins(c):
    return ((pl.col(c) - EPOCH).dt.total_seconds() / 60).alias(c + "_m")


def synthetic() -> dict:
    sys.path.insert(0, str(OUT.parent / "tests"))
    import test_graph_change as T
    base = T.checks()
    faults = {f: [k for k, v in T.checks((f,)).items() if not v] for f in GC.FAULTS}
    return {"checks": base, "n_pass": sum(base.values()), "n_checks": len(base), "fault_injection(결함 → 깨진 검사)": faults,
            "faults_detected": sum(bool(v) for v in faults.values()), "n_faults": len(faults),
            "note": "TIE_UNSTABLE 은 입력 순서를 뒤집었을 때 결과가 달라지는지로 검출(test_tie_fault_detected)"}


def real_sample() -> dict:
    st = pl.read_parquet(SEALED / "edstays.parquet").filter(pl.col("hadm_id").is_not_null()).sort("stay_id").sample(N_SAMPLE, seed=SEED)
    ids = st["stay_id"].to_list()
    L = pl.read_parquet(SEALED / "labs_ed72h.parquet", columns=["labevent_id", "specimen_id", "itemid", "charttime", "storetime", "flag", "stay_id"]).filter(pl.col("stay_id").is_in(ids))
    L = L.with_columns(mins("charttime"), mins("storetime"))
    R = pl.read_parquet(SEALED / "radiology_ed72h.parquet").filter(pl.col("stay_id").is_in(ids)).with_columns(mins("charttime"), mins("storetime"))
    par = dict(pl.read_parquet(SEALED / "addendum_pairs.parquet").select("child", "parent").iter_rows())
    ev = {}
    for r in L.iter_rows(named=True):
        ev.setdefault(r["stay_id"], []).append(GC.Ev(f"L{r['labevent_id']}", "p", str(r["stay_id"]), "LAB", r["specimen_id"], f"lab{r['itemid']}",
                                                     "ABNORMAL" if r["flag"] == "abnormal" else "NOT_FLAGGED", r["charttime_m"], r["storetime_m"]))
    for r in R.iter_rows(named=True):
        p = par.get(r["note_id"])
        ev.setdefault(r["stay_id"], []).append(GC.Ev(r["note_id"], "p", str(r["stay_id"]), "RAD", p or (r["note_id"] if r["note_type"] == "RR" else None), "rad_report",
                                                     "TEXT:" + r["note_id"], r["charttime_m"], r["storetime_m"], corrects=p))
    tm = {r["stay_id"]: (r["i"], r["o"]) for r in st.select("stay_id", ((pl.col("intime") - EPOCH).dt.total_seconds() / 60).alias("i"),
                                                             ((pl.col("outtime") - EPOCH).dt.total_seconds() / 60).alias("o")).iter_rows(named=True)}
    ok = bad = empty = 0
    changes, feat_max = Counter(), Counter()
    t0 = time.time()
    for sid in ids:
        e = ev.get(sid)
        if not e:
            empty += 1
            continue
        i, o = tm[sid]
        times = sorted({o, i + 360, i + 720, i + 1440, i + 2880, i + 4320})
        if GC.same(e, str(sid), times):
            ok += 1
        else:
            bad += 1
        for a, b in zip(times, times[1:]):
            changes.update(c[0] for c in GC.flat_changes(e, str(sid), a, b))
        f = GC.flat_state(e, str(sid), times[-1])["features"]
        for k in ("max_dup_group", "max_chain_len", "n_conflict_events", "n_superseded", "n_source_unknown", "n_avail_unknown"):
            feat_max[k] = max(feat_max[k], f[k] or 0)
            feat_max[k + ">0_stays"] += (f[k] or 0) > 0
    n = ok + bad
    return {"sample_stays": N_SAMPLE, "seed": SEED, "stays_with_events": n, "stays_without_events": empty, "graph_equals_table": ok, "graph_differs": cell(bad),
            "pct_equal": pct(ok, n), "seconds": round(time.time() - t0, 1),
            "change_events_between_timepoints": {k: cell(v) for k, v in sorted(changes.items())},
            "structure_at_last_timepoint": {k: (cell(v) if k.endswith("stays") else v) for k, v in sorted(feat_max.items())},
            "note": "max_dup_group 은 한 검체의 여러 항목(패널)·한 검사의 원본+추가 판독을 뜻함(같은 기록의 반복이 아님). UPDATE 중 rad_report 는 문서 식별자가 바뀐 것(의미 변화 아님)"}


if __name__ == "__main__":
    run = sys.argv[1]
    out = OUT / f"s2_{run}"
    if out.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    res = {"run_id": run, "experiment": "EXP-MAI-004", "synthetic": synthetic(), "kg_relation_status": GC.kg_relation_status()}
    if "--synthetic-only" not in sys.argv:
        res["real_sample"] = real_sample()
    dump(res, out / "s2_validation.json")
    print("wrote", out / "s2_validation.json")

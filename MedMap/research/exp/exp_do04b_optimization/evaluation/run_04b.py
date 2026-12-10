"""EXP-DO-04B 실행기: S1 의미 보존(기존·신규 사례) S2 무작위 그래프 S3 변환 불변 S4 증분 S5 돌연변이 S6 성능(COLD/WARM) S7 유지보수.
합성 전용(실데이터 차단 가드). 사용: ~/ai_env/bin/python -I evaluation/run_04b.py --out outputs/run_<ts> [--quick]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import statistics
import sys
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D04A = ROOT.parent / "exp_do04a_knowledge_extension"
for p in (str(ROOT), str(D04A)):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
from md04a import loader as LD  # noqa: E402
import _common as C  # noqa: E402  (실데이터 차단 가드)
from phase_a import labs_v2 as L2  # noqa: E402
from phase_a import fix_eval as FX  # noqa: E402
from md04b import engine as EN  # noqa: E402
from md04b import compare as CP  # noqa: E402
from md04b import incremental as INC  # noqa: E402
import cases_04b as CB  # noqa: E402
from md04.pipeline import run_method  # noqa: E402

METHODS = ("04B-B2", "04B-B3", "04B-B4", "04B-B5", "04B-B6", "04B-B6s")


def wcsv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r)) or ["empty"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list, tuple, set)) else v for k, v in r.items()})


def k1():
    return LD.k0_k1(list(C.core_modules()))["K1"]


def case_sets():
    """(세트, 사례 id, 모듈, 기록). 04A 사례는 labs_v2 로 해석. 04 사례 중 04A 와 겹치는 것은 없음(모듈·입력이 다름)."""
    out = []
    K = k1()
    import cases_04a as CA
    for cid, cat, rec, _ in CA.cases():
        out.append(("04A", cid, K, L2.interpret(rec)[0]))
    from md04.adapter03a import record_from_kg
    store, _ = C.core03a()
    for sid, s in sorted(C.scenarios03a().items()):
        out.append(("03A", sid, K, record_from_kg(store, C.kg_of(s, store))))
    sys.path.insert(0, str(LD.D04))
    from cases.abstract_cases import cases as c04
    for c in c04():
        if c.cid in ("C24", "C26"):            # 중복 모듈 입력(멱등)·환자 혼입(기록 생성 오류)은 기록 단계 시험 — S1 제외, 별도 시험
            continue
        out.append(("04", c.cid, c.modules, c.record))
    for cid, mods, rec, _n in CB.cases():
        out.append(("04B", cid, mods, rec))
    return out


def s1(kbcache):
    rows = []
    for st, cid, mods, rec in case_sets():
        key = id(mods)
        kb = kbcache.get(key) or EN.build_kb(mods)
        kbcache[key] = kb
        b0 = EN.evaluate(kb, rec, "04B-B0")
        row = {"set": st, "case": cid, "total": b0.total, "B0_fact_calls": b0.fact_calls, "B0_fired": b0.fired}
        old = run_method("B6", mods, rec)                   # 04B-B1 = 04 E 전략
        old.not_evaluated = set()
        d = CP.compare(b0, old)
        row["B1_diff"] = sorted(d)
        row["B1_rules"] = old.graph_stats.get("rules")
        for m in METHODS:
            x, _ = EN.evaluate_safe(kb, rec, m, cache={})
            d = CP.compare(b0, x)
            row[f"{m[-2:]}_diff"] = sorted(d)
            row[f"{m[-2:]}_selected"] = x.selected
            row[f"{m[-2:]}_fact_calls"] = x.fact_calls
            row[f"{m[-2:]}_fact_evals"] = x.fact_calls - x.cache_hits
            row[f"{m[-2:]}_fired"] = x.fired
            row[f"{m[-2:]}_arg_rules"] = x.arg_rules
            row[f"{m[-2:]}_lazy"] = x.lazy_classified
            row[f"{m[-2:]}_fallback"] = x.fallback
            if m == "04B-B6":
                row["B6_ne_breakdown"] = CP.ne_breakdown(b0, x)
                chk = CB.EXTRA.get(cid)
                row["extra_check"] = None if chk is None else bool(chk(x))
        st_ = INC.IncState()
        xi = INC.evaluate_inc_safe(kb, rec, st_)
        row["INC_diff"] = sorted(CP.compare(b0, xi))
        rows.append(row)
    return rows


GRID = [dict(density=d, n_mod=n, rules_per=r, shared=sh, cross=cr, chain=ch, cycle=cy, exc_rate=ex, contra_rate=co)
        for d, n, r, sh, cr, ch, cy, ex, co in [("sparse", 4, 12, 0.1, 0.05, 0, False, 0.05, 0.05), ("medium", 4, 12, 0.2, 0.1, 0, False, 0.1, 0.1),
                                                 ("dense", 4, 12, 0.3, 0.2, 0, False, 0.1, 0.1), ("medium", 8, 10, 0.5, 0.1, 0, False, 0.1, 0.1),
                                                 ("medium", 6, 10, 0.2, 0.4, 0, False, 0.1, 0.1), ("medium", 4, 10, 0.2, 0.1, 6, False, 0.1, 0.1),
                                                 ("medium", 4, 10, 0.2, 0.2, 0, True, 0.1, 0.1), ("dense", 4, 10, 0.2, 0.2, 0, False, 0.3, 0.3)]]


def s2(seeds):
    rows = []
    for gi, g in enumerate(GRID):
        for seed in range(seeds):
            mods, rec = CB.random_graph(seed, **g)
            kb = EN.build_kb(mods)
            b0 = EN.evaluate(kb, rec, "04B-B0")
            row = {"grid": gi, **g, "seed": seed, "total": b0.total, "B0_fact_calls": b0.fact_calls}
            for m in ("04B-B2", "04B-B3", "04B-B4", "04B-B6", "04B-B6s"):
                x, _ = EN.evaluate_safe(kb, rec, m, cache={})
                row[f"{m[-2:]}_diff"] = sorted(CP.compare(b0, x))
                row[f"{m[-2:]}_selected"] = x.selected
                row[f"{m[-2:]}_fact_calls"] = x.fact_calls
                row[f"{m[-2:]}_arg_rules"] = x.arg_rules
                row[f"{m[-2:]}_fallback"] = x.fallback
            xi = INC.evaluate_inc_safe(kb, rec, INC.IncState())
            row["INC_diff"] = sorted(CP.compare(b0, xi))
            rows.append(row)
    return rows


def _shuffle(mods, seed):
    rnd = random.Random(seed)
    out = [replace(m, rules=rnd.sample(list(m.rules), len(m.rules))) for m in mods]
    rnd.shuffle(out)
    return out


def s3(seeds):
    from md04.rulegraph import relayout_deeper
    from cases.abstract_cases import E, M, R
    rows = []
    for seed in range(seeds):
        g = GRID[seed % len(GRID)]
        mods, rec = CB.random_graph(seed, **g)
        base = EN.evaluate(EN.build_kb(mods), rec, "04B-B6")
        b0 = EN.evaluate(EN.build_kb(mods), rec, "04B-B0")
        for name, mm, rr in (("shuffle_rules_modules", _shuffle(mods, seed), rec),
                             ("irrelevant_module", mods + [M("IRR", "IRR", [R("i1", ("zz_irrelevant",), "cue:IRR")])], rec),
                             ("duplicate_event", mods, rec.with_events([replace(e, event_id=e.event_id + "_dup") for e in rec.events[:1] if e.source_event_key])),
                             ("relayout_depth", relayout_deeper(mods, 2), rec)):
            kb = EN.build_kb(mm)
            x = EN.evaluate(kb, rr, "04B-B6")
            b = EN.evaluate(kb, rr, "04B-B0")
            same_as_own_b0 = not CP.compare(b, x)
            stat = {m: d.status for m, d in x.decisions.items() if m != "IRR"} == {m: d.status for m, d in base.decisions.items()}
            acts = FX.fixed_action_categories(x) == FX.fixed_action_categories(base)
            rows.append({"seed": seed, "transform": name, "B6_eq_own_B0": same_as_own_b0, "status_eq_original": stat, "actions_eq_original": acts,
                         "B0_status_eq_original": {m: d.status for m, d in b.decisions.items() if m != "IRR"} == {m: d.status for m, d in b0.decisions.items()}})
    return rows


def s4():
    """증분: 사례·무작위 그래프에서 근거 추가·정정·철회·시점 변경 → 증분 결과 = 전체(B0) 결과, 재계산 규칙 수."""
    from cases.abstract_cases import E, M, R, REC, t
    rows = []
    scen = []
    mx = M("X", "X", [R("x1", ("s1",), "cue:X"), R("x2", ("s2",), "cue:X"), R("x3", ("s3",), "do:a", exc=("ex",))])
    my = M("Y", "Y", [R("y1", ("u1",), "cue:Y"), R("y2", ("u2",), "do:b")])
    base = REC([E("a", "s1"), E("b", "s2"), E("c", "s3"), E("d", "u1")])
    scen.append(("INC-ADD", [mx, my], base, [[E("n1", "u2", available_at=t(-1))]]))
    scen.append(("INC-RETRACT-ONE", [mx, my], base, [[E("r1", "s1", "ABSENT", available_at=t(-1))]]))
    scen.append(("INC-RETRACT-ALL", [mx, my], base, [[E("r1", "s1", "ABSENT", available_at=t(-1)), E("r2", "s2", "ABSENT", available_at=t(-1))]]))
    scen.append(("INC-EXCEPTION", [mx, my], base, [[E("x", "ex", available_at=t(-1))]]))
    scen.append(("INC-DIAGNOSIS", [mx, my], base, [[E("dx", "dx:X", kind="DIAGNOSIS", available_at=t(-1))]]))
    for seed in range(20):
        mods, rec = CB.random_graph(seed, **GRID[1])
        atoms = sorted({x.lstrip("-") for m in mods for r in m.rules for x in r.premises})
        rnd = random.Random(seed)
        scen.append((f"RND-{seed}", mods, rec, [[E(f"u{seed}_{k}", rnd.choice(atoms), rnd.choice(["PRESENT", "ABSENT"]), available_at=t(-1))] for k in range(3)]))
    for name, mods, rec, updates in scen:
        kb = EN.build_kb(mods)
        st = INC.IncState()
        INC.evaluate_inc_safe(kb, rec, st)
        cur = rec
        for k, u in enumerate(updates):
            cur = cur.with_events(u)
            t0 = time.perf_counter()
            xi = INC.evaluate_inc_safe(kb, cur, st)
            ti = time.perf_counter() - t0
            t1 = time.perf_counter()
            b0 = EN.evaluate(kb, cur, "04B-B0")
            tb = time.perf_counter() - t1
            rows.append({"scenario": name, "step": k, "equal_B0": not CP.compare(b0, xi), "diff": sorted(CP.compare(b0, xi)), **st.last_log,
                         "t_inc": round(ti, 6), "t_full_B0": round(tb, 6)})
    # 시점 변경·지식 변경
    kb = EN.build_kb([mx, my])
    st = INC.IncState()
    INC.evaluate_inc_safe(kb, base, st)
    later = base.with_events([E("late", "u2", available_at=t(30))])
    r1 = INC.evaluate_inc_safe(kb, later, st)
    r2 = INC.evaluate_inc_safe(kb, later.at(t(60)), st)
    rows.append({"scenario": "INC-ASOF", "step": 0, "equal_B0": not CP.compare(EN.evaluate(kb, later.at(t(60)), "04B-B0"), r2), **st.last_log,
                 "note": f"판단 시점 이후 사건은 시점 이동 전 미사용: {'do:b' not in r1.claims or r1.claims.get('do:b') != 'ACCEPTED'}"})
    mx2 = replace(mx, version="1.1", rules=[replace(r, status="DEPRECATED") if r.rule_id == "x2" else r for r in mx.rules])
    kb2 = EN.build_kb([mx2, my])
    r3 = INC.evaluate_inc_safe(kb2, base, st)
    rows.append({"scenario": "INC-KNOWLEDGE-CHANGE", "step": 0, "equal_B0": not CP.compare(EN.evaluate(kb2, base, "04B-B0"), r3), **st.last_log,
                 "note": "지식 버전 토큰이 캐시 키에 포함 → 바뀐 모듈 성분 재계산"})
    return rows


def s5():
    """돌연변이: 비교 전용 환경에서 결함 하나씩 주입 → 검출 시험이 실패하는지. 주입은 monkeypatch 로만(정상 경로 코드 무수정), 시험 후 복원."""
    from cases.abstract_cases import E, M, R, REC
    import cases_04a as CA
    sys.path.insert(0, str(ROOT / "phase_a"))
    import run_phase_a as PA

    def lab_checks():
        bad = []
        for cid, desc, evs, lit, exp in PA.EXPECT_LAB:
            r2 = L2.interpret(CA.R([CA.COPD()] + evs))[0]
            if r2.fact(lit).value != exp:
                bad.append(cid)
        return bad

    def eq_checks():
        bad = []
        for cid, mods, rec, _n in CB.cases():
            kb = EN.build_kb(mods)
            b0 = EN.evaluate(kb, rec, "04B-B0")
            for m in ("04B-B3", "04B-B6"):
                x, _ = EN.evaluate_safe(kb, rec, m, cache={})
                if CP.compare(b0, x) or (CB.EXTRA.get(cid) and not CB.EXTRA[cid](x)):
                    bad.append(f"{cid}:{m}")
            if CB.EXTRA.get(cid) and not CB.EXTRA[cid](b0):
                bad.append(f"{cid}:B0")
        return bad

    K04A = k1()
    rec04a = [(cid, L2.interpret(rec)[0]) for cid, cat, rec, _ in CA.cases()]

    def eq_checks_04a():
        bad = []
        kb = EN.build_kb(K04A)
        for cid, r2 in rec04a:
            b0 = EN.evaluate(kb, r2, "04B-B0")
            x, _ = EN.evaluate_safe(kb, r2, "04B-B3", cache={})
            if CP.compare(b0, x):
                bad.append(f"04A-{cid}")
        return bad

    def stale_check():
        mx = M("X", "X", [R("x1", ("s",), "cue:X")])
        kb = EN.build_kb([mx])
        mx2 = replace(mx, version="2", rules=[replace(mx.rules[0], status="DEPRECATED")])
        r, kb2 = EN.evaluate_safe(kb, REC([E("a", "s")]), "04B-B6", modules=[mx2])
        return [] if r.decisions["X"].status != "SUPPORTED" else ["STALE_INDEX_USED"]

    def cache_check():
        mx = M("X", "X", [R("x1", ("s",), "cue:X")])
        kb = EN.build_kb([mx])
        cache = {}
        r1, _ = EN.evaluate_safe(kb, REC([E("a", "s")], pid="P1"), "04B-B5", cache=cache)
        r2, _ = EN.evaluate_safe(kb, REC([E("b", "s", "ABSENT", pid="P2")], pid="P2"), "04B-B5", cache=cache)
        return [] if r2.decisions["X"].status != "SUPPORTED" else ["CROSS_PATIENT_CACHE"]

    def dep_check():
        rec = CA.R([CA.LAB("g0", "EGFR", 50, CA.EG, days=-120), CA.LAB("g1", "EGFR", 50, CA.EG)])
        _r, _a, reg, _x = L2.interpret(rec)
        return [] if L2.dependents(reg, "g0") else ["DEPENDENCY_LOST"]

    def combo_check():
        from cases.abstract_cases import cases as c04
        c17 = {c.cid: c for c in c04()}["C17"]
        r = run_method("B4", c17.modules, c17.record)
        return [] if FX.fixed_action_categories(r) == {"do:a": "REVIEW", "do:b": "REVIEW"} else ["MUTEX_COMBINATION"]

    suite = lambda: lab_checks() + eq_checks() + eq_checks_04a() + stale_check() + cache_check() + dep_check() + combo_check()  # noqa: E731
    baseline_fail = suite()
    rows = [{"mutation": "NONE(기준)", "failing_checks": baseline_fail, "detected": None}]
    muts = []
    muts.append(("D-dimer 기준 단위 환산 제거", L2, "convert", lambda v, a, b: v))
    muts.append(("eGFR 지속 기간(달력 3개월) 검사 제거", L2, "add_months", lambda d, n: d))
    muts.append(("eGFR 과거 측정 값 검사 제거", L2, "valid_number", lambda v: isinstance(v, (int, float))))
    muts.append(("원 사건 의존 관계 제거", L2, "dependents", lambda reg, e: []))
    orig_closure = EN.select_closure
    muts.append(("반박(부정 결론) 규칙 추출 제거", EN, "select_closure",
                 lambda kb, rec: {i for i in orig_closure(kb, rec) if not kb.rules[i].conclusion.startswith("-")}))
    orig_bp = EN._backward_producers
    muts.append(("역방향 생산자 폐쇄(예외·실패-부정 의존) 제거", EN, "_backward_producers", lambda kb, atoms: set()))
    def no_cross(kb, rec):
        sel = orig_closure(kb, rec)
        own = lambda i: {atom_(kb.rules[j].conclusion) for j in sel if kb.rules[j].module_id == kb.rules[i].module_id}  # noqa: E731
        return {i for i in sel if all(a in own(i) or a in rec.concepts() for a in kb.req[i])}
    from md04.model import atom as atom_
    muts.append(("교차 모듈 의존 제거(같은 모듈 결론만 따라감)", EN, "select_closure", no_cross))
    muts.append(("지식 버전 인덱스 무효화 제거", EN.KB, "token", staticmethod(lambda modules: ("CONST",))))
    orig_fact = EN.CountingRecord.fact

    def bad_fact(self, concept):
        self.calls += 1
        if self._cache is not None:
            k = concept
            if k in self._cache:
                self.hits += 1
                return self._cache[k]
            v = super(EN.CountingRecord, self).fact(concept)
            self._cache[k] = v
            return v
        return super(EN.CountingRecord, self).fact(concept)
    muts.append(("캐시 키에서 환자 구분 제거", EN.CountingRecord, "fact", bad_fact))
    muts.append(("행동 양립 불가(조합) 검사 제거", FX, "combination_status", lambda csp: {a: "ALLOWED_IN_ALL" for a in (csp.actions if csp else ())}))
    from md04 import patient as PT
    orig_pfact = PT.PatientRecord.fact

    def unknown_as_negative(self, concept):
        f = orig_pfact(self, concept)
        return PT.FactState("FALSE", "MUTANT", f.events) if f.value == "UNKNOWN" else f
    muts.append(("미확인을 음성으로 변경", PT.PatientRecord, "fact", unknown_as_negative))
    for name, obj, attr, fn in muts:
        old = obj.__dict__[attr] if isinstance(obj, type) else getattr(obj, attr)
        setattr(obj, attr, fn)
        try:
            fails = suite()
        except Exception as e:  # 시험이 예외로 멈춘 것도 검출
            fails = [f"EXCEPTION:{type(e).__name__}"]
        finally:
            setattr(obj, attr, old)
        rows.append({"mutation": name, "failing_checks": fails[:12], "n_failing": len(fails), "detected": len(set(fails) - set(baseline_fail)) > 0})
    _ = orig_bp, orig_fact
    rows.append({"mutation": "중요 경고 보존 검사 제거", "detected": "NOT_TESTED", "note": "검사기 자체 제거 돌연변이는 메타 시험 필요 — 미실시"})
    rows.append({"mutation": "순환 추론 차단 제거", "detected": "NOT_TESTED", "note": "md04 논증 순환 방지는 04 코드(무수정) — 04 tests C25 가 담당"})
    return rows


def _median_iqr(xs):
    xs = sorted(xs)
    q = statistics.quantiles(xs, n=4) if len(xs) >= 4 else [xs[0], statistics.median(xs), xs[-1]]
    return round(statistics.median(xs), 6), round(q[0], 6), round(q[-1], 6)


def s6(quick, out=None):
    """규모별로 끝날 때마다 s6_partial.csv 에 덧붙인다. 한 방법의 1회 COLD 가 120초를 넘으면 반복하지 않고 1회 값만 기록(시간 예산)."""
    reps = 3 if quick else 5
    sizes = [(2, 10, 10), (8, 40, 100), (16, 40, 100), (32, 100, 100), (64, 100, 1000), (16, 500, 100)]
    if quick:
        sizes = sizes[:3]
    rows = []
    for n_mod, rules_per, n_ev in sizes:
        mods, rec = CB.random_graph(1000 + n_mod, n_mod=n_mod, rules_per=rules_per, density="medium", shared=0.2, cross=0.1)
        extra = [CB.E(f"bg{i}", f"bg_atom{i}") for i in range(max(0, n_ev - len(rec.events)))]
        rec = rec.with_events(extra)
        for m in ("04B-B0", "04B-B3", "04B-B6", "04B-B6s", "04B-B1(E)"):
            cold, warm, peak, last = [], [], 0, None  # noqa: F841
            for k in range(reps):                       # 시간: 메모리 추적 없이 측정
                t0 = time.perf_counter()
                if m == "04B-B1(E)":
                    if n_mod * rules_per > 2000:
                        break
                    r = run_method("B6", mods, rec)
                    tcold = time.perf_counter() - t0
                    t1 = time.perf_counter()
                    run_method("B6", mods, rec)
                    twarm = time.perf_counter() - t1
                else:
                    kb = EN.build_kb(mods)
                    r = EN.evaluate(kb, rec, m, cache={})
                    tcold = time.perf_counter() - t0
                    t1 = time.perf_counter()
                    r = EN.evaluate(kb, rec, m, cache={})
                    twarm = time.perf_counter() - t1
                cold.append(tcold)
                warm.append(twarm)
                last = r
                if tcold > 120:
                    break
            if cold:                                    # 메모리: 별도 1회(tracemalloc)
                tracemalloc.start()
                if m == "04B-B1(E)":
                    run_method("B6", mods, rec)
                else:
                    EN.evaluate(EN.build_kb(mods), rec, m, cache={})
                _c, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
            if not cold:
                rows.append({"modules": n_mod, "rules_per_module": rules_per, "evidence": len(rec.events), "method": m, "note": "규모 초과로 미측정"})
                continue
            row = {"modules": n_mod, "rules_per_module": rules_per, "evidence": len(rec.events), "method": m, "reps": len(cold),
                   "cold_median_iqr": _median_iqr(cold), "warm_median_iqr": _median_iqr(warm), "peak_kib": round(peak / 1024, 1)}
            if hasattr(last, "selected"):
                row.update({"total_rules": last.total, "selected": last.selected, "fact_calls": last.fact_calls, "fired": last.fired,
                            "arg_rules": last.arg_rules, "lazy": last.lazy_classified, "fallback": last.fallback,
                            "t_select": round(last.timings.get("select", 0), 6), "t_simple": round(last.timings.get("simple", 0), 6),
                            "t_argument": round(last.timings.get("argument", 0), 6), "t_output": round(last.timings.get("output", 0), 6)})
            else:
                row.update({"total_rules": sum(len(x.rules) for x in mods), "selected": last.graph_stats.get("rules")})
            rows.append(row)
        kb = EN.build_kb(mods)
        rows.append({"modules": n_mod, "rules_per_module": rules_per, "method": "INDEX_BUILD", "build_seconds": round(kb.build_seconds, 6)})
        if out is not None:
            wcsv(out / "s6_partial.csv", rows)
    return rows


def s7():
    """유지보수 A~H: 엔진 코드 변경 0, 인덱스 재구축 시간, 증분 재계산 규칙(성분 캐시), 결과 변화."""
    from cases.abstract_cases import E, M, R, REC
    rx = [R("x1", ("s",), "cue:X"), R("x2", ("t",), "weak:X", cond=("c",)), R("x3", ("s",), "do:a")]
    ry = [R("y1", ("u",), "cue:Y")]
    mx, my = M("X", "X", rx), M("Y", "Y", ry)
    rec = REC([E("a", "s"), E("b", "t"), E("c", "c"), E("d", "u")])
    changes = {
        "A_ADD_MODULE": [mx, my, M("Z", "Z", [R("z1", ("s",), "cue:Z")])],
        "B_ADD_RULE": [M("X", "X", rx + [R("x4", ("u",), "cue:X")], version="1.1"), my],
        "C_CHANGE_CONDITION": [replace(mx, version="1.2", rules=[replace(r, conditions=("c2",)) if r.rule_id == "x2" else r for r in mx.rules]), my],
        "D_LAB_RULE_CHANGE": "labs_v2 해석 규칙 변경 = 파생 사건 재생성(검사 계층) — 엔진 인덱스 영향 없음, 해당 literal 성분만 재계산",
        "E_PROHIBIT_RULE": [replace(mx, version="1.3", rules=[replace(r, status="PROHIBITED") if r.rule_id == "x3" else r for r in mx.rules]), my],
        "F_GUIDELINE_VERSION": [replace(mx, version="2.0", rules=[replace(r, source=(("id", "SYN-v2"),)) if r.rule_id == "x1" else r for r in mx.rules]), my],
        "G_SHARED_CONCEPT": [replace(mx, version="1.4", concept_map={"s": "STD:S"}), replace(my, version="1.4", concept_map={"u": "STD:S"})],
        "H_CROSS_DEPENDENCY": [mx, M("Y", "Y", ry + [R("y2", ("cue:X",), "do:CONSIDER:y_eval")], version="1.5")],
    }
    kb0 = EN.build_kb([mx, my])
    st = INC.IncState()
    base = INC.evaluate_inc_safe(kb0, rec, st)
    rows = []
    for name, mods in changes.items():
        if isinstance(mods, str):
            rows.append({"change": name, "note": mods})
            continue
        t0 = time.perf_counter()
        kb = EN.build_kb(mods)
        tb = time.perf_counter() - t0
        st2 = INC.IncState(cache=dict(st.cache))
        r = INC.evaluate_inc_safe(kb, rec, st2)
        b0 = EN.evaluate(kb, rec, "04B-B0")
        rows.append({"change": name, "engine_code_changes": 0, "index_rebuild_s": round(tb, 6), "equal_B0": not CP.compare(b0, r), **st2.last_log,
                     "status_before": {m: d.status for m, d in base.decisions.items()}, "status_after": {m: d.status for m, d in r.decisions.items()},
                     "actions_after": FX.fixed_action_categories(r)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    meta = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "realdata": "NONE", "baseline": json.loads((ROOT / "phase_a" / "BASELINE_FROZEN.json").read_text(encoding="utf-8")),
            "steps": {}}
    kbcache = {}
    for name, fn in (("s1_semantic.csv", lambda: s1(kbcache)), ("s2_random.csv", lambda: s2(5 if a.quick else 25)), ("s3_transform.csv", lambda: s3(4 if a.quick else 16)),
                     ("s4_incremental.csv", s4), ("s5_mutation.csv", s5), ("s6_performance.csv", lambda: s6(a.quick, out)), ("s7_maintenance.csv", s7)):
        t0 = time.perf_counter()
        rows = fn()
        wcsv(out / name, rows)
        meta["steps"][name] = {"rows": len(rows), "seconds": round(time.perf_counter() - t0, 2)}
        print(name, meta["steps"][name], flush=True)
    (out / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "DONE").write_text("ok\n", encoding="utf-8")


if __name__ == "__main__":
    main()

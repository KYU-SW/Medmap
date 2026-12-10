"""EXP-DO-04-R1 실행기 v5(FINAL PHASE A). v1~v4 무수정 보존. 비교군·조합(B0~B5·FLAT, F0~F9)·차이 유형·중요 불일치 중단은 v4 와 같다.

v4 대비 수정(각 항목 = FINAL 프롬프트 PHASE A 지적):
  A 실제 분기: v3 추출기 rows·extra·copd·audit 를 01A 사례와 병합(src/merge_v3) — 합성 시험과 실제 분기가 같은 assemble() 을 쓴다.
     01a 모드(F0 기준·F2 B0 고정 조건)는 01A 사례 그대로, v3 모드는 병합 사례.
  B·C·D 추출기 v3(src/extract_v3: 트로포닌 종류·검체 종류·02A 문맥).
  E 가용성 v3(src/availability_v3: 검색 범위 증거, SOURCE_UNCHECKED 대 ABSENT, 주·추가 사유).
  F 실제 분기 메모리: 적재·조립·비교 단계별 tracemalloc 최고치 + 프로세스 최대 RSS 를 봉인 결과에 기록(별도 합성 측정이 아님).
관문: governance_v5.gate_v5(사용자 승인 경로 USER_AUTHORIZED_AUTOMATED_VALIDATION 또는 기존 RG RUN 경로) — 통과 전 데이터 접근 없음.
실제 분기 표준 출력: 'SEALED_WRITTEN' 또는 'REFUSED:<사유 코드>' / 'FAILED:<예외 종류>' 만(예외 메시지·환자 값 출력 금지).
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import statistics
import sys
import time
import tracemalloc
import traceback
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

_GUARD = "MEDMAP_UNITTEST_NEVER_REALDATA"
_GUARD_AT_START = os.environ.get(_GUARD)        # import 전 값. 합성 경로 _paths(fix·temporal·r2·step3a)가 import 시 무조건 1 로 설정한다 →
                                                # v4 실제 분기는 이 때문에 관문이 항상 거부(고정 BLOCK)였다. v5 는 --real 에서만 시작 값으로 되돌린다.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _paths  # noqa: E402,F401
import run_04r1 as V1  # noqa: E402
import run_04r1_v2 as V2  # noqa: E402
import run_04r1_v4 as V4  # noqa: E402

L5_ITEMS = V4.L5_ITEMS
MAPS = V4.MAPS
SEVERE = V2.SEVERE
SEALED = Path.home() / "medmap_exp_do04_r1_sealed_v5"


def assemble(case01, tables_p, subject, stay):
    """01A 사례 + 원천 테이블(그 환자) → v3 추출 → 병합. 실제·합성 공통."""
    from src import extract_v3 as X3, merge_v3 as M3
    rows, extra, copd, audit, scope, ctx = X3.extract(tables_p, case01.case_key, subject, stay, case01.intime, case01.t1)
    case3, extra3, audit3, mau = M3.merge(case01, rows, extra, copd, audit, ctx)
    return dict(case01=case01, case3=case3, extra=extra3, audit=audit3, scope=scope, ctx=[(c, a) for c, a, _q in ctx], merge=mau)


def run(cx, cases, stop=True):
    from src import build as BL, availability_v3 as AV
    kb, s = cx.K["K1"]
    bk, bs = cx.base_kb
    fk, fs = cx.K["FLAT"]
    out = {k: Counter() for k in ("F0", "F1", "F2", "F3", "F5_B2_B3", "F5_B3_FLAT", "F6", "F7", "F9", "avail", "avail_secondary", "levels", "l5", "reuse",
                                  "merge", "ctx", "fallback")}
    times = {}
    stopped = None

    def tm(name, fn):
        t = time.perf_counter()
        r = fn()
        times.setdefault(name, []).append(time.perf_counter() - t)
        return r
    for C in cases:
        case01, case3, extra, audit, scope = C["case01"], C["case3"], C["extra"], C["audit"], C["scope"]
        out["merge"].update(C["merge"])
        out["ctx"].update(f"{c}:{a}" for c, a in C["ctx"])
        st_inc = {}
        for tp, T in cx.ST.timepoints(case01):
            recs = {}
            for mp in MAPS:
                for hyp in ("H0", "H1"):
                    for mode in ("01a", "v3"):
                        need = (mode == "v3" and (hyp == "H0" or mp == "MAP-04A")) or (mode == "01a" and ((mp, hyp) in (("MAP-04A", "H0"), ("MAP-R1", "H1"))))
                        if need:
                            recs[(mp, hyp, mode)] = tm("A_build_record", lambda: BL.record(cx, case3 if mode == "v3" else case01,
                                                                                           extra if mode == "v3" else (), T, mp, V1.HYPS[hyp],
                                                                                           "v2" if mode == "v3" else "01a"))
            res = {}
            for key, rec in recs.items():
                b3 = tm("B3_full", lambda: cx.EF.evaluate(kb, s, rec, "04B-B0")[0])
                b4 = tm("B4_b6s_v2", lambda: cx.E3.evaluate(kb, s, rec)[0])
                st = st_inc.setdefault(key, cx.IT.TempState())
                b5 = tm("B5_temporal_inc", lambda: cx.I3.evaluate(kb, s, rec, st, "TEMP-B3", key, opt=True)[0])
                for name, x, grp in (("B4", b4, "F6"), ("B5", b5, "F7")):
                    out["fallback"][f"{name}:{'FALLBACK_B0' if 'FALLBACK_B0' in (getattr(x, 'fallback', '') or '') else 'NONE'}"] += 1
                    c = cx.CF.classify(cx.CT.compare(b3, x))
                    out[grp][f"{name}:{c}"] += 1
                    if stop and c in SEVERE:
                        stopped = f"{grp}:{name}:{c}:{tp}"
                        raise V2.SevereMismatch(stopped)
                out["reuse"][f"{tp}:reused"] += st.log.get("reused_rules") or 0
                out["reuse"][f"{tp}:selected"] += st.log.get("selected") or 0
                res[key] = b3
            a, b = res[("MAP-04A", "H0", "01a")], res[("MAP-04A", "H0", "v3")]
            out["F0"].update(V4.types_of(a, b))
            st1 = {mp: tuple(sorted((m, d.status) for m, d in res[(mp, "H0", "v3")].decisions.items())) for mp in MAPS}
            out["F1"].update(f"{mp}_vs_MAP-04A:{'SAME' if st1[mp] == st1['MAP-04A'] else 'TYPE1'}" for mp in MAPS if mp != "MAP-04A")
            rec_b = recs[("MAP-R1", "H1", "01a")]
            b0 = tm("B0_03a_r1", lambda: cx.ST.run_case(cx.store03, cx.mis, case01, tp, T, cx.CM.StandardMappingTable()))
            b1 = tm("B1_base_full", lambda: cx.EF.evaluate(bk, bs, rec_b, "04B-B0")[0])
            for m, v in b0["C"].items():
                d1 = b1.decisions.get(m)
                out["F2"][f"{m}:{'SAME' if d1 is not None and d1.status == v['status'] else 'DIFF'}"] += 1
            rv = recs[("MAP-04A", "H0", "v3")]
            b1v = tm("B1_base_full", lambda: cx.EF.evaluate(bk, bs, rv, "04B-B0")[0])
            out["F3"].update(V4.types_of(b1v, b))
            b2 = tm("B2_independent", lambda: V4.independent(cx, rv))
            out["F5_B2_B3"].update(V4.types_of(b2, b))
            fl = tm("FLAT", lambda: cx.EF.evaluate(fk, fs, rv, "04B-B0")[0])
            out["F5_B3_FLAT"].update(V4.types_of(b, fl, flat=True))
            out["F9"].update(V4.types_of(b, res[("MAP-04A", "H1", "v3")]))
            for it in AV.ITEMS:
                r = AV.classify(it, audit, scope, rv, T, kb, b)
                out["avail"][f"{tp}:{it}:{r['status']}"] += 1
                out["avail_secondary"].update(f"{tp}:{it}:{x.split(':')[0]}" for x in r["secondary"])
                for k2, v in r["levels"].items():
                    out["levels"][f"{tp}:{it}:{k2}"] += int(v)
            if tp == "T1":
                base = ({m: d.status for m, d in b.decisions.items()}, b.final_actions)
                for it in L5_ITEMS:
                    r = AV.classify(it, audit, scope, rv, T, kb, b)
                    if not r["levels"]["L5c"]:
                        continue
                    lits = set(AV.ENGINE[it]) | {f"RAW:{it}"}
                    ids = {e.event_id for e in rv.events if e.concept in lits}
                    par = set()
                    for e in rv.events:
                        if e.concept in lits:
                            par |= set(filter(None, dict(e.provenance or ()).get("parents", "").split(",")))
                    keep = tuple(e for e in rv.events if e.event_id not in ids | par)
                    x = cx.EF.evaluate(kb, s, cx.P2.interpret(SimpleNamespace(patient_id=rv.patient_id, as_of=T, events=keep), []), "04B-B0")[0]
                    changed = ({m: d.status for m, d in x.decisions.items()}, x.final_actions) != base
                    users = [r2 for r2 in kb.rules if {y.lstrip("-") for y in r2.premises + r2.conditions} & set(AV.ENGINE[it]) and b.established.get(f"{r2.module_id}/{r2.rule_id}")]
                    indep = any(b.established.get(f"{r2.module_id}/{r2.rule_id}") and r2.conclusion == u.conclusion and
                                not ({y.lstrip("-") for y in r2.premises + r2.conditions} & set(AV.ENGINE[it])) for u in users for r2 in kb.rules)
                    out["l5"][f"{it}:{'L5d_CHANGED' if changed else ('L5e_KEPT_INDEPENDENT' if indep else 'USED_NO_CHANGE_NO_INDEPENDENT_SUPPORT')}"] += 1
    out["time"] = {k: {"n": len(v), "median_ms": 1000 * statistics.median(v), "p90_ms": 1000 * sorted(v)[int(0.9 * (len(v) - 1))]} for k, v in times.items()}
    out["stopped"] = stopped
    return out


class Mem:
    """실제 실행 경로 단계별 메모리(tracemalloc 최고치 KiB) + 프로세스 최대 RSS(KiB)."""

    def __init__(self):
        self.stages = {}

    def stage(self, name, fn):
        tracemalloc.start()
        t = time.perf_counter()
        try:
            return fn()
        finally:
            self.stages[name] = {"peak_traced_kib": round(tracemalloc.get_traced_memory()[1] / 1024, 1), "sec": round(time.perf_counter() - t, 3)}
            tracemalloc.stop()

    def summary(self):
        return {"stages": self.stages, "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def synthetic_cases(drop_flags=True):
    from src import synth_v3 as SV
    out = []
    for p, _e, c in SV.cohort_v3():
        c01 = SV.emulate_01a(p, drop_copd=bool(c.get("_drop_copd_in_01a")))
        out.append(assemble(c01, p["tables"], p["subject"], p["stay"]))
    return out


def _real(a):
    import governance_v5 as G
    G.gate_v5(a.real, a.i_have_approval, SEALED, isolated_output=G.isolated_output_ok(SEALED))   # 통과 전 데이터 접근 없음(개정 2: 출력 격리 검증)
    m = Mem()
    cx = V4.CtxV4()
    import run_dev_pilot as P01
    from src import loader_real as LR, loader_real_v3 as LR3
    struct, chk, ids = m.stage("load_cohort", lambda: LR.load_cohort_with_ids(lambda _m: None))
    if not chk["matches_01a_reported_counts"]:
        raise V1.Refused("COHORT_MISMATCH")
    tabs = m.stage("load_tables", lambda: LR3.load_tables({v[0] for v in ids.values()}, {v[1] for v in ids.values()}, P01.H, P01.ED))

    def build():
        out = []
        for c in struct:
            subj, stay, _h = ids[c.case_key]
            out.append(assemble(c, LR.per_patient(tabs, subj), subj, stay))
        return out
    cases = m.stage("assemble", build)
    del tabs, ids
    d = SEALED / a.real
    d.mkdir(parents=True, mode=0o700)
    res = m.stage("compare", lambda: run(cx, cases, stop=True))
    res["memory"] = m.summary()
    fd = os.open(d / "sealed_v5.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(V1.jsonable(res), f, ensure_ascii=False, indent=1, default=str)
    return d


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", metavar="OUT")
    g.add_argument("--real", metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args(argv)
    if a.real:
        if _GUARD_AT_START is None:
            os.environ.pop(_GUARD, None)      # 시작 시 없던 값만 되돌림(unittest·pytest 적재 검사는 gate_v5 가 그대로 함)
        import governance_v5 as G
        try:
            _real(a)
        except (V1.Refused, G.Refused) as e:
            print(f"REFUSED:{str(e)[:400]}")                             # 관문 사유 코드(C01~C14 등 — 데이터 접근 전이라 환자 정보 없음)
            return 2
        except Exception as e:  # noqa: BLE001 — 실데이터 예외 메시지에 환자 값이 섞일 수 있어 종류만 출력, 전문은 봉인 폴더(600)에만
            p = SEALED / f"_errors_{a.real}.txt"
            SEALED.mkdir(parents=True, mode=0o700, exist_ok=True)
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(traceback.format_exc())
            print(f"FAILED:{type(e).__name__}")
            return 1
        print("SEALED_WRITTEN")
        return 0
    sys.path.insert(0, str(_paths.EXP / "exp_do04b_fix"))
    import _common  # noqa: F401  (실데이터 차단 가드)
    m = Mem()
    cx = V4.CtxV4()
    cases = m.stage("assemble_synthetic", synthetic_cases)
    res = m.stage("compare", lambda: run(cx, cases))
    res = V1.jsonable(res)
    res["memory"] = m.summary()
    res["n_cases"], res["mode"] = len(cases), "DRY_RUN_SYNTHETIC_V5"
    p = Path(a.dry_run)
    p.mkdir(parents=True, exist_ok=False)
    (p / "dry_run_v5.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("F0", "F3", "F5_B3_FLAT", "F6", "F7", "fallback", "merge", "ctx", "memory", "stopped")}, ensure_ascii=False, default=str)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())

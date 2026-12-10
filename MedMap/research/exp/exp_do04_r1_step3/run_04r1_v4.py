"""EXP-DO-04-R1 실행기 v4(STEP 3-A). v1~v3 무수정. 관문 = v2 gate_v2(테스트 거부 → 플래그 → RG RUN·lock → FREEZE → 승인 JSON·해시) 그대로.

비교군(같은 R2 시간 파이프라인·labs_v3·행동 안전 정책·판단 시점 T0/T1):
  R1-B0  03A-R1 run_case(기존 방식, 01A 행 입력 — 입력 계층이 다르므로 상태만 비교)
  R1-B1  기존 지식(03A 모듈) + 전체 그래프          R1-B2  확장 지식(K1) + 질병별 독립(모듈별 단독 지식으로 전체 그래프)
  R1-B3  K1 + 전체 그래프 통합                       R1-B4  K1 + B6s-v2(STEP 3-A 수정 선택)
  R1-B5  K1 + 시간 기반 증분(PERF-B4 + 선택 v2)      R1-FLAT K1 규칙 전부를 한 모듈(같은 지식·추론 권한)
사전 등록 최소 조합(PREREG_04R1_v4.md, 실행 전 고정): 요인 하나만 바뀌게
  F0 추출기(01a↔v2: B3, MAP-04A, H0)  F1 매핑(MAP-R1/04/04A/SENS: B3, v2, H0)  F2 계층(B0↔B1: 01a, MAP-R1, H1 — B0 의 고정 조건)
  F3 지식(B1↔B3: v2, MAP-04A, H0)  F5 통합(B2↔B3↔FLAT: v2, MAP-04A, H0)  F6 부분(B3↔B4: 전 조합)  F7 증분(B3↔B5: 전 조합, T0→T1)  F9 가설(H0↔H1: B3, v2, MAP-04A)
차이 유형: TYPE1 질병 판단 / TYPE2 처분·검토 요청 / TYPE3 행동 권고 / TYPE4 발화 규칙·적용 조건 / TYPE5 근거·설명 / TYPE6 경고만 / TYPE7 차이 없음.
중요 불일치(compare_fix 분류 C·D·E·F, B4·B5 대 B3) → 즉시 중단(SevereMismatch), 결과 확정 안 함.
L0~L5e: 원천 가용성 분류(src/availability) + 사전 고정 대표 항목 통제 제거(L5d·L5e — 알고리즘 내부 근거 의존성 분석, 인과·치료 효과 아님).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _paths  # noqa: E402,F401
import run_04r1 as V1  # noqa: E402
import run_04r1_v2 as V2  # noqa: E402
import run_04r1_v3 as V3  # noqa: E402

L5_ITEMS = ("COPD_DX", "HR", "RR", "SPO2", "CC_DYSPNEA", "CC_CHEST_PAIN", "DDIMER", "CRP", "EGFR", "SAO2")
MAPS = tuple(V1.MAPS)
SEVERE = V2.SEVERE


class CtxV4(V3.CtxR2):
    def __init__(self):
        super().__init__()
        from md3a import engine3a, inc3a
        from mdtemp import compare_t
        self.E3, self.I3, self.CT = engine3a, inc3a, compare_t
        kb, s = self.K["base"]
        self.base_kb = (kb, s)


def types_of(a, b, flat=False) -> list:
    t = []
    if flat:
        if a.claims != b.claims:
            t.append("TYPE1")
    else:
        if {m: d.status for m, d in a.decisions.items()} != {m: d.status for m, d in b.decisions.items()}:
            t.append("TYPE1")
        if a.dispositions != b.dispositions:
            t.append("TYPE2")
    if getattr(a, "final_actions", None) != getattr(b, "final_actions", None):
        t.append("TYPE3")
    if _fired_norm(a, False) != _fired_norm(b, flat):
        t.append("TYPE4")
    if not flat and getattr(a, "evidence", None) != getattr(b, "evidence", None):
        t.append("TYPE5")
    if not t and sorted(x[1:] for x in a.alerts) != sorted(x[1:] for x in b.alerts):
        t.append("TYPE6")
    return t or ["TYPE7"]


def _fired_norm(r, flat):
    """발화 규칙 키를 '모듈:규칙' 으로 통일(FLAT 규칙 id 는 이미 '모듈:규칙')."""
    return {(k[1] if flat else f"{k[0]}:{k[1]}") for k, e in (r.rule_evals or {}).items() if e.firing.startswith("FIRED")}


def independent(cx, rec):
    """R1-B2: 모듈별 단독 지식(다른 모듈 결론 공유 없음)으로 각자 전체 그래프 → 판단·행동 합침."""
    out = SimpleNamespace(decisions={}, dispositions={}, final_actions={}, alerts=[], rule_evals={}, claims={}, evidence={})
    for mid, (k, s) in cx.single.items():
        r = cx.EF.evaluate(k, s, rec, "04B-B0")[0]
        out.decisions.update(r.decisions)
        out.dispositions.update(r.dispositions)
        out.final_actions.update(r.final_actions)
        out.alerts += r.alerts
        out.rule_evals.update(r.rule_evals)
    return out


def run(cx, cases, mode_inputs, stop=True):
    """cases: (StructCase(01A 행), extra_v2, audit, tables_checked). mode_inputs: 'synthetic' | 'real'."""
    from src import build as BL, availability as AV
    kb, s = cx.K["K1"]
    bk, bs = cx.base_kb
    fk, fs = cx.K["FLAT"]
    out = {k: Counter() for k in ("F0", "F1", "F2", "F3", "F5_B2_B3", "F5_B3_FLAT", "F6", "F7", "F9", "avail", "levels", "l5", "reuse")}
    times = {}
    stopped = None

    def tm(name, fn):
        t = time.perf_counter()
        r = fn()
        times.setdefault(name, []).append(time.perf_counter() - t)
        return r
    for case, extra, audit, checked in cases:
        st_inc = {}
        for tp, T in cx.ST.timepoints(case):
            recs = {}
            for mp in MAPS:
                for hyp in ("H0", "H1"):
                    for mode in ("01a", "v2"):
                        need = (mode == "v2" and (hyp == "H0" or mp == "MAP-04A")) or (mode == "01a" and ((mp, hyp) in (("MAP-04A", "H0"), ("MAP-R1", "H1"))))
                        if need:
                            recs[(mp, hyp, mode)] = tm("A_build_record", lambda: BL.record(cx, case, extra if mode == "v2" else (), T, mp, V1.HYPS[hyp], mode))
            res = {}
            for key, rec in recs.items():
                b3 = tm("B3_full", lambda: cx.EF.evaluate(kb, s, rec, "04B-B0")[0])
                b4 = tm("B4_b6s_v2", lambda: cx.E3.evaluate(kb, s, rec)[0])
                st = st_inc.setdefault(key, cx.IT.TempState())
                b5 = tm("B5_temporal_inc", lambda: cx.I3.evaluate(kb, s, rec, st, "TEMP-B3", key, opt=True)[0])
                for name, x, grp in (("B4", b4, "F6"), ("B5", b5, "F7")):
                    c = cx.CF.classify(cx.CT.compare(b3, x))
                    out[grp][f"{name}:{c}"] += 1
                    if stop and c in SEVERE:
                        stopped = f"{grp}:{name}:{c}:{tp}"
                        raise V2.SevereMismatch(stopped)
                out["reuse"][f"{tp}:reused"] += st.log.get("reused_rules") or 0
                out["reuse"][f"{tp}:selected"] += st.log.get("selected") or 0
                res[key] = b3
            # F0 추출기
            a, b = res[("MAP-04A", "H0", "01a")], res[("MAP-04A", "H0", "v2")]
            out["F0"].update(types_of(a, b))
            # F1 매핑
            st1 = {mp: tuple(sorted((m, d.status) for m, d in res[(mp, "H0", "v2")].decisions.items())) for mp in MAPS}
            out["F1"].update(f"{mp}_vs_MAP-04A:{'SAME' if st1[mp] == st1['MAP-04A'] else 'TYPE1'}" for mp in MAPS if mp != "MAP-04A")
            # F2 계층(B0 03A-R1 대 B1)
            rec_b = recs[("MAP-R1", "H1", "01a")]
            b0 = tm("B0_03a_r1", lambda: cx.ST.run_case(cx.store03, cx.mis, case, tp, T, cx.CM.StandardMappingTable()))
            b1 = tm("B1_base_full", lambda: cx.EF.evaluate(bk, bs, rec_b, "04B-B0")[0])
            for m, v in b0["C"].items():
                d1 = b1.decisions.get(m)
                out["F2"][f"{m}:{'SAME' if d1 is not None and d1.status == v['status'] else 'DIFF'}"] += 1
            # F3 지식
            rv = recs[("MAP-04A", "H0", "v2")]
            b1v = tm("B1_base_full", lambda: cx.EF.evaluate(bk, bs, rv, "04B-B0")[0])
            out["F3"].update(types_of(b1v, b))
            # F5 통합
            b2 = tm("B2_independent", lambda: independent(cx, rv))
            out["F5_B2_B3"].update(types_of(b2, b))
            fl = tm("FLAT", lambda: cx.EF.evaluate(fk, fs, rv, "04B-B0")[0])
            out["F5_B3_FLAT"].update(types_of(b, fl, flat=True))
            # F9 가설
            out["F9"].update(types_of(b, res[("MAP-04A", "H1", "v2")]))
            # 가용성·L0~L5c
            for it in AV.ITEMS:
                stt, why, lv = AV.classify(it, audit, rv, T, kb, b, "v2", tables_checked=checked)
                out["avail"][f"{tp}:{it}:{stt}"] += 1
                for k2, v in lv.items():
                    out["levels"][f"{tp}:{it}:{k2}"] += int(v)
            # L5d·L5e(T1, 대표 항목, 사전 고정)
            if tp == "T1":
                base = ({m: d.status for m, d in b.decisions.items()}, b.final_actions)
                for it in L5_ITEMS:
                    stt, _w, lv = AV.classify(it, audit, rv, T, kb, b, "v2", tables_checked=checked)
                    if not lv["L5c"]:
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
                    users = [r for r in kb.rules if {y.lstrip("-") for y in r.premises + r.conditions} & set(AV.ENGINE[it]) and b.established.get(f"{r.module_id}/{r.rule_id}")]
                    indep = any(b.established.get(f"{r2.module_id}/{r2.rule_id}") and r2.conclusion == u.conclusion and
                                not ({y.lstrip("-") for y in r2.premises + r2.conditions} & set(AV.ENGINE[it])) for u in users for r2 in kb.rules)
                    out["l5"][f"{it}:{'L5d_CHANGED' if changed else ('L5e_KEPT_INDEPENDENT' if indep else 'USED_NO_CHANGE_NO_INDEPENDENT_SUPPORT')}"] += 1
    out["time"] = {k: {"n": len(v), "median_ms": 1000 * statistics.median(v), "p90_ms": 1000 * sorted(v)[int(0.9 * (len(v) - 1))]} for k, v in times.items()}
    out["stopped"] = stopped
    return out


def memory(cx, cases):
    from src import build as BL
    kb, s = cx.K["K1"]
    out = {}
    for name in ("B3_full", "B4_b6s_v2", "B5_temporal_inc"):
        tracemalloc.start()
        for case, extra, _a, _c in cases:
            st = cx.IT.TempState()
            for tp, T in cx.ST.timepoints(case):
                rec = BL.record(cx, case, extra, T, "MAP-04A", False, "v2")
                if name == "B3_full":
                    cx.EF.evaluate(kb, s, rec, "04B-B0")
                elif name == "B4_b6s_v2":
                    cx.E3.evaluate(kb, s, rec)
                else:
                    cx.I3.evaluate(kb, s, rec, st, "TEMP-B3", ("MAP-04A", "H0"), opt=True)
        out[name] = round(tracemalloc.get_traced_memory()[1] / 1024, 1)
        tracemalloc.stop()
    return out


def public_summary(res, min_cell=10):
    """공개 요약: 판정 라벨·비율 범주만. 실데이터에서는 셀 < min_cell 를 '<10' 으로, 비교군 차분 역산 방지를 위해 수치 차이는 내지 않는다."""
    return {"F6_labels": sorted({k.split(":")[1] for k in res["F6"]}), "F7_labels": sorted({k.split(":")[1] for k in res["F7"]}), "stopped": res["stopped"],
            "F5_flat_types": sorted({k for k in res["F5_B3_FLAT"]}), "note": "실데이터 공개 시 작은 셀·차분 점검 후 라벨만"}


def synthetic_cases(cx):
    from src import synth, build as BL
    out = []
    for p, _exp in synth.cohort():
        case, extra, audit = BL.struct_case(p, "v2")
        out.append((case, extra, audit, True))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", metavar="OUT")
    g.add_argument("--real", metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args(argv)
    if a.real:
        V2.gate_v2(a.real, a.i_have_approval)                                 # 관문 통과 전 데이터 접근 없음
        cx = CtxV4()
        import run_dev_pilot as P01
        from src import loader_real as LR, build as BL
        from src.extract_v2 import extract
        struct, chk, ids = LR.load_cohort_with_ids(lambda m: None)
        if not chk["matches_01a_reported_counts"]:
            raise V1.Refused("코호트 불일치 — 중단")
        tabs = LR.load_tables({v[0] for v in ids.values()}, {v[1] for v in ids.values()}, P01.H, P01.ED)
        cases, parity = [], Counter()
        for c in struct:
            subj, stay, _h = ids[c.case_key]
            rows, extra, copd, audit = extract(LR.per_patient(tabs, subj), c.case_key, subj, stay, c.intime, c.t1, "v2")
            parity["01A_rows_eq_v2_01a_rows" if len(rows) == len(c.rows) else "01A_rows_ne_v2_01a_rows"] += 1
            cases.append((c, extra, audit, True))
        del tabs, ids
        d = V1.SEALED / a.real
        d.mkdir(parents=True, mode=0o700)
        res = run(cx, cases, "real")
        res["parity"] = parity
        fd = os.open(d / "sealed_v4.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(V1.jsonable(res), f, ensure_ascii=False, indent=1, default=str)
        print("SEALED_WRITTEN")                                                  # 환자 수준 정보·수치를 표준 출력에 내지 않는다
        return 0
    sys.path.insert(0, str(_paths.EXP / "exp_do04b_fix"))
    import _common  # noqa: F401  (실데이터 차단 가드)
    cx = CtxV4()
    cases = synthetic_cases(cx)
    res = run(cx, cases, "synthetic")
    res = V1.jsonable(res)
    res["memory_kib"] = memory(cx, cases)
    res["public_summary"] = public_summary(res)
    res["n_cases"], res["mode"] = len(cases), "DRY_RUN_SYNTHETIC_SOURCE_TABLES_V4"
    p = Path(a.dry_run)
    p.mkdir(parents=True, exist_ok=False)
    (p / "dry_run_v4.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("F0", "F1", "F2", "F3", "F5_B2_B3", "F5_B3_FLAT", "F6", "F7", "F9", "l5", "reuse", "memory_kib", "public_summary")},
                     ensure_ascii=False, default=str)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""EXP-DO-04-R1 실행기 v3(04B-TEMPORAL-R2 연결). v1·v2 무수정, import 해서 재사용(관문 = v2 gate_v2 그대로: 테스트 거부 → 플래그 → RG RUN·lock → FREEZE → 승인 JSON·해시).

v2 대비 추가(합성 환경에서 구현·시험, 실데이터 분기는 실행된 적 없음):
  - R2 기록 계층(정정·철회 수정) 파이프라인
  - 채택 증분 알고리즘 ADOPTED(성능 결과로 확정)
  - R1-FLAT: 같은 지식(K1)의 규칙 전부를 한 모듈(공통 규칙 엔진)에 넣어 같은 입력으로 실행 — 결론·최종 행동만 비교(모듈별 판단은 정의상 없음)
  - L0~L4 단계별 의료정보 전달 집계(개념별): L0 원 행 / L1 데이터 계약 근거 / L2 표준 개념 연결 / L3 환자 기록 사건 / L4 추론 입력(사실 TRUE·FALSE)
  - L5d·L5e 통제된 근거 제거(사전 고정: 변형 MAP-04A·H0, 앞 LIMIT_L5 사례, 시점 T1, L4 개념 각각) — 알고리즘 내부 의존성 분석(인과 아님)
  - 단계별 시간(그래프 구성·검사·시간 해석·B0·B6s·증분·FLAT) + 별도 메모리 측정(tracemalloc)
  - 중요 불일치(C·D·E·F) 즉시 중단(v2 와 같음, FLAT 비교는 정의상 다른 구조라 중단 조건 아님)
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
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_04r1 as V1  # noqa: E402
import run_04r1_v2 as V2  # noqa: E402

EXP = V1.EXP
ADOPTED = {"mode": "TEMP-B3", "opt": True}     # PERF-B4(성능 결과로 확정 — REPORT 참조)
LIMIT_L5 = 3
KEY_CONCEPTS = ("RR", "HR", "SPO2", "SBP", "TEMP", "DDIMER", "BNP", "TROPONIN", "CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "HX_VTE",
                "HX_MALIGNANCY", "AGE_OVER_65", "COPD_DX")


class CtxR2(V2.CtxT):
    def __init__(self):
        super().__init__()
        sys.path.insert(0, str(EXP / "exp_do04b_temporal_r2"))
        import _paths  # noqa: F401
        from mdr2 import inc_r2, pipeline_r2
        from md04.model import Module
        self.I2, self.P2 = inc_r2, pipeline_r2
        kb, s = self.K["K1"]
        flat = Module("FLAT", "flat+" + "+".join(m.version for m in s.modules), "MM:FLAT",
                      [replace(r, module_id="FLAT", rule_id=f"{r.module_id}:{r.rule_id}") for m in s.modules for r in m.rules],
                      [replace(c, module_id="FLAT") for m in s.modules for c in m.constraints], scope="R1-FLAT: 모듈 경계 없음")
        self.K["FLAT"] = self._kb([flat], s.extras)


def build_v3(cx, case, T, mp, hyp):
    """v1 build_record 와 같은 경로 + 단계 집계용 중간 산출(cv)."""
    from ontology.patient_kg import build_patient_kg
    if mp == "MAP-R1":
        cv = cx.ST.convert_case(case, T, cx.CM.StandardMappingTable(), "LOCAL_TERM_CONFIRMED", with_hypothesis=hyp)
    else:
        cv = cx.ST.convert_case(case, T, V1.var_table(cx, mp), "COHORT_DEFINITION", with_hypothesis=hyp)
    rec0, _av = V1.build_record(cx, case, T, mp, hyp)
    return cv, rec0


def levels(case, cv, rec):
    out = {}
    rows = Counter(r["concept"] for r in case.rows)
    for c in KEY_CONCEPTS:
        if c == "COPD_DX":
            l0 = len(case.copd_records) > 0
            l1 = any(e.diagnosis_status is not None and e.code_system for e in cv.evidences)
            l2 = any(e.concept_id == "MM:COPD" for e in cv.evidences)
            l3 = any(e.concept == "dx:MM:COPD" for e in rec.events)
            l4 = rec.fact("dx:MM:COPD").value in ("TRUE", "FALSE")
        else:
            l0 = rows.get(c, 0) > 0
            evs = [e for e in cv.evidences if e.concept_name == c]
            l1 = bool(evs)
            l2 = any(not str(e.concept_id).startswith("UNMAPPED") for e in evs)
            cids = {e.concept_id for e in evs} | {e.test_concept_id for e in evs if getattr(e, "test_concept_id", None)}
            l3 = any(e.concept in cids or e.concept == f"RAW:{c}" for e in rec.events)
            l4 = any(rec.fact(x).value in ("TRUE", "FALSE") for x in cids if x)
        out[c] = (l0, l1, l2, l3, l4)
    return out


def run_cases(cx, cases, maps=tuple(V1.MAPS), hyps=tuple(V1.HYPS), strict=True):
    out = {"compare": Counter(), "flat": Counter(), "levels": Counter(), "l5": Counter(), "time_uncertain": Counter(), "reuse": Counter(),
           "inc": Counter(), "fail": Counter(), "stopped": None}
    times = {}
    kb, s = cx.K["K1"]
    fk, fs = cx.K["FLAT"]
    l5_done = 0
    for mp in maps:
        for h in hyps:
            for case in cases:
                st = cx.IT.TempState()
                for tp, T in cx.ST.timepoints(case):
                    t = time.perf_counter()
                    cv, rec0 = build_v3(cx, case, T, mp, V1.HYPS[h])
                    t1 = time.perf_counter()
                    rec = cx.P2.interpret(SimpleNamespace(patient_id=rec0.patient_id, as_of=T, events=rec0.events), [])
                    t2 = time.perf_counter()
                    times.setdefault("A_graph_build", []).append(t1 - t)
                    times.setdefault("B_temporal_lab_time_interpret", []).append(t2 - t1)
                    out["time_uncertain"].update(rec.uncertain_reasons.values())
                    for c, lv in levels(case, cv, rec).items():
                        for i, ok in enumerate(lv):
                            out["levels"][f"{c}:L{i}"] += int(ok)
                        out["levels"][f"{c}:n"] += 1
                    res = {}
                    for name, fn in (("B3_full", lambda: cx.EF.evaluate(kb, s, rec, "04B-B0")[0]),
                                     ("B4_B6s", lambda: cx.EF.evaluate(kb, s, rec, "04B-B6s")[0]),
                                     ("B5_adopted_inc", lambda: cx.I2.evaluate(kb, s, rec, st, ADOPTED["mode"], (mp, h), opt=ADOPTED["opt"])[0]),
                                     ("FLAT", lambda: cx.EF.evaluate(fk, fs, rec, "04B-B0")[0])):
                        t = time.perf_counter()
                        res[name] = fn()
                        times.setdefault(name, []).append(time.perf_counter() - t)
                    for name in ("B4_B6s", "B5_adopted_inc"):
                        c = cx.CF.classify(cx.CF.compare(res["B3_full"], res[name]))
                        out["compare"][f"{name}:{c}"] += 1
                        if strict and c in V2.SEVERE:
                            out["stopped"] = f"{name}:{c}"
                            raise V2.SevereMismatch(f"{name} 전체/부분 중요 불일치 {c} — 실행 중단")
                    fl = res["FLAT"]
                    full = res["B3_full"]
                    out["flat"]["claims_equal" if {k: v for k, v in fl.claims.items()} == full.claims else "claims_differ"] += 1
                    out["flat"]["final_actions_equal" if fl.final_actions == full.final_actions else "final_actions_differ"] += 1
                    out["reuse"][f"{tp}:reused"] += st.log.get("reused_rules") or 0
                    out["reuse"][f"{tp}:selected"] += st.log.get("selected") or 0
                    if mp == "MAP-04A" and h == "H0" and tp == "T1" and l5_done < LIMIT_L5:
                        l5_done += 1
                        base = ({m: d.status for m, d in full.decisions.items()}, full.final_actions)
                        for c, lv in levels(case, cv, rec).items():
                            if not lv[4]:
                                continue
                            cids = {e.concept_id for e in cv.evidences if e.concept_name == c} | ({"dx:MM:COPD"} if c == "COPD_DX" else set())
                            used = any(any(x.lstrip("-") in cids for x in r.premises + r.conditions) and full.established.get(f"{r.module_id}/{r.rule_id}")
                                       for r in kb.rules)
                            stripped = cx.P2.interpret(SimpleNamespace(patient_id=rec0.patient_id, as_of=T,
                                                                       events=tuple(e for e in rec0.events if e.concept not in cids)), [])
                            x = cx.EF.evaluate(kb, s, stripped, "04B-B0")[0]
                            changed = ({m: d.status for m, d in x.decisions.items()}, x.final_actions) != base
                            out["l5"][f"{c}:L5c_used={used}"] += 1
                            out["l5"][f"{c}:L5d_changed" if changed else (f"{c}:L5e_kept" if used else f"{c}:unused_no_change")] += 1
    out["time"] = {k: {"n": len(v), "median_ms": 1000 * statistics.median(v), "p90_ms": 1000 * sorted(v)[int(0.9 * (len(v) - 1))]} for k, v in times.items()}
    return out


def memory(cx, cases):
    out = {}
    kb, s = cx.K["K1"]
    for name in ("B4_B6s", "B5_adopted_inc"):
        tracemalloc.start()
        for case in cases:
            st = cx.IT.TempState()
            for tp, T in cx.ST.timepoints(case):
                _cv, rec0 = build_v3(cx, case, T, "MAP-04A", False)
                rec = cx.P2.interpret(SimpleNamespace(patient_id=rec0.patient_id, as_of=T, events=rec0.events), [])
                if name == "B4_B6s":
                    cx.EF.evaluate(kb, s, rec, "04B-B6s")
                else:
                    cx.I2.evaluate(kb, s, rec, st, ADOPTED["mode"], ("MAP-04A", "H0"), opt=ADOPTED["opt"])
        out[name] = round(tracemalloc.get_traced_memory()[1] / 1024, 1)
        tracemalloc.stop()
    return out


def public_summary(res):
    """공개 가능 요약(합성 dry-run 전용 형식 — 실데이터에서는 판정 라벨만, 작은 셀·차분 역산 점검 후)."""
    return {"compare_labels": sorted({k.split(":")[1] for k in res["compare"]}), "stopped": res["stopped"], "flat_any_difference": any("differ" in k for k in res["flat"]),
            "mode": res.get("mode")}


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", metavar="OUT")
    g.add_argument("--real", metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args(argv)
    if a.real:
        V2.gate_v2(a.real, a.i_have_approval)                       # v2 관문(v1 관문 + 승인 JSON·해시) — 통과 전 데이터 접근 없음
        cx = CtxR2()
        from r1.cohort import load_cohort
        struct, chk, _f, _e = load_cohort(print)
        if not chk["matches_01a_reported_counts"]:
            raise V1.Refused("코호트 불일치 — 중단")
        d = V1.SEALED / a.real
        d.mkdir(parents=True, mode=0o700)
        res = run_cases(cx, struct)
        fd = os.open(d / "sealed_v3.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(V1.jsonable(res), f, ensure_ascii=False, indent=1, default=str)
        return 0
    sys.path.insert(0, str(EXP / "exp_do04b_fix"))
    import _paths  # noqa: F401
    import _common  # noqa: F401  (실데이터 차단 가드)
    cx = CtxR2()
    cases = V1.synthetic_cases(cx)
    res = V1.jsonable(run_cases(cx, cases))
    res["memory_kib"] = memory(cx, cases[:5])
    res["n_cases"], res["mode"], res["adopted"] = len(cases), "DRY_RUN_SYNTHETIC_V3", ADOPTED
    res["public_summary"] = public_summary(res)
    p = Path(a.dry_run)
    p.mkdir(parents=True, exist_ok=False)
    (p / "dry_run_v3.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("compare", "flat", "l5", "reuse", "time", "memory_kib", "public_summary")}, ensure_ascii=False, default=str)[:3500])
    return 0


if __name__ == "__main__":
    sys.exit(main())

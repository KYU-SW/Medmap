"""EXP-DO-04-R1 실행기. 실데이터 구조·공학 비교용(진단 성능 평가 아님).
  --dry-run            01A 합성 사례(03A-R1 dry_run_cases + ICD-9 변형) — 관문 불필요, 실데이터 가드 설치
  --real RUN_ID --i-have-approval  관문: 테스트 프로세스 거부 → 명시 플래그 → RG RUN(manifest review_status=RUN + protocol.lock.json) → 사용자 승인 파일 → FREEZE 일치 → 출력 미존재
import 로는 아무것도 실행하지 않는다. 참조 라벨은 03A-R1 StructCase(FORBIDDEN_KEYS) 가 거부한다.
실데이터 분기는 관문 미충족으로 실행된 적이 없다(미시험 — 첫 실행 전 코호트 대조 필수).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
WT = EXP.parent
RG_DIR = WT / ".research-guardian" / "experiments" / "EXP-DO-04-R1"
APPROVAL = HERE / "governance" / "USER_APPROVAL_EXP-DO-04-R1.json"
SEALED = Path.home() / "medmap_exp_do04_r1_sealed"
FREEZE = EXP / "exp_do04b_fix" / "BASELINE_FROZEN_FIX.json"
MAPS = {"MAP-R1": "M4A-MAP0", "MAP-04": "M4A-MAP1", "MAP-04A": "M4A-MAP2", "MAP-SENS": "RSCH-SENS"}
HYPS = {"H0": False, "H1": True}             # 주 분석 H0(실제 기록만), H1 은 재현·가설 영향 분석용. H2 는 원천 확인 전 NOT_AVAILABLE


class Refused(RuntimeError):
    pass


def freeze_diff(path: Path = FREEZE) -> list:
    if not path.is_file():
        return ["FREEZE 없음"]
    d = json.loads(path.read_text(encoding="utf-8"))["files"]
    return sorted(k for k, v in d.items() if not (EXP / k).is_file() or hashlib.sha256((EXP / k).read_bytes()).hexdigest() != v)


def gate(run_id, flag, rg_dir=RG_DIR, approval=APPROVAL, freeze=FREEZE, outs=None):
    sys.path.insert(0, str(EXP / "exp_do04_patient_kg_reasoning"))
    from governance.realdata_guard import require_realdata_authorization
    require_realdata_authorization(flag, rg_dir / "protocol.lock.json", approval)
    m = rg_dir / "manifest.yaml"
    x = re.search(r"^review_status:\s*(\S+)", m.read_text(encoding="utf-8"), re.M) if m.is_file() else None
    if not x or x.group(1) != "RUN":
        raise Refused(f"RG review_status={x.group(1) if x else 'MISSING'} (RUN 필요)")
    if freeze_diff(freeze):
        raise Refused(f"FREEZE 불일치 {freeze_diff(freeze)[:3]}")
    if not re.fullmatch(r"[A-Za-z0-9_\-]{6,80}", run_id or ""):
        raise Refused("RUN_ID 형식")
    for p in (outs if outs is not None else [SEALED / run_id]):
        if Path(p).exists():
            raise Refused("같은 RUN_ID 출력 존재")


class Ctx:
    """지식·코드 적재(환자 자료 없음)."""

    def __init__(self):
        sys.path.insert(0, str(EXP / "exp_do04b_fix"))
        import _paths  # noqa: F401
        sys.path.insert(0, str(EXP / "exp_do03a_r1"))
        from md04 import _paths as _p4  # noqa: F401
        from md03a.module_loader import default_modules, index_modules
        from ontology.migrate_relations import build_core_store
        from md04.adapter03a import module_from_03a, record_from_kg
        from md04a import icd9_04a, labs as LB, loader as LD
        from md04bfix import compare_fix, engine_fix, kb_fix, labs_v3
        from r1 import copd_mapping, structural
        self.EF, self.KF, self.CF, self.L3, self.ICD, self.CM, self.ST = engine_fix, kb_fix, compare_fix, labs_v3, icd9_04a, copd_mapping, structural
        self.record_from_kg = record_from_kg
        self.store03, _ = build_core_store()
        self.mis = index_modules(self.store03, default_modules())
        base = [module_from_03a(self.store03, mi) for mi in self.mis]
        k1 = LD.k0_k1(list(base))["K1"]
        ex = {"labs_spec": LB.spec()}
        self.K = {"base": self._kb(base, ex), "K1": self._kb(k1, ex)}
        self.single = {m.module_id: self._kb([m], ex) for m in k1}
        ids = {(r.module_id, r.rule_id) for m in base for r in m.rules}
        self.added = sorted((r.module_id, r.rule_id) for m in k1 for r in m.rules if (r.module_id, r.rule_id) not in ids and r.kind != "CONTEXT")
        self.rules = {(r.module_id, r.rule_id): r for m in k1 for r in m.rules}

    def _kb(self, mods, ex):
        s = self.KF.KnowledgeStore(mods, ex)
        return self.KF.build_kb(s), s


def var_table(cx, name):
    """04·04A 매핑을 03A-R1 project_record 에 연결. 실제 관계는 reason 에 보존(공식 EXACT 로 바꾸지 않음). 코드는 점 표기로 정규화해 조회."""
    base = cx.CM.StandardMappingTable()

    class T:
        sha256 = base.sha256

        def lookup(self, system, code, variant=None):
            s, dotted, _nd = cx.ICD._cm().normalize(system, code)
            t, rel, _ = cx.ICD.project(s, dotted, MAPS[name])
            return cx.CM.MappingResult(system, code, "RESEARCHER_DEFINED" if t else "UNVERIFIED", t, (), f"{name}:{rel}")
    return T()


LAB_RESULTS = {"MM:DDIMER_RESULT_POSITIVE", "MM:DDIMER_RESULT_NEGATIVE", "MM:BNP_RESULT_ELEVATED"}


def build_record(cx, case, T, mapname, hyp):
    """STEP 1~5. 반환 (해석 전 기록, 가용성 집계)."""
    from dataclasses import replace
    from md04.patient import Event, PatientRecord
    from ontology.patient_kg import build_patient_kg
    if mapname == "MAP-R1":
        cv = cx.ST.convert_case(case, T, cx.CM.StandardMappingTable(), "LOCAL_TERM_CONFIRMED", with_hypothesis=hyp)
    else:
        cv = cx.ST.convert_case(case, T, var_table(cx, mapname), "COHORT_DEFINITION", with_hypothesis=hyp)
    kg = build_patient_kg(cx.store03, case.case_key, cx.ST.current_encounter(case.case_key), T, cv.legacy, cv.hypotheses, cv.measurements)
    rec = cx.record_from_kg(cx.store03, kg)
    evs, blocked = [], 0
    for e in rec.events:
        if e.concept in LAB_RESULTS and e.status in ("PRESENT", "ABSENT"):
            # 01A 범주는 검사실 flag(정상 범위) — 04B 안전 조건상 임상 배제·상승 기준으로 쓰지 않는다
            e = replace(e, status="UNCERTAIN", provenance=tuple(e.provenance) + (("why", "LAB_FLAG_IS_NOT_CLINICAL_CUTOFF"),))
            blocked += 1
        evs.append(e)
    av = Counter()
    loinc = {"DDIMER": "DDIMER", "BNP": "BNP", "HR": "HR", "RR": "RR", "SPO2": "SPO2", "SBP": "SBP", "TEMP": "TEMP"}
    for r in cv.evidences:
        c = loinc.get(r.concept_name)
        if c is None or r.numeric_value is None:
            continue
        kind = "LAB" if c in ("DDIMER", "BNP") else "VITAL"
        evs.append(Event(f"RAW:{r.evidence_id}", case.case_key, f"RAW:{c}", "PRESENT", kind=kind, observed_at=r.observed_at, available_at=r.available_at,
                         value=r.numeric_value, unit=r.measurement_unit, source_doc=r.source_record_key, provenance=(("lab_concept", c),)))
        av[f"{c}:VALUE"] += 1
        av[f"{c}:UNIT_{'OK' if r.measurement_unit else 'MISSING'}"] += 1
    av["LAB_FLAG_RESULT_BLOCKED"] = blocked
    av["COPD_RECORD_IN"] = len(case.copd_records)
    av["COPD_RECORD_PROJECTED"] = sum(1 for s, _ in cv.copd_projection if s.startswith("PROJECTED"))
    return PatientRecord(case.case_key, T, tuple(evs)), av


def final(r):
    return {m: d.status for m, d in sorted(r.decisions.items())}, dict(r.final_actions)


def run_cases(cx, cases, maps=tuple(MAPS), hyps=tuple(HYPS), inject=None):
    out = {"map": Counter(), "avail": Counter(), "compare": Counter(), "independent_vs_integrated": Counter(), "k0_vs_k1": Counter(),
           "hyp_effect": Counter(), "b0_vs_b1": Counter(), "rule_use": {}, "ops": [], "time": {}, "inc": Counter(), "fail": Counter(), "alerts": Counter(), "safety": Counter()}
    times = {}
    cache = {}
    for mp in maps:
        for h in hyps:
            for case in cases:
                st, prev = cx.EF.IncFixState(), None
                for tp, T in cx.ST.timepoints(case):
                    try:
                        t0 = time.perf_counter()
                        raw, av = build_record(cx, case, T, mp, HYPS[h])
                        t1 = time.perf_counter()
                        rec, _, reg, _, _ = cx.L3.interpret(raw)
                        t2 = time.perf_counter()
                    except Exception as e:  # noqa: BLE001
                        if type(e).__name__ in ("PatientMixError", "ReferenceLeak"):
                            raise                                  # 환자 혼입·참조 누수 = 전체 중단
                        out["fail"][f"INPUT:{type(e).__name__}"] += 1
                        continue
                    times.setdefault("graph_build", []).append(t1 - t0)
                    times.setdefault("lab_interpret", []).append(t2 - t1)
                    out["avail"].update(av)
                    res = {}
                    for name, key, m in (("B1", "base", "04B-B0"), ("B3", "K1", "04B-B0"), ("B4", "K1", "04B-B6s")):
                        t = time.perf_counter()
                        kb, s = cx.K[key]
                        res[name] = cx.EF.evaluate(kb, s, rec, m)[0]
                        times.setdefault(name, []).append(time.perf_counter() - t)
                    kb, s = cx.K["K1"]
                    for label, c in (("B4_shared_cache", cache), ):
                        x = cx.EF.evaluate(kb, s, rec, "04B-B6s", cache=c)[0]
                        out["compare"][f"{label}:{cx.CF.classify(cx.CF.compare(res['B3'], x))}"] += 1
                    t = time.perf_counter()
                    inc = cx.EF.evaluate_inc(kb, s, rec, st, reg)[0]
                    times.setdefault("B5", []).append(time.perf_counter() - t)
                    out["inc"][f"{tp}:{'EQUAL' if not cx.CF.compare(res['B3'], inc) else 'DIFF'}"] += 1
                    ind = {mid: cx.EF.evaluate(k, sx, rec, "04B-B0")[0] for mid, (k, sx) in cx.single.items()}
                    if any(getattr(r, "computation_failed", False) for r in [*res.values(), inc, *ind.values()]):
                        out["fail"]["ENGINE"] += 1
                        continue
                    out["compare"][f"B4:{cx.CF.classify(cx.CF.compare(res['B3'], res['B4']))}"] += 1
                    d_ind = {m: x.decisions[m].status for m, x in ind.items()}
                    d_int, a_int = final(res["B3"])
                    a_ind = {}
                    for x in ind.values():
                        a_ind.update(x.final_actions)
                    out["independent_vs_integrated"]["STATUS_CHANGED" if d_ind != d_int else "ACTION_CHANGED" if a_ind != a_int else "TYPE7_NO_CHANGE"] += 1
                    if h == "H1" and mp == "MAP-R1":                # R1-B0(03A-R1 원 방식, 악화 가설 부여가 고정) 대 R1-B1
                        b0 = cx.ST.run_case(cx.store03, cx.mis, case, tp, T, cx.CM.StandardMappingTable())
                        b1x = {m: d.status for m, d in res["B1"].decisions.items()}
                        for m, v in b0["C"].items():
                            out["b0_vs_b1"][f"{m}:{v['status']}->{b1x.get(m)}"] += 1
                    b1 = {m: d.status for m, d in res["B1"].decisions.items()}
                    out["k0_vs_k1"]["CHANGED" if any(d_int.get(m) != v for m, v in b1.items()) else "SAME"] += 1
                    copd = d_int.get("copd")
                    reached = any(e.concept == "dx:MM:COPD" for e in rec.usable())
                    out["map"][f"{mp}|reached={reached}"] += 1
                    out["hyp_effect"][f"{h}|copd={copd}|pe={d_int.get('pe')}"] += 1
                    out["ops"].append([res["B3"].total, res["B4"].selected, res["B3"].fact_calls, res["B4"].fact_calls, res["B4"].fired,
                                       res["B4"].arg_rules, res["B3"].arg_rules, st.log.get("recomputed_rules"), st.log.get("reused_rules"), tp, bool(res["B4"].fallback)])
                    out["alerts"].update(a[3] for a in res["B4"].alerts)
                    out["safety"].update(s_ for s_, _ in res["B4"].action_safety.values())
                    for k in cx.added:
                        u = out["rule_use"].setdefault("/".join(k), Counter({"status": 0}))
                        e = res["B3"].rule_evals.get(k)
                        u["L5a_active_rule"] = int(cx.rules[k].status == "ACTIVE")
                        u["input_any"] += int(any(rec.fact(x.lstrip("-")).reason != "NOT_IN_RECORD" for x in cx.rules[k].premises))
                        u["L5b"] += int(e is not None and e.activation == "ACTIVE")
                        u["L5c"] += int(bool(res["B3"].established.get("/".join(k))))
    out["time"] = {k: {"n": len(v), "median_s": statistics.median(v)} for k, v in times.items()}
    return out


def synthetic_cases(cx):
    """03A-R1 합성 구조 사례 + ICD-9 코드 변형(원 사례의 진단 기록 코드만 교체)."""
    from dataclasses import replace
    import run_r1
    cases = run_r1.dry_run_cases()
    codes = [("ICD9CM", c) for c in ("496", "49121", "49120", "49122", "4920")] + [("ICD10CM", "J449")]
    out = list(cases)
    for i, (s, c) in enumerate(codes):
        b = cases[i % len(cases)]
        out.append(replace(b, copd_records=tuple(replace(d, code_system=s, original_code=c) for d in b.copd_records)))
    return out


def jsonable(o):
    return {k: (dict(v) if isinstance(v, Counter) else {a: dict(b) if isinstance(b, Counter) else b for a, b in v.items()} if isinstance(v, dict) else v)
            for k, v in o.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", metavar="OUT")
    g.add_argument("--real", metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args(argv)
    if a.real:
        gate(a.real, a.i_have_approval)
        cx = Ctx()
        from r1.cohort import load_cohort
        struct, chk, _flow, _ext = load_cohort(print)
        if not chk["matches_01a_reported_counts"]:
            raise Refused("코호트 불일치 — 중단")
        d = SEALED / a.real
        d.mkdir(parents=True, mode=0o700)
        fd = os.open(d / "sealed.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(jsonable(run_cases(cx, struct)), f, ensure_ascii=False, indent=1, default=str)
        return 0
    sys.path.insert(0, str(EXP / "exp_do04b_fix"))
    import _paths  # noqa: F401
    import _common  # noqa: F401  (실데이터 차단 가드)
    cx = Ctx()
    cases = synthetic_cases(cx)
    res = jsonable(run_cases(cx, cases))
    res["n_cases"], res["mode"] = len(cases), "DRY_RUN_SYNTHETIC"
    p = Path(a.dry_run)
    p.mkdir(parents=True, exist_ok=False)
    (p / "dry_run.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print({k: res[k] for k in ("n_cases", "map", "compare", "independent_vs_integrated", "k0_vs_k1", "hyp_effect", "b0_vs_b1", "inc", "fail", "avail", "alerts", "safety", "time")})
    return 0


if __name__ == "__main__":
    sys.exit(main())

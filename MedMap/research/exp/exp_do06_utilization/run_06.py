"""EXP-DO-06 단계 2 재분석 실행기(봉인 실행 전용). v5 실행기·추출기 v3·병합·엔진은 import 만(무수정).

조건(PREREG_06.md §2 에 실행 전 고정):
  R1 평가 오류만 수정: (a) 가용성 — '판단 시점 이전 원천 행이 전부 현재 방문 전'이고 그 항목이 이전 방문 값을 쓰지 않도록 설계된 경우를
        EXTRACTION_MISSING 이 아니라 EXCLUDED_BY_DESIGN(PRIOR_VISIT_ONLY)로 (b) 지식 비교 분해 — 공통 모듈 비교(F3a), 신규 모듈의 공통 모듈 영향(F3b),
        신규 모듈 자체 출력(F3c) (c) 근거 제거 시험 — 제거 대상 원본 사건 + 그 하위 파생 사건 전체를 해석 전 기록에서 지우고 다시 해석·추론
  R3 R1 + 검사 단위 대응표(UNIT_ALIAS: 감사에서 확인한 원 단위 문자열 → 같은 의미의 사양 UCUM, 원 단위 보존)
  R2·R4: 감사 결과 근거가 확인된 변경 없음 → 실행하지 않음(PREREG §2 에 사유)
  R5 = 확인된 개선 전부 = R3
비교는 같은 입력·시점·권한에서 요인 하나씩. 참조 라벨·성능 평가 없음.
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")
import json  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from collections import Counter  # noqa: E402
from dataclasses import replace  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

HERE = Path(__file__).resolve().parent
S3 = HERE.parent / "exp_do04_r1_step3"
sys.path.insert(0, str(S3))
sys.path.insert(0, str(HERE))
import run_04r1_v5 as V5  # noqa: E402

SEALED = Path.home() / "medmap_exp_do06_sealed"
UNIT_ALIAS: dict = {("HR", "bpm"): "/min", ("RR", "insp/min"): "/min"}   # PREREG_06 §2 R3(감사 1차 UNIT_MISMATCH 근거, 의미 동일 단위만)
HISTORY_ITEMS = ("EGFR", "COPD_DX", "HX_VTE", "HX_MALIGNANCY")      # 이전 방문 값을 설계상 쓰는 항목


class CtxV6(V5.V4.CtxV4):
    def __init__(self):
        super().__init__()
        from md04.adapter03a import module_from_03a
        from md04a import labs as LB, loader as LD
        base = [module_from_03a(self.store03, mi) for mi in self.mis]
        k1 = LD.k0_k1(list(base))["K1"]
        self.base_ids = {m.module_id for m in base}
        self.new_ids = {m.module_id for m in k1} - self.base_ids
        self.K["K1_SHARED"] = self._kb([m for m in k1 if m.module_id in self.base_ids], {"labs_spec": LB.spec()})
        bk, _ = self.K["base"]
        self.shared_actions = {r.conclusion for r in bk.rules if r.conclusion.startswith("do:")} | \
            {r.conclusion for r in self.K["K1_SHARED"][0].rules if r.conclusion.startswith("do:")}


def shared_types(a, b, ids, acts):
    t = []
    if {m: d.status for m, d in a.decisions.items() if m in ids} != {m: d.status for m, d in b.decisions.items() if m in ids}:
        t.append("TYPE1")
    if {m: v for m, v in a.dispositions.items() if m in ids} != {m: v for m, v in b.dispositions.items() if m in ids}:
        t.append("TYPE2")
    if {k: v for k, v in (a.final_actions or {}).items() if k in acts} != {k: v for k, v in (b.final_actions or {}).items() if k in acts}:
        t.append("TYPE3")
    fa = {k for k, e in (a.rule_evals or {}).items() if e.firing.startswith("FIRED") and k[0] in ids}
    fb = {k for k, e in (b.rule_evals or {}).items() if e.firing.startswith("FIRED") and k[0] in ids}
    if fa != fb:
        t.append("TYPE4")
    return t or ["TYPE7"]


def pre_record(cx, case, extra, T, mp, hyp, unit_alias):
    """build.record 와 같은 경로의 '해석 전' 사건 목록(+ 단위 대응)."""
    import run_04r1 as V1
    rec0, _ = V1.build_record(cx, case, T, mp, hyp)
    evs = [e for e in rec0.events if e.concept not in {"RAW:DDIMER", "RAW:BNP"}] + list(extra)
    out = []
    for e in evs:
        key = (e.concept.removeprefix("RAW:"), e.unit)
        if e.concept.startswith("RAW:") and key in unit_alias:
            e = replace(e, unit=unit_alias[key], provenance=tuple(e.provenance or ()) + (("unit_original", e.unit), ("unit_alias", "EXP-DO-06 PREREG §2")))
        out.append(e)
    return SimpleNamespace(patient_id=rec0.patient_id, as_of=T, events=tuple(out))


def interp(cx, pre):
    return cx.P2.interpret(pre, [])


def remove_with_descendants(events, seed_ids):
    """seed 사건과, provenance(parents·interpretation_of·source_event)로 그것에 기대는 사건을 재귀적으로 제거."""
    gone = set(seed_ids)
    changed = True
    while changed:
        changed = False
        for e in events:
            if e.event_id in gone:
                continue
            p = dict(e.provenance or ())
            refs = set(filter(None, (p.get("parents") or "").split(","))) | {p.get("interpretation_of")} | {getattr(e, "source_event_key", None)}
            if refs & gone:
                gone.add(e.event_id)
                changed = True
    return tuple(e for e in events if e.event_id not in gone), len(gone)


def classify6(AV, item, audit, scope, rec, T, kb, b, intime):
    r = AV.classify(item, audit, scope, rec, T, kb, b)
    if r["status"] == "EXTRACTION_MISSING" and item not in HISTORY_ITEMS:
        src = [t for _s, t in audit[item]["source_rows"] if t is not None and t <= T]
        if src and all(t < intime for t in src):
            r = dict(r, status="EXCLUDED_BY_DESIGN", why="PRIOR_VISIT_ONLY(현재 방문 창만 추출)")
    return r


def run(cases, cx, conditions):
    from src import availability_v3 as AV
    kb, s = cx.K["K1"]
    bk, bs = cx.K["base"]
    sk, ss = cx.K["K1_SHARED"]
    fk, fs = cx.K["FLAT"]
    out = {}
    for cname, alias in conditions.items():
        o = {k: Counter() for k in ("avail", "levels", "F3a_base_vs_K1shared", "F3b_K1shared_vs_K1", "F3c_new_module_status", "F0_shared",
                                    "F5_B3_FLAT", "F6", "F7", "fallback", "l5_removal", "pe_copd_status", "review_actions")}
        for C in cases:
            case01, case3, extra, audit, scope = C["case01"], C["case3"], C["extra"], C["audit"], C["scope"]
            st_inc = {}
            for tp, T in cx.ST.timepoints(case01):
                pre = pre_record(cx, case3, extra, T, "MAP-04A", False, alias)
                rv = interp(cx, pre)
                b = cx.EF.evaluate(kb, s, rv, "04B-B0")[0]
                b1 = cx.EF.evaluate(bk, bs, rv, "04B-B0")[0]
                bsh = cx.EF.evaluate(sk, ss, rv, "04B-B0")[0]
                o["F3a_base_vs_K1shared"].update(shared_types(b1, bsh, cx.base_ids, cx.shared_actions))
                o["F3b_K1shared_vs_K1"].update(shared_types(bsh, b, cx.base_ids, cx.shared_actions))
                for m in sorted(cx.new_ids):
                    if m in b.decisions:
                        o["F3c_new_module_status"][f"{tp}:{m}:{b.decisions[m].status}"] += 1
                for m in ("copd", "pe"):
                    if m in b.decisions:
                        o["pe_copd_status"][f"{tp}:{m}:{b.decisions[m].status}"] += 1
                o["review_actions"].update(f"{tp}:{k}:{v}" for k, v in (b.final_actions or {}).items() if v == "REVIEW")
                p01 = pre_record(cx, case01, (), T, "MAP-04A", False, {})
                b01 = cx.EF.evaluate(kb, s, interp(cx, p01), "04B-B0")[0]
                o["F0_shared"].update(shared_types(b01, b, cx.base_ids | cx.new_ids, set((b.final_actions or {})) | set((b01.final_actions or {}))))
                fl = cx.EF.evaluate(fk, fs, rv, "04B-B0")[0]
                o["F5_B3_FLAT"].update(V5.V4.types_of(b, fl, flat=True))
                b4 = cx.E3.evaluate(kb, s, rv)[0]
                stt = st_inc.setdefault("k", cx.IT.TempState())
                b5 = cx.I3.evaluate(kb, s, rv, stt, "TEMP-B3", ("MAP-04A", "H0"), opt=True)[0]
                for name, x, grp in (("B4", b4, "F6"), ("B5", b5, "F7")):
                    o["fallback"][f"{name}:{'FALLBACK_B0' if 'FALLBACK_B0' in (getattr(x, 'fallback', '') or '') else 'NONE'}"] += 1
                    c = cx.CF.classify(cx.CT.compare(b, x))
                    o[grp][f"{name}:{c}"] += 1
                    if c in V5.SEVERE:
                        raise V5.V2.SevereMismatch(f"{cname}:{grp}:{c}")
                for it in AV.ITEMS:
                    r = classify6(AV, it, audit, scope, rv, T, kb, b, case01.intime)
                    o["avail"][f"{tp}:{it}:{r['status']}"] += 1
                    for k2, v in r["levels"].items():
                        o["levels"][f"{tp}:{it}:{k2}"] += int(v)
                    if tp == "T1" and it in V5.L5_ITEMS and r["levels"]["L5c"]:
                        lits = set(AV.ENGINE[it])
                        seed = {e.event_id for e in pre.events if e.concept in lits or e.concept == f"RAW:{it}" or e.concept.startswith(f"RAW:{it}_")}
                        keep, n_gone = remove_with_descendants(pre.events, seed)
                        x = cx.EF.evaluate(kb, s, interp(cx, SimpleNamespace(patient_id=pre.patient_id, as_of=T, events=keep)), "04B-B0")[0]
                        same = ({m: d.status for m, d in x.decisions.items()}, x.final_actions) == ({m: d.status for m, d in b.decisions.items()}, b.final_actions)
                        o["l5_removal"][f"{it}:{'KEPT_AFTER_REMOVAL' if same else 'CHANGED_AFTER_REMOVAL'}"] += 1
                        o["l5_removal"][f"{it}:removed_events_ge2" if n_gone >= 2 else f"{it}:removed_events_1"] += 1
        out[cname] = {k: dict(v) for k, v in o.items()}
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True, metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args()
    if _GUARD_AT_START is None:
        os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    import governance_06 as G6
    try:
        G6.G.gate_v5(a.real, a.i_have_approval, SEALED, approval=G6.G.APPROVAL, isolated_output=G6.G.isolated_output_ok(SEALED))
        cx = CtxV6()
        import run_dev_pilot as P01
        from src import loader_real as LR, loader_real_v3 as LR3
        struct, chk, ids = LR.load_cohort_with_ids(lambda _m: None)
        if not chk["matches_01a_reported_counts"]:
            raise V5.V1.Refused("COHORT_MISMATCH")
        tabs = LR3.load_tables({v[0] for v in ids.values()}, {v[1] for v in ids.values()}, P01.H, P01.ED)
        cases = [V5.assemble(c, LR.per_patient(tabs, ids[c.case_key][0]), ids[c.case_key][0], ids[c.case_key][1]) for c in struct]
        del tabs, ids
        res = run(cases, cx, {"R1": {}, "R3": dict(UNIT_ALIAS)} if UNIT_ALIAS else {"R1": {}})
        res["unit_alias"] = {f"{k[0]}|{k[1]}": v for k, v in UNIT_ALIAS.items()}
        res["n_cases"] = len(cases)
        d = SEALED / a.real
        d.mkdir(mode=0o700)
        fd = os.open(d / "run06_sealed.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    except G6.G.Refused as e:
        print(f"REFUSED:{str(e)[:300]}")
        return 2
    except Exception as e:  # noqa: BLE001
        fd = os.open(SEALED / f"_errors_{a.real}.txt", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())

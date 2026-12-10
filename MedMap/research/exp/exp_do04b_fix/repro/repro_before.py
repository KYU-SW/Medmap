"""수정 전(04B 원본 코드) 반례 재현. 04B 코드는 import 만(수정 없음). 합성 전용.
사용: ~/ai_env/bin/python -I repro/repro_before.py --out outputs/repro_before_<ts>
출력: repro_before.json (항목별 실제 결과), REPRO_BEFORE.md (요약)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _paths  # noqa: E402,F401
import cases_04a as CA  # noqa: E402
from md04.patient import PatientRecord  # noqa: E402
from md04b import engine as EN, incremental as INC, compare as CP  # noqa: E402
from phase_a import labs_v2 as L2, fix_eval as FX  # noqa: E402
from phase_a.run_phase_a import DD  # noqa: E402
from md04.model import module_from_dict  # noqa: E402
from md04bfix import scenarios as SC  # noqa: E402


def summ(r):
    return {"claims": dict(sorted(r.claims.items())), "status": {m: d.status for m, d in sorted(r.decisions.items())},
            "actions": FX.fixed_action_categories(r), "alerts": sorted(map(list, r.alerts))}


def pipe(evs, pid="P1", as_of=SC.T0):
    return L2.interpret(PatientRecord(pid, as_of, tuple(evs)))[0]


def cache_repro():
    mods = SC.kb_modules()
    kb = EN.build_kb(mods)
    rows = []
    for cid, desc, base, chg, (pid, as_of), exp in SC.cache_cases():
        shared = {}
        rb = pipe(base)
        EN.evaluate(kb, rb, "04B-B6s", cache=shared)                     # 캐시 예열(기본 기록)
        rc = pipe(chg, pid, as_of)
        cached_r = EN.evaluate(kb, rc, "04B-B6s", cache=shared)
        nocache_r = EN.evaluate(kb, rc, "04B-B6s", cache={})
        full_r = EN.evaluate(kb, rc, "04B-B0")
        cached, nocache, full = summ(cached_r), summ(nocache_r), summ(full_r)
        base_s = summ(EN.evaluate(kb, rb, "04B-B0"))
        st = INC.IncState()
        INC.evaluate_inc_safe(kb, rb, st)
        inc_r = INC.evaluate_inc_safe(kb, rc, st)
        rows.append({"id": cid, "desc": desc, "expect": exp, "decision_changes_vs_base": full != base_s,
                     "cached_eq_nocache": cached == nocache, "cached_vs_full_compare": sorted(CP.compare(full_r, cached_r)),
                     "nocache_vs_full_compare": sorted(CP.compare(full_r, nocache_r)), "inc_vs_full_compare": sorted(CP.compare(full_r, inc_r)),
                     "leak": cached != nocache or bool(CP.compare(full_r, cached_r)), "inc_leak": bool(CP.compare(full_r, inc_r)),
                     "cached_diff": {k: [cached[k], full[k]] for k in full if cached[k] != full[k]}})
    return rows


def action_repro():
    rows = []
    # A1: 행동 15개(상한 14 초과) + FORBIDDEN_IF(do:a0, c) — c 결과 대기
    mods = SC.action_modules(15, [{"id": "F1", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}])
    rec = SC.action_record(15, [CA.E("ec", "c", "PENDING")])
    r = EN.evaluate(EN.build_kb(mods), rec, "04B-B6s")
    rows.append({"id": "A_LIMIT_FORBIDDEN_IF", "desc": "행동 15개(상한 초과) + 미확인 조건 금지 제약", "too_large": r.csp.too_large,
                 "combination_status": FX.combination_status(r.csp), "do:a0_category": FX.fixed_action_categories(r).get("do:a0"),
                 "defect": FX.fixed_action_categories(r).get("do:a0") == "REC"})
    # A2: 같은 제약, 행동 3개(상한 이내) — 대조
    mods = SC.action_modules(3, [{"id": "F1", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}])
    r = EN.evaluate(EN.build_kb(mods), SC.action_record(3, [CA.E("ec", "c", "PENDING")]), "04B-B6s")
    rows.append({"id": "A_SMALL_FORBIDDEN_IF", "desc": "대조: 행동 3개", "too_large": r.csp.too_large,
                 "do:a0_category": FX.fixed_action_categories(r).get("do:a0"), "defect": FX.fixed_action_categories(r).get("do:a0") == "REC"})
    # A3: 3행동 MUTEX(논증 변환은 2행동만 지원) + 상한 초과
    mods = SC.action_modules(15, [{"id": "MX3", "type": "MUTEX", "actions": ["do:a0", "do:a1", "do:a2"]}])
    r = EN.evaluate(EN.build_kb(mods), SC.action_record(15), "04B-B6s")
    cat = FX.fixed_action_categories(r)
    rows.append({"id": "A_LIMIT_MUTEX3", "desc": "3행동 MUTEX + 상한 초과", "too_large": r.csp.too_large,
                 "cats": {a: cat.get(a) for a in ("do:a0", "do:a1", "do:a2")}, "defect": all(cat.get(a) == "REC" for a in ("do:a0", "do:a1", "do:a2"))})
    # A4: 엔진 최종 출력(res.actions)에는 조합 보정이 없음 — 보정은 평가용 fixed_action_categories 에서만
    mods = SC.action_modules(3, [{"id": "F1", "type": "FORBIDDEN_IF", "actions": ["do:a0"], "condition": ["c"]}])
    r = EN.evaluate(EN.build_kb(mods), SC.action_record(3, [CA.E("ec", "c", "PENDING")]), "04B-B6s")
    rows.append({"id": "A_ENGINE_OUTPUT", "desc": "엔진 res.actions(최종 출력)에 조합 보정 적용 여부", "engine_actions": r.actions,
                 "eval_categories": FX.fixed_action_categories(r), "defect": r.actions.get("do:a0") == "RECOMMENDED"})
    return rows


def kb_repro():
    rows = []
    rec = L2.interpret(SC.kb_record())[0]
    base = SC.kb_modules()
    kb_old = EN.build_kb(base)
    for kid, desc, var in SC.KB_CASES:
        new = SC.kb_modules(var)
        same_token = EN.KB.token(new) == kb_old.version_token
        stale, _ = EN.evaluate_safe(kb_old, rec, "04B-B6s", modules=new)
        fresh = EN.evaluate(EN.build_kb(new), rec, "04B-B0")
        st = INC.IncState()
        INC.evaluate_inc_safe(kb_old, rec, st)
        kb_new_built = EN.build_kb(new)
        inc_new = INC.evaluate_inc_safe(kb_new_built, rec, st)          # 새 인덱스지만 같은 토큰 → 성분 캐시 재사용 가능성
        rows.append({"id": kid, "desc": desc, "token_equal": same_token, "khash_equal": base[0].khash() == new[0].khash(),
                     "stale_index_used": stale.fallback == "" and same_token, "stale_eq_fresh": not CP.compare(fresh, stale),
                     "inc_reused_rules": st.last_log.get("reused_rules"), "inc_eq_fresh": not CP.compare(fresh, inc_new),
                     "defect": same_token and (bool(CP.compare(fresh, stale)) or bool(CP.compare(fresh, inc_new)))})
    # K05 검사 해석 사양 변경: KB 토큰·khash 는 검사 사양을 보지 않음
    rows.append({"id": "K05", "desc": "검사 해석 사양 변경", "token_covers_lab_spec": False, "khash_covers_lab_spec": False,
                 "defect": True, "note": "KB.token=(id,version,규칙 수,제약 수), Module.khash 는 규칙·제약·개념 매핑만 — 검사 사양·행동 온톨로지·설정 미포함(코드 확인)"})
    # K10 입력 순서
    import random
    m = base[0]
    sh = module_from_dict({"module_id": m.module_id, "version": m.version, "disease_concept": m.disease_concept, "synthetic": True,
                           "rules": [], "constraints": []})
    sh.rules = random.Random(0).sample(list(m.rules), len(m.rules))
    rows.append({"id": "K10", "desc": "규칙 순서만 변경", "khash_equal": sh.khash() == m.khash(), "defect": sh.khash() != m.khash()})
    # 가변 모듈 제자리 수정: 같은 객체의 규칙 목록을 바꿔도 토큰은 그대로
    mm = SC.kb_modules()
    kb1 = EN.build_kb(mm)
    mm[0].rules[4] = SC.kb_modules("cond_changed")[0].rules[4]
    rows.append({"id": "K11b", "desc": "같은 모듈 객체 제자리 수정 후 기존 인덱스", "token_equal": EN.KB.token(mm) == kb1.version_token,
                 "defect": EN.KB.token(mm) == kb1.version_token})
    return rows


def ref_repro():
    N, P = "MM:DDIMER_RESULT_NEGATIVE", "MM:DDIMER_RESULT_POSITIVE"
    cases = [("R01", "기준값 NaN", dict(ref=float("nan"))), ("R02", "기준값 +inf", dict(ref=float("inf"))), ("R03", "기준값 -inf", dict(ref=float("-inf"))),
             ("R04", "기준값 bool", dict(ref=True)), ("R05", "기준값 음수", dict(ref=-5.0)), ("R06", "기준값 문자열", dict(ref="500")),
             ("R07", "기준값 누락", dict(ref=None)), ("R08", "기준 단위 잘못(미정의)", dict(ru="bogus")),
             ("R09", "비호환 검사 방법", dict(method="assayA", ref_method="assayB")), ("R10", "비호환 기준 체계(DDU 기준)", dict(rb="DDU")),
             ("R11", "잘못된 비교 연산자('>')", dict(neg=">")), ("R12", "모순 기준 범위(low>high)", dict(ref_low=900.0)),
             ("R13", "검사 시점에 적용되지 않는 기준", dict(ref_valid_to=(SC.T0.replace(year=2099)).isoformat())),
             ("R14", "알 수 없는 기준 종류", dict(kind="WHATEVER")), ("R15", "측정 체계 미상(basis 없음)", dict(basis=None, rb=None)),
             ("R16", "기준 체계 미정의 문자열(XYZ)", dict(basis="XYZ", rb="XYZ"))]
    rows = []
    for rid, desc, kw in cases:
        extra = {k: kw.pop(k) for k in ("ref_low", "ref_valid_to") if k in kw}
        e = DD(rid.lower(), 300, "ng/mL", **kw)
        if "ref_low" in extra:
            from dataclasses import replace
            e = replace(e, ref_low=extra["ref_low"])
        if "ref_valid_to" in extra:
            from dataclasses import replace
            p = dict(e.provenance)
            p["ref_valid_to"] = extra["ref_valid_to"]
            e = replace(e, provenance=tuple(sorted(p.items())))
        try:
            r = L2.interpret(CA.R([CA.COPD(), e]))[0]
            out = {"neg": r.fact(N).value, "pos": r.fact(P).value, "below_cutoff": r.fact("LAB:DDIMER_BELOW_EXCLUSION_CUTOFF").value, "error": ""}
        except Exception as ex:  # noqa: BLE001
            out = {"neg": None, "pos": None, "below_cutoff": None, "error": f"{type(ex).__name__}: {ex}"}
        defect = bool(out["error"]) or out["neg"] in ("TRUE", "FALSE") or out["pos"] in ("TRUE", "FALSE") or out["below_cutoff"] in ("TRUE", "FALSE")
        rows.append({"id": rid, "desc": desc, **out, "defect": defect})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    res = {}
    for name, fn in (("cache", cache_repro), ("action", action_repro), ("kb", kb_repro), ("ref", ref_repro)):
        try:
            res[name] = fn()
        except Exception:  # noqa: BLE001
            res[name] = {"error": traceback.format_exc()}
    (out / "repro_before.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    lines = ["# 수정 전 반례 재현(04B 원본 코드)", ""]
    for name, rows in res.items():
        if isinstance(rows, dict):
            lines += [f"## {name}: 실행 오류", "```", rows["error"], "```"]
            continue
        n = sum(1 for r in rows if r.get("defect", r.get("leak")))
        lines += [f"## {name}: 결함 재현 {n}/{len(rows)}", ""]
        for r in rows:
            flag = r.get("defect", r.get("leak"))
            lines.append(f"- {r['id']} {r['desc']}: {'재현' if flag else '재현 안 됨'} — " +
                         json.dumps({k: v for k, v in r.items() if k not in ('id', 'desc', 'cached_diff')}, ensure_ascii=False, default=str)[:300])
    (out / "REPRO_BEFORE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "DONE").write_text("ok\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

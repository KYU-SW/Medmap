"""기존 질병 모듈 회귀(COPD·PE·T2D·CKD 원 규칙): 04A 합성 사례 기록(cases_04a.cases) + BASE-02 연결 사례를 K1(기존) 과 K_B03(이번) 으로 각각 실행해
기존 모듈의 판단 상태·발화 규칙·행동 결과가 같은지 비교. K_B03 은 (a) 해석 확장 없이, (b) 해석 확장 포함 두 조건. 출력: outputs/regression_results.json."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b03paths  # noqa: E402,F401
import engine_b03 as E  # noqa: E402
import renal_interp as RI  # noqa: E402

OLD = ("copd", "pe", "t2d04a", "ckd04a")


def view(b, rules_old):
    return {"decisions": {m: d.status for m, d in b.decisions.items() if m in OLD},
            "fired": sorted(f"{k[0]}:{k[1]}" for k, e in (b.rule_evals or {}).items() if e.firing.startswith("FIRED") and k in rules_old),
            "actions": {a: v for a, v in (b.final_actions or {}).items() if a in OLD_ACTS}}


def main():
    global OLD_ACTS
    cx = E.context()
    kb1, s1 = cx.K["K1"]
    kb3, s3 = cx.K["K_B03"]
    rules_old = {(r.module_id, r.rule_id) for m in cx.k1_modules for r in m.rules}
    OLD_ACTS = {r.conclusion for m in cx.k1_modules for r in m.rules if r.conclusion.lstrip("-").startswith("do:")}
    sys.path.insert(0, str(b03paths.EXP / "exp_do04a_knowledge_extension"))
    import cases_04a
    out = {"n_cases": 0, "same_without_interp": 0, "same_with_interp": 0, "diffs_without_interp": [], "diffs_with_interp": []}
    for cid, cat, rec, _checks in cases_04a.cases():
        raw = SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events))
        rv = cx.P2.interpret(raw, [])
        a = view(cx.EF.evaluate(kb1, s1, rv, "04B-B0")[0], rules_old)
        b = view(cx.EF.evaluate(kb3, s3, rv, "04B-B0")[0], rules_old)
        add, _au = RI.interpret(rv, rec.as_of)
        rv2 = cx.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events) + tuple(add)), [])
        c = view(cx.EF.evaluate(kb3, s3, rv2, "04B-B0")[0], rules_old)
        out["n_cases"] += 1
        if a == b:
            out["same_without_interp"] += 1
        else:
            out["diffs_without_interp"].append({"case": cid, "K1": a, "K_B03": b})
        if a == c:
            out["same_with_interp"] += 1
        else:
            out["diffs_with_interp"].append({"case": cid, "K1": a, "K_B03_interp": c})
    # 대조군(비교가 차이를 잡는지): 03A 기본 지식(base) 대 K1 — 차이가 있어야 정상
    kb0, s0 = cx.K["base"]
    ctrl = 0
    for cid, cat, rec, _checks in cases_04a.cases():
        rv = cx.P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=tuple(rec.events)), [])
        ctrl += view(cx.EF.evaluate(kb0, s0, rv, "04B-B0")[0], rules_old) != view(cx.EF.evaluate(kb1, s1, rv, "04B-B0")[0], rules_old)
    out["control_base_vs_K1_cases_differing"] = ctrl
    (HERE / "outputs" / "regression_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print({k: v for k, v in out.items() if not k.startswith("diffs")}, "diffs:", len(out["diffs_without_interp"]), len(out["diffs_with_interp"]))


if __name__ == "__main__":
    main()

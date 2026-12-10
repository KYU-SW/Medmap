"""BASE-05 잔여 결함 재현(합성): 같은 입력을 수정 전(K_B05·BASE-05 검토) / 수정 후(K_B06·BASE-06 검토)에 넣어 결과를 나란히 기록 → outputs/repro_b06.json.
R1 직접 자기 지지 · R2 근거·가설 혼합 상태 · R3 검토 권고 경유 · R4 미설명 소견 → 감별 미연결 · R5 복용 기록 없이 메트포르민 권고 · R6 기존 기록 때문에 반복 검사 누락
D9(이번 발견) 행동 온톨로지 제약 규칙 발화 시 BASE-04·05 출력 함수 KeyError."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import cases_b05 as C5  # noqa: E402
import cases_b06 as C6  # noqa: E402
import info_select_b06 as IS  # noqa: E402
import runner_b05 as R5  # noqa: E402
import runner_b06 as R6  # noqa: E402


def fired(r, mod):
    return sorted(k[1] for k, e in r["_result"].rule_evals.items() if e.firing == "FIRED" and k[0] == mod)


def main():
    out = {}
    for label, items in (("크레아티닌 없음", []), ("크레아티닌 있음", [C5.scr("c1", 1.0, h=3)])):
        c = dict(C6.CASES["S15"], items=items)
        v5, r5 = R6.run_case(c, C6.T0, kb_key="K_B05")
        v6, r6 = R6.run_case(c, C6.T0, kb_key="K_B06")
        out[f"R1_R3_{label}"] = {"before_K_B05_fired": fired(r5, "test_paths"), "before_leaks": [x["rule"] for x in v5["hypothesis_leaks"]],
                                 "before_b05_checker_violations": [x["rule"] for x in v5["self_support_violations"]],
                                 "after_K_B06_fired": fired(r6, "test_paths"), "after_leaks": [x["rule"] for x in v6["hypothesis_leaks"]],
                                 "after_hypothesis_selected_reviews": v6["hypothesis_selected_reviews"],
                                 "note": "P1 직접(hyp→sup) · P2H/P2S 혼합 상태 · P3D/P3S 검토 권고 경유. after 에서 P2S 는 크레아티닌이 있을 때만(근거 경로)"}
    v5, _ = R5.run_case(C5.CASES["C17"], C5.T0)
    v6, _ = R6.run_case(C5.CASES["C17"], C5.T0)
    out["R4_unexplained_to_differential"] = {"before": v5["reviews"][0]["differential"]["candidates"], "after": [d["candidate"] for d in v6["reviews"][0]["differential"]["candidates"]]}
    v5, _ = R5.run_case(C5.CASES["C06"], C5.T0)
    v6, _ = R6.run_case(C5.CASES["C06"], C5.T0)
    out["R5_metformin_without_record"] = {"before_shown": [x["action"] for x in v5["safety"]["items"]], "after_shown": [x["action"] for x in v6["safety"]["items"]],
                                          "after_held": [(h["rule"], h["why"]) for h in v6["safety"]["held_for_context"]]}
    case = {"demo": {"age": 70, "sex": "M"}, "wd": [C5.wd("w1", "만성 신장병", 1)], "items": [C5.scr("c1", 1.7, d=2), C5.lab("u1", "UACR", 45, "mg/g", d=2)]}
    v5, r5 = R5.run_case(case, C5.T0)
    b = v5["reviews"][0]
    s6 = IS.select(case, C5.T0)
    out["R6_repeat_dropped"] = {"engine_actions": sorted(a for a in r5["final_actions"]), "before_info_needs": {k: [x["item"] for x in vv] for k, vv in b["info_needs"].items() if isinstance(vv, list) and vv},
                                "after_candidates": [(x["item"], x["repeat_required"], x["info_state"]["state"]) for x in s6["all_candidates"]],
                                "after_planned": [x["item"] for x in s6["planned_future"]]}
    import importlib.util
    spec = importlib.util.spec_from_file_location("ev_before", HERE / "outputs" / "base04_before_fix" / "evidence_deps_b05.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
        v, r = R6.run_case(dict(C6.CASES["S10A"]), C6.T0)
        m.Deps(R6.cx_for(None), r).self_support_violations()
        before = "NO_ERROR"
    except KeyError as ex:
        before = f"KeyError {ex}"
    out["D9_constraint_rule_keyerror"] = {"before_evidence_deps_b05": before, "after": R6.run_case(dict(C6.CASES["S10A"]), C6.T0)[0]["status"]}
    (HERE / "outputs" / "repro_b06.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, default=str)[:2500])


if __name__ == "__main__":
    main()

"""BASE-11 복합질환 검증 사례 45개를 BASE-12D 계층(합본 의심 지식)에서 다시 실행 — BASE-11 기대값(tests/scenarios_b11.EXPECT, 무수정) 대비 통과 여부와 F→F1 변화.
출력: outputs/scenarios_b12d.json (BASE-11 폴더에 쓰지 않음)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b12dpaths  # noqa: E402,F401
sys.path.insert(0, str(b12dpaths.B11 / "tests"))
import scenarios_b11 as SC  # noqa: E402
import service_b11 as S  # noqa: E402
import suspicion_b11 as Q  # noqa: E402
import suspicion_b12d as B  # noqa: E402


def tier_of(combo, n):
    for x in combo["candidates"] + combo["not_candidates"]:
        if x["concept"] == n:
            return x["tier"]
    return "NONE"


def main():
    rows = []
    for name, r in SC.S.items():
        e = SC.EXPECT[name]
        out = {"case": name, "expected_tier": sorted(e["tier"]), "expected_candidate": e["candidate"]}
        for layer in ("b11", "b12d"):
            if layer == "b12d":
                with B.active():
                    susp, combo, _, ex = S.run(copy.deepcopy({k: v for k, v in r.items() if k != "previous"}), info=False)
            else:
                susp, combo, _, ex = S.run(copy.deepcopy({k: v for k, v in r.items() if k != "previous"}), info=False)
            exist = {x["concept"] for x in combo["existing"]}
            t = tier_of(combo, e["new"])
            cands = [x["concept"] for x in combo["candidates"]]
            ecands = [c["concept"] for c in Q.candidates(susp, ex) if c["concept"] not in exist]
            out[layer] = {"tier": t, "tier_ok": t in e["tier"], "candidate_ok": (e["new"] in cands) == e["candidate"], "F_candidates": cands, "E_candidates": ecands}
        out["changed"] = out["b11"]["F_candidates"] != out["b12d"]["F_candidates"] or out["b11"]["tier"] != out["b12d"]["tier"]
        rows.append(out)
        print(name, out["b11"]["tier"], "→", out["b12d"]["tier"], "ok" if out["b12d"]["tier_ok"] and out["b12d"]["candidate_ok"] else "FAIL",
              "| F1", out["b12d"]["F_candidates"], "| F", out["b11"]["F_candidates"])
    res = {"n": len(rows), "b11_pass_tier_and_candidate": sum(x["b11"]["tier_ok"] and x["b11"]["candidate_ok"] for x in rows),
           "b12d_pass_tier_and_candidate": sum(x["b12d"]["tier_ok"] and x["b12d"]["candidate_ok"] for x in rows), "n_changed": sum(x["changed"] for x in rows),
           "note": "BASE-11 run_scenarios_b11 의 부가 검사(기존 질환 상태·정보 선택·이전 시점)는 제외 — tier·후보 여부만. 사례 입력은 MedMap 관찰 코드뿐이라 새 어휘(B12D:*)는 모름.",
           "rows": rows}
    (HERE / "outputs").mkdir(exist_ok=True)
    (HERE / "outputs" / "scenarios_b12d.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in res.items() if k != "rows"})


if __name__ == "__main__":
    main()

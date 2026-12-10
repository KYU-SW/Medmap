"""BASE-10B 지원 수준(실행 기준). BASE-10A 산정(capability_b10a — 대표 사례 102개·F1~F10·L2/L3 규칙)을 그대로 실행하고,
의심 질환 검토 기능 F11(tests/test_b10b.py SUSP 사례 — 실행 전 손 계산 기대 상태)을 질환별로 따로 확인한다. F11 은 L 단계 산정에 넣지 않는다(사전 등록 PREREG_B10B §5).
결과 outputs/capability_b10b.json(서비스 support_table 이 읽음). 대표 사례 FAIL·F11 실패 → 종료 코드 1."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
sys.path.insert(0, str(HERE / "tests"))
import capability_b10a as C  # noqa: E402
import test_b10b as TB  # noqa: E402


def f11():
    out = {}
    for name, (r, exp) in TB.SUSP.items():
        sv = TB.S.review(copy.deepcopy(r))["suspicion_review"]["by_disease"]
        for dz, st in exp.items():
            out.setdefault(dz, []).append({"case": name, "expected": st, "observed": sv[dz]["state"], "ok": sv[dz]["state"] == st})
    return out


def main():
    out = {"prereg": "docs/PREREG_B10B.md §5(BASE-10A §1 산정 규칙 그대로 + F11 별도)", "diseases": {}}
    susp = f11()
    for dz in C.CONCEPT:
        res, outs = C.run_dz(dz)
        f, level, pack = C.functions(dz, res, outs)
        con = C.CONCEPT[dz]
        f11c = susp.get(con, [])
        f["F11_suspicion"] = bool(f11c) and all(x["ok"] for x in f11c)
        failed = [k for k, v in f.items() if v is False and k != "F11_suspicion"]
        out["diseases"][con] = {"key": dz, "level": level, "level_basis": "실행 결과(tools/capability_b10b.py — BASE-10A 규칙)", "functions": f, "failed_functions": failed,
                                "suspicion_cases": f11c, "scenarios": res, "declared_target_level": (pack or {}).get("target_level_declared")}
        print(dz, level, "failed:", failed, "F11", f["F11_suspicion"], {t: v["status"] for t, v in res.items()})
    out["summary"] = {k: v["level"] for k, v in out["diseases"].items()}
    out["n_scenarios"] = sum(len(v["scenarios"]) for v in out["diseases"].values())
    out["n_scenario_pass"] = sum(1 for v in out["diseases"].values() for s in v["scenarios"].values() if s["status"] == "PASS")
    out["n_scenario_na"] = sum(1 for v in out["diseases"].values() for s in v["scenarios"].values() if s["status"] == "NA")
    out["n_scenario_fail"] = out["n_scenarios"] - out["n_scenario_pass"] - out["n_scenario_na"]
    out["f11_pass"] = sum(v["functions"]["F11_suspicion"] for v in out["diseases"].values())
    (HERE / "outputs").mkdir(exist_ok=True)
    (HERE / "outputs" / "capability_b10b.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(out["summary"], out["n_scenario_pass"], "/", out["n_scenarios"], "NA", out["n_scenario_na"], "F11", out["f11_pass"], "/ 12")
    sys.exit(1 if out["n_scenario_fail"] or out["f11_pass"] < len(out["diseases"]) else 0)


if __name__ == "__main__":
    main()

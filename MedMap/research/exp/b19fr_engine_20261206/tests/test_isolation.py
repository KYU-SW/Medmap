"""BASE-19 외부 비교 모델 분리 시험 (계획 v2 19절, 2026-12-04).

1) 정적: 엔진 패키지(base19_engine) 파이썬 파일에 외부 모델 이름·경로 문자열이 없다.
2) 실행: 파일 열기 감사 훅으로 외부 모델 출력·코드 경로(DiagAgent·BASD)를 열면 즉시 예외 → 그 상태에서 엔진이 끝까지 실행된다.
3) 49 질환 모델 비의존: DDXPlus·BASE-15 k10 모델 경로도 같은 방식으로 막은 상태에서 실행된다.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ENG = Path(__file__).resolve().parents[1]
FORBID = re.compile(r"diagagent|basd|medmap_b17_external|outputs/diagagent|base15_eval|ddxplus|k10_|b16_engine", re.I)
OPEN_FORBID = ("medmap_b17_external", "outputs/diagagent", "basd", "/ddxplus", "base15_eval", "b16_engine")


def test_static_no_external_refs():
    bad = []
    for f in ENG.rglob("*.py"):
        if "tests" in f.parts:
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#")[0]
            if FORBID.search(code) and not code.strip().startswith(('"', "'")):
                bad.append(f"{f.name}:{i}")
    assert not bad, bad


def _hook(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, Path)):
        p = str(args[0]).lower()
        if any(s in p for s in OPEN_FORBID):
            raise PermissionError(f"isolation: {p}")


def test_runtime_isolated():
    sys.addaudithook(_hook)
    sys.path.insert(0, str(ENG))
    import engine_b19 as EN
    out = EN.MedMapEngine().run({"case_id": "iso", "documents": [{"text": "65 year old man with COPD, now worsening dyspnea, new right calf swelling, "
                                                                          "tachycardia. D-dimer elevated. No fever."}],
                                 "doctor": {"hypotheses": [{"text": "COPD exacerbation"}]}, "setting": "ED"})
    assert out["ranked"], "no candidates"
    assert out["review"]["state"] in ("SUPPORTED", "NEEDS_CHECK", "OPPOSE", "INSUFFICIENT")
    mods = [s["module"] for s in out["trace"]]
    assert any("extract" in m for m in mods) and any("rank" in m for m in mods) and any("questions" in m for m in mods)

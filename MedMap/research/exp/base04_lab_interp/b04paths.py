"""BASE-04 import 경로(_paths 이름 금지 — 기존 실행기 충돌). BASE-03·BASE-02 경로를 그대로 재사용."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B03 = EXP / "base03_renal_knowledge"
for p in (str(B03), str(EXP / "exp_do07_timing_cohort")):
    if p not in sys.path:
        sys.path.insert(0, p)
import b03paths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

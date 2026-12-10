"""BASE-07A import 경로(_paths 이름 금지). BASE-06(→05·04·03·02) + 가용성 v3·실데이터 로더(exp_do01 run_dev_pilot) 경로."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for p in (EXP / "base06_info_select", EXP / "base05_dx_review" / "avail", EXP / "base04_lab_interp" / "avail", EXP / "exp_do01_overshadowing", EXP / "exp_do08_diag_perf"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import b06paths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

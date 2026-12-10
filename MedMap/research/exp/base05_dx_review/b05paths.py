"""BASE-05 import 경로(_paths 이름 금지). BASE-04·03·02 경로를 그대로 재사용."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B04 = EXP / "base04_lab_interp"
if str(B04) not in sys.path:
    sys.path.insert(0, str(B04))
import b04paths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

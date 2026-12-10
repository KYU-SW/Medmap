"""BASE-06 import 경로(_paths 이름 금지). BASE-05·04·03·02 경로 재사용."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B05 = EXP / "base05_dx_review"
if str(B05) not in sys.path:
    sys.path.insert(0, str(B05))
import b05paths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

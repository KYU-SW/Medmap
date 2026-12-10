"""BASE-07B-2 import 경로(_paths 이름 금지). BASE-07A(→06·05·04·03·02) + BASE-07B(수정 모듈) 경로."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for p in (EXP / "base07b_public_eval" / "fixes", EXP / "base07b_public_eval", EXP / "base07a_real_eval"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import b07apaths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))
SEALED = Path.home() / "medmap_base07b2_sealed"

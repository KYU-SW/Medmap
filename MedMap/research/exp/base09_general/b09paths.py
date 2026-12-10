"""BASE-09 import 경로(_paths 이름 금지). BASE-08·07B·06 경로 재사용 — 이전 단계 파일은 수정하지 않는다(실데이터 동결 보호)."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for q in (EXP / "base08_cdss", EXP / "base07b2_aki_state", EXP / "base07b_public_eval", EXP / "base07b_public_eval" / "fixes", EXP / "base06_info_select"):
    if str(q) not in sys.path:
        sys.path.insert(0, str(q))
import b06paths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))
KNOW = HERE / "knowledge"
SRC_LOCAL = HERE / "sources_local"

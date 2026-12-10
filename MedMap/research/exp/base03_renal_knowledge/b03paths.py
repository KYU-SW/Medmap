"""BASE-03 import 경로(이름을 _paths 로 짓지 않는다 — 기존 실행기 import _paths 와 충돌). BASE-02 경로 설정을 그대로 재사용."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B02 = EXP / "base02_integration"
for p in (str(B02), str(EXP / "exp_do04a_knowledge_extension"), str(EXP / "exp_do02b_ontology")):
    if p not in sys.path:
        sys.path.insert(0, p)
import b02paths  # noqa: E402,F401
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

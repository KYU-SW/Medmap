"""EXP-DO-04B-FIX 경로 설정(04·04A·04B 코드는 import 만, 수정 없음). 합성 전용 — 실데이터 차단 환경변수 고정."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
FIX = Path(__file__).resolve().parent
EXP = FIX.parent
D04 = EXP / "exp_do04_patient_kg_reasoning"
D04A = EXP / "exp_do04a_knowledge_extension"
D04B = EXP / "exp_do04b_optimization"
for p in (str(FIX), str(D04B), str(D04A), str(D04), str(D04 / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)
# 04B run_04b 와 같은 순서 보장: 04B 루트가 가장 앞(phase_a·md04b·cases_04b), FIX 는 그 앞
sys.path.remove(str(FIX))
sys.path.insert(0, str(FIX))

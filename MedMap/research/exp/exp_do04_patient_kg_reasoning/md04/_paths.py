"""import 경로(파일 I/O 없음). 03A·02B·01B 코드는 읽기 전용 import 만 한다(수정·바이트코드 캐시 생성 금지)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                       # exp_do04_patient_kg_reasoning
EXP = ROOT.parent
D03A = EXP / "exp_do03a_multidisease"
D03A_R1 = EXP / "exp_do03a_r1"
PART_A = ROOT / "part_a"
PART_D = ROOT / "part_d"
OUT = ROOT / "outputs"

for _d in (D03A, ROOT):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
from md03a import _paths as _p03a  # noqa: E402,F401  (02B·01B·common 경로 추가)

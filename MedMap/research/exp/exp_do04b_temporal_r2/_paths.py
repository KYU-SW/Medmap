"""04B-TEMPORAL-R2 경로(TEMPORAL 경로 설정 실행 뒤 이 폴더를 맨 앞에). 합성 전용."""
import os
import runpy
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
R2 = Path(__file__).resolve().parent
EXP = R2.parent
TEMP = EXP / "exp_do04b_temporal"
_g = runpy.run_path(str(TEMP / "_paths.py"))
D04, D04A, D04B, FIX = _g["D04"], _g["D04A"], _g["D04B"], _g["FIX"]
for p in (str(TEMP), str(R2)):
    while p in sys.path:
        sys.path.remove(p)
sys.path.insert(0, str(TEMP))
sys.path.insert(0, str(R2))

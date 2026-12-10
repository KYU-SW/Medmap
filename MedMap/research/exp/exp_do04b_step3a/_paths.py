"""STEP 3-A 경로(04B-TEMPORAL-R2 경로 실행 뒤 이 폴더를 맨 앞에). 합성 전용."""
import os
import runpy
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
S3A = Path(__file__).resolve().parent
EXP = S3A.parent
R2 = EXP / "exp_do04b_temporal_r2"
_g = runpy.run_path(str(R2 / "_paths.py"))
D04, D04A, D04B, FIX, TEMP = _g["D04"], _g["D04A"], _g["D04B"], _g["FIX"], _g["TEMP"]
for p in (str(TEMP), str(R2), str(S3A)):
    while p in sys.path:
        sys.path.remove(p)
sys.path.insert(0, str(TEMP))
sys.path.insert(0, str(R2))
sys.path.insert(0, str(S3A))

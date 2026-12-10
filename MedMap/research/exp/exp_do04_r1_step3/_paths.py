"""STEP 3 실행기 v4 경로. STEP 3-A(B6s-v2)·R2·TEMP·FIX·04B·04·04A·03A-R1·01A 코드는 import 만(무수정)."""
import os
import runpy
import sys
from pathlib import Path

S3 = Path(__file__).resolve().parent
EXP = S3.parent
R1 = EXP / "exp_do04_r1"
S3A = EXP / "exp_do04b_step3a"
D01A = EXP / "exp_do01_overshadowing"
_g = runpy.run_path(str(S3A / "_paths.py"))
for p in (str(R1), str(S3)):
    while p in sys.path:
        sys.path.remove(p)
sys.path.insert(0, str(R1))
sys.path.insert(0, str(S3))

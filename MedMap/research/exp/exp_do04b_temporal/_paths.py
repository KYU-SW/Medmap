"""04B-TEMPORAL 경로(04B-FIX 경로 설정을 그대로 실행한 뒤 이 폴더를 맨 앞에). 합성 전용 — 실데이터 차단 환경변수 고정."""
import os
import runpy
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
TEMP = Path(__file__).resolve().parent
EXP = TEMP.parent
FIX = EXP / "exp_do04b_fix"
_g = runpy.run_path(str(FIX / "_paths.py"))
D04, D04A, D04B = _g["D04"], _g["D04A"], _g["D04B"]
for p in (str(TEMP),):
    while p in sys.path:
        sys.path.remove(p)
    sys.path.insert(0, p)

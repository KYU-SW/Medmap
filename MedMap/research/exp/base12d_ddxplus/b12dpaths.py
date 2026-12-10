"""BASE-12D import 경로: BASE-11(exp/base11_combo) → 동결 기준선 BASE-10B 를 읽기 전용으로 쓴다(이전 폴더 파일 무수정). 이 폴더 모듈이 앞에 온다."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B11 = EXP / "base11_combo"
if str(B11) not in sys.path:
    sys.path.insert(0, str(B11))
import b11paths  # noqa: E402,F401  (BASE-11 → BASE-10B 경로)
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))
KNOW = HERE / "knowledge"
SRC_LOCAL = HERE / "sources_local"

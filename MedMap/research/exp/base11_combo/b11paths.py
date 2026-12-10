"""BASE-11 import 경로: 동결 기준선 BASE-10B(exp/base10b_general)를 그대로 읽기 전용으로 쓴다(파일 무수정). 이 폴더 모듈이 앞에 온다."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B10B = EXP / "base10b_general"
if str(B10B) not in sys.path:
    sys.path.insert(0, str(B10B))
import b09paths  # noqa: E402,F401  (BASE-10B 경로 — 이전 단계 경로 포함)
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))
KNOW = HERE / "knowledge"

"""EXP-DO-02A 사람 검증 도구(로컬 전용, 외부 의존 없음)."""
import sys
from pathlib import Path

_P = str(Path(__file__).resolve().parents[1])
if _P not in sys.path:
    sys.path.insert(0, _P)

"""EXP-DO-03A-R1 PART D §21 — 02A 사람 검증 도구를 수정 없이 import 하는 얇은 확장(로컬 전용, 외부 의존 없음).

02A 원본(exp_do02a_temporal_extraction/annotation/*)은 수정하지 않는다. 경로 추가와 import 만 한다.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True        # 02A 폴더에 캐시 파일을 만들지 않음(쓰기 범위 보호)
_EXP = Path(__file__).resolve().parents[3]
_DO02A = _EXP / "exp_do02a_temporal_extraction"
if str(_DO02A) not in sys.path:
    sys.path.insert(0, str(_DO02A))

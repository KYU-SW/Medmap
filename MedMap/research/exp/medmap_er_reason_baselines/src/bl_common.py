"""medmap_er_reason_baselines 공통. 기존 pilot 의 공통 모듈·평가 도구를 읽기 전용으로 재사용."""
from __future__ import annotations

import sys
from pathlib import Path

PILOT_SRC = Path(__file__).resolve().parents[2] / "medmap_er_reason_pilot" / "src"
if str(PILOT_SRC) not in sys.path:
    sys.path.insert(0, str(PILOT_SRC))

from er_common import DATA, SEALED, count_dist, dump, mask_dist, mask_small, norm, pc, small  # noqa: E402,F401
import er3_eval as EV  # noqa: E402,F401

BL = Path(__file__).resolve().parents[1]
OUT = BL / "outputs"
BL_SEALED = SEALED.parent / "medmap_er_reason_baselines_sealed"
S1_RUN = "20261112_03"

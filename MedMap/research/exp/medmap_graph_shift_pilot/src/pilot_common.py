"""medmap_graph_shift_pilot 공통 경로·공개 출력 규칙.

- 원본(credentialed): <WINDOWS_HOME>/Downloads 아래. 읽기 전용, 복사·다운로드 없음.
- 환자 단위 산출물: SEALED(권한 700) 에만 둔다. 세션 출력·공개 보고서에는 집계만.
- 공개 집계 칸: 1~9 는 '<10' 으로 가린다.
"""
from __future__ import annotations

import json
from pathlib import Path

DL = Path("<WINDOWS_HOME>/Downloads")
RAW = DL / "mimic_raw"
HOSP = RAW / "mimiciv_3.1" / "hosp"
NOTE = RAW / "mimic-iv-note_2.2" / "note"
ED_ZIP = DL / "mimic-iv-ed-2.2.zip"
ECG_EXT_ZIP = DL / "mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip"
CARDIAC_ZIP = DL / "mimic-iv-ext-cardiac-disease-1.0.0.zip"
EXT_PE = DL / "MIMIC-IV-Ext-PE.csv"

SEALED = Path(__import__("os").path.expanduser("~/medmap_graph_shift_sealed"))
PILOT = Path(__file__).resolve().parents[1]
OUT = PILOT / "outputs"
SMALL_CELL = 10


def cell(n):
    """공개 출력용 건수: 0 은 0, 1~9 는 '<10'."""
    n = int(n)
    return n if n == 0 or n >= SMALL_CELL else f"<{SMALL_CELL}"


def pct(k, n, nd=2):
    """비율(%) — 분자가 1~9 면 가린다."""
    k, n = int(k), int(n)
    if n == 0:
        return None
    if 0 < k < SMALL_CELL:
        return f"<{SMALL_CELL}건"
    return round(100.0 * k / n, nd)


def dump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    tmp.replace(path)

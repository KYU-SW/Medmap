"""EXP-02 MIMIC 로컬 경로·공개 출력 규칙(환자 행은 세션에 넣지 않는다).

- 원본(credentialed, PhysioNet DUA): <WINDOWS_HOME>/Downloads/ 아래(새 다운로드 없음).
- 환자 단위 산출물: SEALED(로컬, 권한 700) — Claude 세션은 읽지 않는다. 사용자가 로컬에서만 연다.
- 공개(세션) 산출물: 집계·어휘만. 10 미만 칸은 '<10' 으로 가린다(SMALL_CELL).
"""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

DL = Path("<WINDOWS_HOME>/Downloads")
RAW = DL / "mimic_raw"
ED_ZIP = DL / "mimic-iv-ed-2.2.zip"
ECG_EXT_ZIP = DL / "mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip"
CARDIAC_ZIP = DL / "mimic-iv-ext-cardiac-disease-1.0.0.zip"
HOSP = RAW / "mimiciv_3.1" / "hosp"
NOTE = RAW / "mimic-iv-note_2.2" / "note"
ECG = RAW / "mimic-iv-ecg_1.0"

SEALED = Path(__import__("os").path.expanduser("~/medmap_exp02_sealed"))
SMALL_CELL = 10


def cell(n: int) -> str | int:
    """공개 출력용 건수: 0 은 0, 1~9 는 '<10'."""
    n = int(n)
    return n if n == 0 or n >= SMALL_CELL else f"<{SMALL_CELL}"


def zmember(zpath: Path, suffix: str) -> str:
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.endswith(suffix)]
    if len(names) != 1:
        raise FileNotFoundError(f"{zpath.name}: {suffix} → {names}")
    return names[0]


def open_zip_csv(zpath: Path, suffix: str):
    z = zipfile.ZipFile(zpath)
    return z.open(zmember(zpath, suffix))


def sha256_file(p: Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()

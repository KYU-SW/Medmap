"""제출 ZIP(Windows Downloads): 보고서 + 전체 재현 패키지(MedMap_CDSS_BASE10A) + 깨끗한 환경 실행 기록. 개인 경로·이메일·로그·원문 사본·보호 자료 검사."""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

PKG = Path(sys.argv[1]).resolve()
DEST = Path("<WINDOWS_HOME>/Downloads/MedMap_BASE-10A_submission_20261201.zip")
HOME = str(Path.home()).encode()
n = 0
with zipfile.ZipFile(DEST, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(PKG / "exp" / "base10a_general" / "REPORT_BASE10A.md", "REPORT_BASE10A.md")
    for f in sorted(PKG.rglob("*")):
        if not f.is_file() or "__pycache__" in f.parts or ".venv" in f.parts or f.parts[-2:-1] == ("logs",) or "data" in f.relative_to(PKG).parts[:1]:
            continue
        z.write(f, f"MedMap_CDSS_BASE10A/{f.relative_to(PKG)}")
        n += 1
leak = []
with zipfile.ZipFile(DEST) as z:
    for i in z.infolist():
        b = z.read(i)
        if i.filename.endswith((".pkl", ".npz", ".png")):
            continue
        if HOME in b or re.search(rb"[\w.]+@gmail\.com", b):
            leak.append(i.filename)
print(DEST, n + 1, "files", DEST.stat().st_size, "bytes", "leak:", leak)

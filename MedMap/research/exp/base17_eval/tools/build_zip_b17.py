"""BASE-16 제출 ZIP — 코드·집계 결과·표·그래프·보고서·연구 규칙만. 환자 단위 자료(local_protected)·UMLS/SNOMED 파생 사전·예측 원본(jsonl) 제외.
출력: Windows Downloads/MedMap_BASE17_<날짜>.zip + 내부 SHA256SUMS.txt"""
from __future__ import annotations

import hashlib
import zipfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
WT = HERE.parents[1]
DST = Path("<WINDOWS_HOME>/Downloads") / f"MedMap_BASE17_{date.today():%Y%m%d}.zip"
INCLUDE = ["REPORT_BASE17.md", "outputs/TABLES_B17.md"] + [str(p.relative_to(HERE)) for p in sorted((HERE / "figures").glob("*.png"))] \
    + [str(p.relative_to(HERE)) for p in sorted((HERE / "tools").glob("*.py"))] + [str(p.relative_to(HERE)) for p in sorted((HERE / "tools").glob("*.sh"))] \
    + [str(p.relative_to(HERE)) for p in sorted((HERE / "outputs").rglob("*.json"))]
BLOCK = ("local_protected", ".jsonl", ".parquet", "cache", "vocab")


def main():
    files = [f for f in INCLUDE if not any(b in f for b in BLOCK)]
    sums = []
    with zipfile.ZipFile(DST, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            p = HERE / f
            data = p.read_bytes()
            z.writestr(f"BASE17/{f}", data)
            sums.append(f"{hashlib.sha256(data).hexdigest()}  BASE17/{f}")
        rules = (WT / "CLAUDE.md").read_bytes()
        z.writestr("BASE17/RESEARCH_RULES_main-ai_CLAUDE.md", rules)
        sums.append(f"{hashlib.sha256(rules).hexdigest()}  BASE17/RESEARCH_RULES_main-ai_CLAUDE.md")
        z.writestr("BASE17/SHA256SUMS.txt", "\n".join(sums) + "\n")
    print(DST, len(files) + 2, round(DST.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()

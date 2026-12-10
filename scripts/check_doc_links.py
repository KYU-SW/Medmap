"""README·docs·demo 문서의 상대 링크가 실제 파일로 이어지는지 검사(CI). 깨진 링크가 있으면 실패."""
import os
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
files = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "demo" / "README.md"]
bad = []
for f in files:
    for link in re.findall(r"\]\(([^)\s]+)\)", f.read_text(encoding="utf-8")):
        if link.startswith(("http://", "https://", "#", "mailto:")):
            continue
        target = (f.parent / urllib.parse.unquote(link.split("#")[0])).resolve()
        if not target.exists():
            bad.append(f"{f.relative_to(ROOT)} → {link}")
print("\n".join(bad) or f"문서 {len(files)}개 상대 링크 모두 유효")
sys.exit(1 if bad else 0)

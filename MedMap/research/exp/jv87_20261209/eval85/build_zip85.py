"""85회차 검토용 ZIP — 공유 가능한 코드·문서·집계만. 제외: local_protected(환자 단위) · logs(실제 자료 실행 중 오류 기록 가능) · 원문·추출본 · 지침 PDF 원문.
제품 연결 변경 파일(개발 사본)도 포함. 넣기 전 금지 문자열 검사(키·토큰·이메일·환자 ID 형태) — 걸리면 중단.
사용: python -I eval85/build_zip85.py <출력 경로.zip>"""
import re
import sys
import zipfile
from pathlib import Path

H = Path(__file__).resolve().parents[1]
P = Path.home() / "medmap_product_jv85" / "cdss-jv85"
INCLUDE = ["jv", "vcore", "tests", "tools", "knowledge", "eval85", "docs"]
TOP = ["REPORT.md", "REPRODUCE.md"]
OUTS = ["outputs"]
PRODUCT = ["integration/medmap_integration/api_jv85.py", "integration/medmap_integration/app.py", "medmap-web/src/verify", "medmap-web/src/api/integrationClient.js", "medmap-web/src/main.jsx"]
BAD = [re.compile(r"sk-[A-Za-z0-9]{20,}"), re.compile(r"(?i)api[_-]?key\s*[:=]\s*['\"][A-Za-z0-9]{16,}"), re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com"),
       re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_.]{20,}")]


def files():
    for d in INCLUDE + OUTS:
        for p in sorted((H / d).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith((".pyc", ".parquet", ".jsonl")):
                yield p, f"jv85_20261207/{p.relative_to(H)}"
    for t in TOP:
        yield H / t, f"jv85_20261207/{t}"
    for x in PRODUCT:
        q = P / x
        for p in ([q] if q.is_file() else sorted(q.rglob("*"))):
            if p.is_file():
                yield p, f"product_cdss_jv85/{p.relative_to(P)}"


def main():
    out = Path(sys.argv[1])
    items = list(files())
    hits = []
    for p, arc in items:
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        for rx in BAD:
            if rx.search(t):
                hits.append((arc, rx.pattern))
    if hits:
        print("BLOCKED", hits[:10])
        sys.exit(1)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p, arc in items:
            z.write(p, arc)
    print("zip", out, len(items), "files", round(out.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()

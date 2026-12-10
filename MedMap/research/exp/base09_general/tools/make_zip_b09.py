"""GPT 검토용 ZIP(Windows Downloads). 포함: 보고서·코드·지식 파일·출처표·시험·결과 JSON·제품 변경 파일·시연 화면. 제외: 원문 사본(sources_local — 저작권), 로그, 봉인·승인 파일, 개인 경로(포함 파일의 홈 경로는 ~ 로 치환)."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PROD = Path.home() / "medmap-worktrees" / "cdss-integration"
DEST = Path("<WINDOWS_HOME>/Downloads/MedMap_BASE-09_submission_20261201.zip")
files = [HERE / "REPORT_BASE09.md", *sorted(HERE.glob("*.py")), *sorted((HERE / "tools").glob("*.py")), *sorted((HERE / "tests").glob("*.*")),
         *sorted((HERE / "knowledge").rglob("*.yaml")), *sorted((HERE / "docs").glob("*.md")), *sorted((HERE / "outputs").glob("*.*"))]
prod = ["integration/medmap_integration/api_cdss.py", "integration/tests/test_cdss_api.py", "integration/tools/cdss_browser_demo_b09.e2e.mjs",
        "medmap-web/src/doctor/sections/CdssReviewSection.jsx", "medmap-web/src/doctor/CdssReview.test.jsx", "medmap-web/src/api/integrationClient.js"]
HOME = str(Path.home())
n = 0
with zipfile.ZipFile(DEST, "w", zipfile.ZIP_DEFLATED) as z:
    for f in files:
        if f.is_file() and "__pycache__" not in f.parts:
            t = f.read_bytes()
            if f.suffix in (".py", ".md", ".yaml", ".json", ".csv", ".mjs", ".jsx", ".js"):
                t = t.decode("utf-8").replace(HOME, "~").encode("utf-8")
            z.writestr(f"base09_general/{f.relative_to(HERE)}", t)
            n += 1
    for p in prod:
        t = (PROD / p).read_text(encoding="utf-8").replace(HOME, "~")
        z.writestr(f"product_cdss_integration/{p}", t)
        n += 1
    for f in sorted((PROD / "integration/demo_screens_b09").glob("*")):
        z.writestr(f"product_cdss_integration/integration/demo_screens_b09/{f.name}", f.read_bytes() if f.suffix == ".png" else f.read_text(encoding="utf-8").replace(HOME, "~").encode())
        n += 1
with zipfile.ZipFile(DEST) as z:
    leak = [i.filename for i in z.infolist() if not i.filename.endswith(".png") and (HOME.encode() in z.read(i) or re.search(rb"[\w.]+@[\w.]+\.(com|net|org)", z.read(i)))]
print(DEST, n, "files", DEST.stat().st_size, "bytes", "leak_check:", leak)

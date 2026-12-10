"""검토용 ZIP(Windows Downloads). 포함: 보고서·문서·코드·시험·집계 JSON·DDXPlus 사례별 예측(공개 합성)·DDXPlus 학습 모델(공개 합성 학습).
제외: local_protected/(MC-MED 사례·모델) · 학습 자료 npz(재생성 가능, 대용량) · 분할 CSV(재생성 가능) · logs/ 의 safe_run 로그 · __pycache__."""
import hashlib
import os
import zipfile
from pathlib import Path

H = Path(__file__).resolve().parents[1]
DST = Path(os.environ.get("MEDMAP_ZIP_DST") or (Path.home() / "Downloads"))   # ZIP 저장 폴더(환경변수로 지정)
name = "MedMap_이상적입력_알고리즘비교_야간_20261207.zip"
skip_dirs = {"local_protected", "__pycache__", "splits"}
inc = []
for p in sorted(H.rglob("*")):
    if p.is_dir():
        continue
    rel = p.relative_to(H)
    if set(rel.parts) & skip_dirs:
        continue
    if p.suffix == ".npz":
        continue
    if rel.parts[0] == "logs" and not p.name.endswith((".done", ".txt")):
        continue
    inc.append((p, rel))
if not DST.exists():
    DST = H
out = DST / name
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p, rel in inc:
        z.write(p, f"ideal_bench_20261207/{rel}")
# 비밀·개인 경로 검사(텍스트 파일만)
bad = []
for p, rel in inc:
    if p.suffix in (".py", ".md", ".json", ".sh", ".txt", ".done"):
        t = p.read_text(errors="ignore")
        for pat in ("api_key", "sk-ant", "password", "@gmail"):
            if pat in t.lower():
                bad.append((str(rel), pat))
print(out, len(inc), f"{out.stat().st_size / 1e6:.1f}MB", "sha256", hashlib.sha256(out.read_bytes()).hexdigest()[:16], "secret_hits", bad)

"""BASE-16 트랙 E — MIMIC-III 1.4 완료 파일만 공식 SHA256 대조 후 로컬 보호 폴더로 복사(원문 미열람). 사용: python e0_mimic3_stage.py <SHA256SUMS> 파일명..."""
import hashlib, json, shutil, sys
from pathlib import Path
DL = Path("<WINDOWS_HOME>/Downloads"); DST = Path.home() / "medmap_ext_data" / "mimic3_1.4"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "e0"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()
sums = {l.split()[1].lstrip("*"): l.split()[0] for l in Path(sys.argv[1]).read_text().splitlines() if len(l.split()) == 2}
DST.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
rep = json.loads((OUT / "mimic3_stage.json").read_text()) if (OUT / "mimic3_stage.json").exists() else {}
for fn in sys.argv[2:]:
    src = DL / fn
    if not src.exists():
        rep[fn] = {"status": "NOT_DOWNLOADED"}; continue
    h = sha(src); ok = h == sums.get(fn)
    if ok:
        shutil.copy2(src, DST / fn); ok = sha(DST / fn) == sums[fn]
    rep[fn] = {"status": "SHA_OK" if ok else "SHA_MISMATCH", "bytes": src.stat().st_size, "sha256_prefix": h[:12]}
(OUT / "mimic3_stage.json").write_text(json.dumps(rep, indent=1)); print(json.dumps(rep))

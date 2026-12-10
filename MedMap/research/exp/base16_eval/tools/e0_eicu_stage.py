"""BASE-16 트랙 C — eICU-CRD 2.0 다운로드 완료 파일만 로컬 보호 폴더로 복사 + 공식 SHA256 대조(2026-12-04).
- 진행 중(.crdownload) 파일은 건드리지 않는다. 이미 복사·검증된 파일은 다시 복사하지 않는다.
- 원문 내용은 읽지 않는다(해시만). 출력: outputs/e0/eicu_stage.json (파일명·크기·해시 일치 여부만).
사용: python e0_eicu_stage.py <SHA256SUMS 파일> [<SHA256SUMS 파일2> ...]"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

DL = Path("<WINDOWS_HOME>/Downloads")
DST = Path.home() / "medmap_ext_data" / "eicu_crd_2.0"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "e0"
WANT = ["diagnosis", "admissionDx", "patient", "pastHistory", "lab", "physicalExam", "vitalAperiodic", "vitalPeriodic", "note"]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def main():
    sums = {}
    for s in sys.argv[1:]:
        for line in Path(s).read_text().splitlines():
            parts = line.split()
            if len(parts) == 2:
                sums[parts[1].lstrip("*")] = parts[0]
    DST.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rep = {}
    prev = json.loads((OUT / "eicu_stage.json").read_text()) if (OUT / "eicu_stage.json").exists() else {}
    for t in WANT:
        fn = f"{t}.csv.gz"
        src, dst = DL / fn, DST / fn
        if prev.get(fn, {}).get("sha_ok") and dst.exists():
            rep[fn] = prev[fn]
            continue
        if not src.exists():
            rep[fn] = {"status": "NOT_DOWNLOADED"}
            continue
        if fn not in sums:
            rep[fn] = {"status": "NO_OFFICIAL_HASH"}
            continue
        h = sha(src)
        ok = h == sums[fn]
        if ok:
            shutil.copy2(src, dst)
            ok = sha(dst) == sums[fn]
        rep[fn] = {"status": "SHA_OK" if ok else "SHA_MISMATCH", "sha_ok": ok, "bytes": src.stat().st_size, "sha256_prefix": h[:12]}
    (OUT / "eicu_stage.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v["status"] for k, v in rep.items()}))


if __name__ == "__main__":
    main()

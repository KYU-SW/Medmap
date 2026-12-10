"""BASE-10A 동결: 평가 전 코드·의료 지식·시험·전처리 해시 기록(outputs/freeze_b10a.json). --check 는 현재 해시와 대조(채점 전 필수)."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
OUT = HERE / "outputs" / "freeze_b10a.json"


def files():
    fs = sorted(p for p in HERE.rglob("*") if p.is_file() and p.suffix in (".py", ".yaml", ".md") and "__pycache__" not in p.parts and "outputs" not in p.parts and "logs" not in p.parts)
    fz = EXP / "base07b2_fix_eval/governance/FROZEN_B07B2.json"
    if fz.is_file():
        dep = json.loads(fz.read_text(encoding="utf-8"))
        extra = sorted(set(dep["code"]) | set(dep["knowledge"]))
    else:                                    # 재현 패키지: 실데이터 실행기 폴더 미포함 → 패키지 안 exp/ 의 .py·.yaml 전부를 대신 동결
        extra = sorted(str(p.relative_to(EXP)) for p in EXP.rglob("*") if p.is_file() and p.suffix in (".py", ".yaml") and "__pycache__" not in p.parts
                       and "base10a_general" not in p.parts)
    return [str(p.relative_to(EXP)) for p in fs] + extra


def digest():
    return {f: hashlib.sha256((EXP / f).read_bytes()).hexdigest() for f in files() if (EXP / f).exists()}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        old = json.loads(OUT.read_text(encoding="utf-8"))["files"]
        cur = digest()
        diff = sorted(k for k in set(old) | set(cur) if old.get(k) != cur.get(k))
        print(json.dumps({"changed": diff, "n": len(cur)}, ensure_ascii=False))
        sys.exit(1 if diff else 0)
    d = digest()
    OUT.write_text(json.dumps({"frozen_at": datetime.now(timezone.utc).isoformat(), "n_files": len(d), "files": d}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("frozen", len(d))

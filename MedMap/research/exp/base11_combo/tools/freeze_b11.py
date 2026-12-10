"""BASE-11 동결: base11_combo(.py·.yaml·docs/PREREG_B11.md) + 동결 기준선 BASE-10B·BASE-10A·09·08 코드 + 이전 단계 의존(FROZEN_B07B2 / 패키지는 exp 전체).
--check 불일치 → 종료 코드 1(예측·채점 차단). --refreeze 는 사유를 history 에 남길 것."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
OUT = HERE / "outputs" / "freeze_b11.json"
SKIP = ("__pycache__", "outputs", "logs", "sources_local", "package_files")
DIRS = ("base11_combo", "base10b_general", "base10a_general", "base09_general", "base08_cdss")


def _code(d):
    return sorted(p for p in d.rglob("*") if p.is_file() and p.suffix in (".py", ".yaml") and not set(SKIP) & set(p.relative_to(d).parts))


def files():
    fs = []
    for d in DIRS:
        if (EXP / d).is_dir():
            fs += _code(EXP / d)
    fs += sorted((HERE / "docs").glob("PREREG_*.md"))
    out = [str(p.relative_to(EXP)) for p in fs]
    fz = EXP / "base07b2_fix_eval/governance/FROZEN_B07B2.json"
    if fz.is_file():
        dep = json.loads(fz.read_text(encoding="utf-8"))
        out += sorted(set(dep["code"]) | set(dep["knowledge"]))
    else:
        out += sorted(str(p.relative_to(EXP)) for p in EXP.rglob("*") if p.is_file() and p.suffix in (".py", ".yaml") and "__pycache__" not in p.parts
                      and p.relative_to(EXP).parts[0] not in DIRS)
    return sorted(set(out))


def digest():
    return {f: hashlib.sha256((EXP / f).read_bytes()).hexdigest() for f in files() if (EXP / f).exists()}


def total(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        if not OUT.exists():
            print(json.dumps({"error": "동결 기록 없음"}))
            sys.exit(1)
        old = json.loads(OUT.read_text(encoding="utf-8"))["files"]
        cur = digest()
        diff = sorted(k for k in set(old) | set(cur) if old.get(k) != cur.get(k))
        print(json.dumps({"changed": diff, "n": len(cur), "digest": total(cur)}, ensure_ascii=False))
        sys.exit(1 if diff else 0)
    if OUT.exists() and "--refreeze" not in sys.argv:
        raise SystemExit("동결 기록이 이미 있음(--refreeze + 사유 기록)")
    d = digest()
    hist = json.loads(OUT.read_text(encoding="utf-8")).get("history", []) if OUT.exists() else []
    reason = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--reason=")), "최초 동결")
    hist.append({"digest": total(d), "at": datetime.now(timezone.utc).isoformat(), "reason": reason})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"frozen_at": datetime.now(timezone.utc).isoformat(), "n_files": len(d), "digest": total(d), "history": hist, "files": d},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("frozen", len(d), total(d)[:16])

"""BASE-10B 동결: 평가 전 코드·의료 지식·사전 등록 해시(outputs/freeze_b10b.json). --check = 현재 해시 대조(불일치 → 종료 코드 1, 채점·예측 차단).
대상: base10b_general(.py·.yaml·docs/PREREG_*.md) + 비교 방법 코드(base10a_general·base09_general·base08_cdss 의 .py·.yaml) + 이전 단계 의존(FROZEN_B07B2 목록 — 재현 패키지는 패키지 안 exp/ 전부)."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
OUT = HERE / "outputs" / "freeze_b10b.json"
SKIP = ("__pycache__", "outputs", "logs", "sources_local", "package_files")


def _code(d: Path):
    return sorted(p for p in d.rglob("*") if p.is_file() and p.suffix in (".py", ".yaml") and not set(SKIP) & set(p.relative_to(d).parts))


def files():
    fs = _code(HERE) + sorted((HERE / "docs").glob("PREREG_*.md"))
    for other in ("base10a_general", "base09_general", "base08_cdss"):
        if (EXP / other).is_dir():
            fs += _code(EXP / other)
    out = [str(p.relative_to(EXP)) for p in fs]
    fz = EXP / "base07b2_fix_eval/governance/FROZEN_B07B2.json"
    if fz.is_file():
        dep = json.loads(fz.read_text(encoding="utf-8"))
        out += sorted(set(dep["code"]) | set(dep["knowledge"]))
    else:                                    # 재현 패키지: 패키지 안 exp/ 의 .py·.yaml 전부
        out += sorted(str(p.relative_to(EXP)) for p in EXP.rglob("*") if p.is_file() and p.suffix in (".py", ".yaml") and "__pycache__" not in p.parts
                      and p.relative_to(EXP).parts[0] not in ("base10b_general", "base10a_general", "base09_general", "base08_cdss"))
    return sorted(set(out))


def digest():
    return {f: hashlib.sha256((EXP / f).read_bytes()).hexdigest() for f in files() if (EXP / f).exists()}


def total(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        if not OUT.exists():
            print(json.dumps({"error": "동결 기록 없음"}, ensure_ascii=False))
            sys.exit(1)
        old = json.loads(OUT.read_text(encoding="utf-8"))["files"]
        cur = digest()
        diff = sorted(k for k in set(old) | set(cur) if old.get(k) != cur.get(k))
        print(json.dumps({"changed": diff, "n": len(cur), "digest": total(cur), "frozen_digest": total(old)}, ensure_ascii=False))
        sys.exit(1 if diff else 0)
    if OUT.exists() and "--refreeze" not in sys.argv:
        raise SystemExit(f"동결 기록이 이미 있음(덮어쓰지 않음 — 다시 동결하려면 --refreeze, 사유를 보고서에 기록): {OUT}")
    d = digest()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"frozen_at": datetime.now(timezone.utc).isoformat(), "n_files": len(d), "digest": total(d), "files": d}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print("frozen", len(d), total(d)[:16])

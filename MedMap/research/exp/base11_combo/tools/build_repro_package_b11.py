"""BASE-11 재현 패키지 생성. 사용: python -I tools/build_repro_package_b11.py <BASE-10B 재현 패키지> <출력 폴더>
- BASE-10B 패키지(이전 단계 실행 의존 + 비교 방법 코드 + 제품 필요 부분)를 그대로 복사(가상환경·내려받은 자료·실행 결과 제외)
- exp/base11_combo 추가(로그·실행 결과 제외 — outputs 는 개발 동결 기록만 freeze_b11_dev.json 으로)
- 루트 실행 파일·README 를 BASE-11 판으로, BASE-11 동결을 패키지 파일 목록으로 다시 만들고 개발 동결과 공통 파일 해시 비교
- 개인 절대 경로 치환 검사"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
HOME = str(Path.home())
SRC, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
if OUT.exists():
    raise SystemExit(f"출력 폴더가 이미 있음(덮어쓰지 않음): {OUT}")


def ign(d, names):
    p = Path(d).resolve()
    out = [n for n in names if n in ("__pycache__", ".venv") or n.endswith(".pyc")]
    if p == SRC:
        out += [n for n in names if n == "data"]
    if p.name == "outputs" and p.parent.name in ("base10b_general", "base10a_general", "base09_general"):
        out += [n for n in names if n in ("mimic", "ddxplus")]
    return out


shutil.copytree(SRC, OUT, ignore=ign)
shutil.copytree(HERE.parent / "base10b_general" / "package_files", OUT / "exp" / "base10b_general" / "package_files", dirs_exist_ok=True)  # BASE-10B 시험이 읽는 실행 스크립트(루트는 BASE-11 판)
dst = OUT / "exp" / "base11_combo"
shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("__pycache__", "logs", "outputs", "package_files", "*.pyc"))
(dst / "outputs").mkdir()
shutil.copy2(HERE / "outputs" / "freeze_b11.json", dst / "outputs" / "freeze_b11_dev.json")
for f in ("run_all_tests.sh", "run_public_eval.sh", "README.md"):
    (OUT / f).unlink(missing_ok=True)
for f in (HERE / "package_files").rglob("*"):
    if f.is_file() and "__pycache__" not in f.parts:
        d = OUT / f.relative_to(HERE / "package_files")
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, d)
for sh in OUT.rglob("*.sh"):
    sh.chmod(0o755)
leaks = []
for f in OUT.rglob("*"):
    if f.is_file() and f.suffix in (".py", ".yaml", ".json", ".md", ".sh", ".txt", ".csv", ".jsonl", ".mjs"):
        t = f.read_text(encoding="utf-8", errors="ignore")
        if HOME in t or re.search(r"[\w.]+@gmail\.com", t):
            f.write_text(t.replace(HOME, "~"), encoding="utf-8")
            leaks.append(str(f.relative_to(OUT)))
p = subprocess.run([sys.executable, "-I", str(dst / "tools" / "freeze_b11.py"), "--reason=재현 패키지 파일 목록으로 동결(개발 동결은 freeze_b11_dev.json)"], capture_output=True, text=True)
dev = json.loads((dst / "outputs" / "freeze_b11_dev.json").read_text(encoding="utf-8"))["files"]
pkg = json.loads((dst / "outputs" / "freeze_b11.json").read_text(encoding="utf-8"))["files"]
common = sorted(set(dev) & set(pkg))
diff = [k for k in common if dev[k] != pkg[k]]
(dst / "outputs" / "package_freeze_compare_b11.json").write_text(json.dumps({"n_dev": len(dev), "n_package": len(pkg), "n_common": len(common), "common_hash_mismatch": diff,
                                                                            "note": "불일치 = 개인 경로 → 패키지 상대 경로 치환 파일만이어야 함"}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"files": sum(1 for _ in OUT.rglob("*") if _.is_file()), "home_replaced": leaks, "freeze": p.stdout.strip() + p.stderr[-300:], "common": len(common),
                  "mismatch": diff}, ensure_ascii=False))

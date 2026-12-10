"""BASE-10B 재현 패키지 생성. 사용: python -I tools/build_repro_package_b10b.py <BASE-10A 최종 패키지> <출력 폴더>
- 이전 단계 의존 파일 = BASE-10A 최종 패키지(실행 추적으로 확인한 의존 + 제품 필요 부분 + 경로 수정본) 그대로 복사
- 비교 방법·현재 엔진 = 개발 폴더 원본으로 덮어씀: base10b_general · base10a_general · base09_general · base08_cdss
- 제외: 저작권 지침 원문(sources_local), 로그, 기존 예측·채점 결과(outputs/mimic·outputs/ddxplus — 처음부터 재생성해야 함), 보호·정답·봉인 자료, __pycache__
- 동결: 개발 동결 기록(freeze_b10b_dev.json)을 넣고, 패키지 파일 목록으로 다시 동결(--refreeze) — 개발 동결과 공통 파일의 해시 일치 여부를 package_freeze_compare.json 에 기록
- 검사: 개인 절대 경로·이메일 문자열 치환"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
HOME = str(Path.home())
SRC_PKG, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
if OUT.exists():
    raise SystemExit(f"출력 폴더가 이미 있음(덮어쓰지 않음): {OUT}")
ign = shutil.ignore_patterns("__pycache__", "sources_local", "logs", "package_files", "*.pyc")
shutil.copytree(SRC_PKG, OUT, ignore=lambda d, names: [n for n in names if n in ("__pycache__", ".venv") or n.endswith(".pyc")
                                                        or (Path(d).resolve() == SRC_PKG and n == "data")])   # 루트 data/(내려받은 자료)만 제외 — product/data(문항 정의)는 포함
for d in ("base10b_general", "base10a_general", "base09_general", "base08_cdss"):
    dst = OUT / "exp" / d
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(EXP / d, dst, ignore=ign)
    for sub in ("outputs/mimic", "outputs/ddxplus"):
        if (dst / sub).exists():
            shutil.rmtree(dst / sub)
    (dst / "sources_local").mkdir(exist_ok=True)
    (dst / "sources_local" / "README.md").write_text("지침 원문 사본은 저작권으로 포함하지 않음. docs/SOURCES_FETCH_B10A.md 방법으로 받아 두면 인용 대조 시험이 실행된다(없으면 건너뜀).\n",
                                                     encoding="utf-8")
# 10A 패키지의 기존 루트 파일 → 10B 판으로 교체
for f in ("run_all_tests.sh", "run_public_eval.sh", "README.md"):
    (OUT / f).unlink(missing_ok=True)
for f in (HERE / "package_files").rglob("*"):
    if f.is_file():
        dst = OUT / f.relative_to(HERE / "package_files")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
for sh in OUT.rglob("*.sh"):
    sh.chmod(0o755)
# 동결: 개발 기록 + 패키지 재동결 + 공통 파일 비교
fz_dev = json.loads((HERE / "outputs" / "freeze_b10b.json").read_text(encoding="utf-8"))
o = OUT / "exp" / "base10b_general" / "outputs"
(o / "freeze_b10b_dev.json").write_text(json.dumps(fz_dev, ensure_ascii=False, indent=1), encoding="utf-8")
(o / "freeze_b10b.json").unlink(missing_ok=True)
leaks = []
for f in OUT.rglob("*"):
    if f.is_file() and f.suffix in (".py", ".yaml", ".json", ".md", ".sh", ".txt", ".csv", ".jsonl"):
        t = f.read_text(encoding="utf-8", errors="ignore")
        if HOME in t or re.search(r"[\w.]+@gmail\.com", t):
            f.write_text(t.replace(HOME, "~"), encoding="utf-8")
            leaks.append(str(f.relative_to(OUT)))
p = subprocess.run([sys.executable, "-I", str(OUT / "exp" / "base10b_general" / "tools" / "freeze_b10b.py")], capture_output=True, text=True)
fz_pkg = json.loads((o / "freeze_b10b.json").read_text(encoding="utf-8"))
common = sorted(set(fz_dev["files"]) & set(fz_pkg["files"]))
diff = [k for k in common if fz_dev["files"][k] != fz_pkg["files"][k]]
cmp_ = {"dev_digest": fz_dev["digest"], "package_digest": fz_pkg["digest"], "n_dev": len(fz_dev["files"]), "n_package": len(fz_pkg["files"]), "n_common": len(common),
        "common_hash_mismatch": diff, "note": "불일치 = 패키지용 경로 수정 파일(개인 경로 → 패키지 상대 경로)만이어야 함"}
(o / "package_freeze_compare.json").write_text(json.dumps(cmp_, ensure_ascii=False, indent=1), encoding="utf-8")
n = sum(1 for _ in OUT.rglob("*") if _.is_file())
print(json.dumps({"files": n, "home_path_replaced_in": leaks, "freeze": p.stdout.strip(), "common": len(common), "common_mismatch": diff, "out": str(OUT)}, ensure_ascii=False))

"""BASE-10A 재현 패키지 생성 — 실제 실행 추적(trace)으로 확인한 의존 파일 전부 + BASE-10A 전체를 새 폴더로 복사(같은 상대 구조 → b0Xpaths 가 그대로 동작).
사용: python -I build_repro_package_b10a.py <추적 JSON> <출력 폴더>
- 개인 절대 경로 제거: b02paths 의 제품·TRACK B 경로 → 패키지 안 product/ (환경변수 MEDMAP_PRODUCT_ROOT 로 바꿀 수 있음)
- 제외: 저작권 지침 원문(sources_local), 로그, 보호 환자·정답·봉인 자료, __pycache__
- 검사: 복사본에 '/home/' 문자열·개인 이메일이 남지 않았는지"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
HOME = str(Path.home())
TRACE, OUT = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
PROD_SRC = Path.home() / "medmap-worktrees" / "cdss-integration" / "integration" / "medmap_integration"

if OUT.exists():
    raise SystemExit(f"출력 폴더가 이미 있음(덮어쓰지 않음): {OUT}")
fs = json.loads(TRACE.read_text(encoding="utf-8"))
deps = sorted({Path(f) for f in fs if f.startswith(str(EXP)) and "__pycache__" not in f and Path(f).is_file() and "base10a_general" not in f})
n = 0
for f in deps:
    dst = OUT / "exp" / f.relative_to(EXP)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, dst)
    n += 1
# 패키지 디렉터리의 __init__.py(추적에서 빠질 수 있음)
for d in {f.parent for f in deps}:
    i = d / "__init__.py"
    if i.is_file() and not (OUT / "exp" / i.relative_to(EXP)).exists():
        shutil.copy2(i, OUT / "exp" / i.relative_to(EXP))
        n += 1
# BASE-10A 전체(원문 사본·로그·캐시 제외, 결과 outputs 포함)
for f in HERE.rglob("*"):
    rel = f.relative_to(HERE)
    if not f.is_file() or rel.parts[0] in ("sources_local", "logs", "package_files") or "__pycache__" in rel.parts:
        continue
    dst = OUT / "exp" / "base10a_general" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, dst)
    n += 1
(OUT / "exp" / "base10a_general" / "sources_local").mkdir(exist_ok=True)
(OUT / "exp" / "base10a_general" / "sources_local" / "README.md").write_text(
    "지침 원문 사본은 저작권으로 포함하지 않음. docs/SOURCES_FETCH_B10A.md 의 방법으로 받아 이 폴더에 두면 인용 대조 시험이 실행된다(없으면 건너뜀).\n", encoding="utf-8")
# TRACK B 검사 결과 계약 모듈(제품 저장소, MedMap 팀 코드) — 읽기 전용 사본
pdst = OUT / "product" / "integration" / "medmap_integration"
pdst.mkdir(parents=True, exist_ok=True)
shutil.copy2(PROD_SRC / "lab_results.py", pdst / "lab_results.py")
(pdst / "mappings").mkdir(exist_ok=True)
for m in ("mm2_symptom_ddxplus.json", "mm2_history_profile_ddxplus.json"):
    if (PROD_SRC / "mappings" / m).is_file():
        shutil.copy2(PROD_SRC / "mappings" / m, pdst / "mappings" / m)
n += 1
# 평가 도구 의존(시험 추적에 안 잡힘): 보호 환자 해시 목록(해시만 — 환자 정보 없음)
(OUT / "exp" / "base07b2_aki_state").mkdir(parents=True, exist_ok=True)
shutil.copy2(EXP / "base07b2_aki_state" / "EXCLUSION_REGISTRY.json", OUT / "exp" / "base07b2_aki_state" / "EXCLUSION_REGISTRY.json")
# 패키지 루트 파일(README·requirements·실행 스크립트)
for f in (HERE / "package_files").rglob("*"):
    if f.is_file():
        dst = OUT / f.relative_to(HERE / "package_files")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
for sh in OUT.rglob("*.sh"):
    sh.chmod(0o755)
# 제품 DDXPlus 49질환 모델 패키지(medmap/)·STEP16B 모델·DDXPlus 문항 정의(공개 자료) — DDXPlus 비교 재현용
PRODUCT = Path.home() / "medmap"
shutil.copytree(PRODUCT / "medmap", OUT / "product" / "medmap", ignore=shutil.ignore_patterns("__pycache__", "intake", "*.wav"))
(OUT / "product" / "exp" / "step16b_next_information_validation").mkdir(parents=True, exist_ok=True)
for m in ("model_k3.pkl", "model_k5.pkl", "model_k10.pkl", "ig_table_step16b_train.npz"):
    shutil.copy2(PRODUCT / "exp" / "step16b_next_information_validation" / m, OUT / "product" / "exp" / "step16b_next_information_validation" / m)
(OUT / "product" / "data" / "ddxplus" / "en").mkdir(parents=True, exist_ok=True)
shutil.copy2(PRODUCT / "data" / "ddxplus" / "en" / "release_evidences.json", OUT / "product" / "data" / "ddxplus" / "en" / "release_evidences.json")
# 경로 수정(개인 절대 경로 → 패키지 상대 경로)
b02 = OUT / "exp" / "base02_integration" / "b02paths.py"
s = b02.read_text(encoding="utf-8")
s = s.replace('PRODUCT_ROOT = Path.home() / "medmap"', 'PRODUCT_ROOT = Path(__import__("os").environ.get("MEDMAP_PRODUCT_ROOT", str(Path(__file__).resolve().parents[2] / "product")))  # [재현 패키지] 원본: Path.home()/"medmap"')
s = s.replace('TRACK_B_MAPPINGS = Path.home() / "medmap-worktrees/cdss-integration/integration/medmap_integration/mappings"',
              'TRACK_B_MAPPINGS = Path(__file__).resolve().parents[2] / "product" / "integration" / "medmap_integration" / "mappings"  # [재현 패키지] 원본: ~/medmap-worktrees/cdss-integration/...')
b02.write_text(s, encoding="utf-8")
leaks = []
for f in OUT.rglob("*"):
    if f.is_file() and f.suffix in (".py", ".yaml", ".json", ".md", ".sh", ".txt", ".csv", ".jsonl"):
        t = f.read_text(encoding="utf-8", errors="ignore")
        if HOME in t or re.search(r"[\w.]+@gmail\.com", t):
            t2 = t.replace(HOME, "~")
            f.write_text(t2, encoding="utf-8")
            leaks.append(str(f.relative_to(OUT)))
print(json.dumps({"files": n, "home_path_replaced_in": len(leaks), "out": str(OUT)}, ensure_ascii=False))

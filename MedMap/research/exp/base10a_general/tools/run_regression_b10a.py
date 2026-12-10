"""BASE-10A 회귀 시험 묶음(결과 = outputs/regression_b10a.json — 이전 결과 파일 덮어쓰지 않음)."""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
PROD = Path.home() / "medmap-worktrees" / "cdss-integration"
PY = str(Path.home() / "ai_env" / "bin" / "python")
U = [PY, "-I", "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p"]
SUITES = [
    ("BASE-10A 시험(결함 9건·12질환 사례·지원 수준 + BASE-09 시험 이식)", U + ["test_b*.py"], HERE, {}),
    ("BASE-10A 변이 시험(7종)", [PY, "-I", "-B", "-W", "ignore", "tools/mutation_b09.py"], HERE, {}),
    ("BASE-09 원본 시험(보존 폴더)", U + ["test_b09.py"], EXP / "base09_general", {}),
    ("TRACK A base08 서비스·D2", U + ["test_*_b08.py"], EXP / "base08_cdss", {}),
    ("TRACK A base07b2 격리·누출", U + ["test_b07b2_aki.py"], EXP / "base07b2_aki_state", {}),
    ("TRACK A base07b 결함 수정", U + ["test_fixes_b07b.py"], EXP / "base07b_public_eval", {}),
    ("TRACK A base07b2 실데이터 실행기 안전 시험", U + ["test_b07b2.py"], EXP / "base07b2_fix_eval", {}),
    ("TRACK A base06 기존", U + ["test_base06.py"], EXP / "base06_info_select", {}),
    ("제품 백엔드 기존 tests/", [PY, "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests"], PROD, {}),
    ("제품 통합 integration/tests(CDSS 10 포함 — 엔진 BASE-10A)", [PY, "-B", "-W", "ignore", "-c", "import sys;sys.path[:0]=['integration','integration/tests','.'];import unittest;r=unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('integration/tests',top_level_dir='integration/tests'));sys.exit(0 if r.wasSuccessful() else 1)"], PROD, {"MEDMAP_RESEARCH_CDSS": "1"}),
    ("제품 웹 vitest", ["npx", "vitest", "run"], PROD / "medmap-web", {}),
]
out = []
for name, cmd, cwd, env in SUITES:
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=3000, env={**os.environ, **env})
    txt = p.stdout + p.stderr
    m = re.findall(r"Ran (\d+) tests?", txt)
    v = re.findall(r"Tests\s+(\d+) passed(?: \((\d+)\))?", txt)
    k = re.findall(r"killed (\d+) / (\d+)", txt)
    out.append({"suite": name, "returncode": p.returncode, "ran": int(m[-1]) if m else (int(v[-1][0]) if v else (f"{k[-1][0]}/{k[-1][1]} killed" if k else None)),
                "passed_all": p.returncode == 0, "skipped": (re.findall(r"skipped=(\d+)", txt) or [None])[-1], "tail": txt.strip().splitlines()[-3:]})
    print(json.dumps(out[-1], ensure_ascii=False))
(HERE / "outputs" / "regression_b10a.json").write_text(json.dumps({"ran_at": datetime.now(timezone.utc).isoformat(), "suites": out}, ensure_ascii=False, indent=1), encoding="utf-8")

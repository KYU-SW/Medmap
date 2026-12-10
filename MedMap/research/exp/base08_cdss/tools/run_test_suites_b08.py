"""BASE-08 시험 묶음 실행·결과 기록(보고서 숫자 출처). 실행: ~/ai_env/bin/python -I -B tools/run_test_suites_b08.py"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
PROD = Path.home() / "medmap-worktrees" / "cdss-integration"
PY = sys.executable
SUITES = [
    ("TRACK A base08 서비스·D2", [PY, "-I", "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*_b08.py"], HERE, {}),
    ("TRACK A base07b2 격리·누출(20)", [PY, "-I", "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", "test_b07b2_aki.py"], EXP / "base07b2_aki_state", {}),
    ("TRACK A base07b 결함 수정", [PY, "-I", "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", "test_fixes_b07b.py"], EXP / "base07b_public_eval", {}),
    ("TRACK A base06 기존", [PY, "-I", "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", "test_base06.py"], EXP / "base06_info_select", {}),
    ("제품 백엔드 기존 tests/", [PY, "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests"], PROD, {}),
    ("제품 통합 integration/tests(기존 71 + CDSS 7)", [PY, "-B", "-W", "ignore", "-c", "import sys;sys.path[:0]=['integration','integration/tests','.'];import unittest;r=unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('integration/tests',top_level_dir='integration/tests'));sys.exit(0 if r.wasSuccessful() else 1)"], PROD, {"MEDMAP_RESEARCH_CDSS": "1"}),
    ("제품 웹 vitest", ["npx", "vitest", "run"], PROD / "medmap-web", {}),
]
out = []
for name, cmd, cwd, env in SUITES:
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=3000, env={**os.environ, **env})
    txt = p.stdout + p.stderr
    m = re.findall(r"Ran (\d+) tests", txt)
    v = re.findall(r"Tests\s+(\d+) passed \((\d+)\)", txt)
    out.append({"suite": name, "returncode": p.returncode, "ran": int(m[-1]) if m else (int(v[-1][1]) if v else None),
                "passed_all": p.returncode == 0, "skipped": (re.findall(r"skipped=(\d+)", txt) or [None])[-1]})
    print(out[-1])
(HERE / "outputs" / "tests_summary_b08.json").write_text(json.dumps({"ran_at": datetime.now(timezone.utc).isoformat(), "suites": out}, ensure_ascii=False, indent=1))

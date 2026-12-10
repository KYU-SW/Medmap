#!/bin/bash
# 개발 폴더 전체 시험(패키지의 run_all_tests.sh 와 같은 순서). 실패 → 0 이 아닌 종료 코드.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-$HOME/ai_env/bin/python}
$PY -I -B -W ignore tools/capability_b10b.py | tail -n 3   # 지원 수준 파일(capability_b10b.json)을 먼저 만든다 — 시험이 이 파일을 읽음
$PY -I -B -W ignore -m unittest discover -s tests -p "test_b*.py" -v 2>&1 | tail -n 40
$PY -I -B -W ignore tools/mutation_b09.py | tail -n 12
echo "ALL_TESTS_PASSED"

#!/bin/bash
# 전체 시험(패키지 루트에서 실행). 실패하면 0 이 아닌 종료 코드.
set -e
cd "$(dirname "$0")/exp/base10a_general"
PY=${PYTHON:-python}
$PY -I -B -W ignore -m unittest discover -s tests -p "test_b*.py" -v 2>&1 | tail -n 25
$PY -I -B -W ignore tools/mutation_b09.py | tail -n 3
$PY -I -B -W ignore tools/capability_b10a.py | tail -n 2

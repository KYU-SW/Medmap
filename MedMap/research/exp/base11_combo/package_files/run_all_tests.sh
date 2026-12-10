#!/bin/bash
# 전체 시험(패키지 루트에서). BASE-10B 기준선 시험(동결 기준선 무변경 확인) + BASE-11 시험. 하나라도 실패 → 0 이 아닌 종료 코드.
set -euo pipefail
R="$(cd "$(dirname "$0")" && pwd)"
PY=${PYTHON:-python}
cd "$R/exp/base10b_general"
$PY -I -B -W ignore tools/capability_b10b.py | tail -n 2
$PY -I -B -W ignore -m unittest discover -s tests -p "test_b*.py" 2>&1 | tail -n 4
cd "$R/exp/base11_combo"
$PY -I -B -W ignore -m unittest discover -s tests -p "test_b11.py" -v 2>&1 | tail -n 20
echo "ALL_TESTS_PASSED"

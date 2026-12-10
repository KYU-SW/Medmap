#!/bin/bash
# 전체 시험(패키지 루트에서 실행). 시험·변이·지원 수준 중 하나라도 실패하면 0 이 아닌 종료 코드(pipefail — 출력 줄이기용 tail 이 실패를 가리지 않음).
set -euo pipefail
cd "$(dirname "$0")/exp/base10b_general"
PY=${PYTHON:-python}
$PY -I -B -W ignore tools/capability_b10b.py | tail -n 3   # 지원 수준 파일(capability_b10b.json)을 먼저 만든다 — 시험이 이 파일을 읽음
$PY -I -B -W ignore -m unittest discover -s tests -p "test_b*.py" -v 2>&1 | tail -n 30
$PY -I -B -W ignore tools/mutation_b09.py | tail -n 4
echo "ALL_TESTS_PASSED"

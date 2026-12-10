#!/bin/bash
# BASE-17: DiagAgent-7B 단계별 실행 큐(GPU 1개 순차). 재실행 시 이미 끝난 (사례, 단계)는 건너뜀(이어하기).
set -uo pipefail
cd "$(dirname "$0")/.."
PY="$HOME/medmap_b17_external/venv_diagagent/bin/python -I tools/diagagent_adapter.py"
O=outputs/diagagent
$PY EXAM EVAL $O 100000 4
$PY FINAL EVAL $O 100000 4
$PY REVIEW_B EVAL $O 100000 4
$PY FINAL_OFFICIAL_ASIS EVAL $O 100 4
$PY EXAM DEV $O 100000 4
$PY FINAL DEV $O 100000 4
echo QUEUE_DONE

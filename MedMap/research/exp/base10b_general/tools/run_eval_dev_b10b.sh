#!/bin/bash
# 개발 환경 공개 평가 전체(패키지 run_public_eval.sh 와 같은 순서). RUN 폴더 새로 만듦.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-$HOME/ai_env/bin/python}
RUN="$1"
$PY -I tools/freeze_b10b.py --check
for M in FLAT FLAT0 M10A M10B M09 M08; do
  $PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method $M | tail -n 2
done
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py score --run "$RUN"
$PY -I -B -W ignore tools/fn_cause_b10b.py --run "$RUN"
$PY -I -B -W ignore tools/eval_ddxplus_b10b.py --run "$RUN" | tail -n 8
$PY -I -B -W ignore tools/make_tables_b10b.py --run "$RUN" > /dev/null
echo "EVAL_DONE $RUN"

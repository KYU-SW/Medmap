#!/bin/bash
# BASE-11 과제 1(MIMIC Demo) 전체: 동결 대조 → 입력 → 예측 3프로세스(정답 차단) → 채점
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-$HOME/ai_env/bin/python}
RUN="$1"
$PY -I tools/freeze_b11.py --check > /dev/null
$PY -I -B -W ignore tools/eval_mimic_combo_b11.py inputs --run "$RUN"
for M in FLAT M10A B11; do $PY -I -B -W ignore tools/eval_mimic_combo_b11.py predict --run "$RUN" --method $M | tail -n 1; done
$PY -I -B -W ignore tools/eval_mimic_combo_b11.py score --run "$RUN"
echo "MIMIC_B11_DONE $RUN"

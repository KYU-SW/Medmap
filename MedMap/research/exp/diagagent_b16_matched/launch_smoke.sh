#!/usr/bin/env bash
# Approved DEV10 smoke only. Existing shared resource wrapper protects other jobs.
set -euo pipefail
TASK_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
PYTHON_BIN=~/medmap_b17_external/venv_diagagent/bin/python
RUN_TAG="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$TASK_DIR/logs"
exec ~/scripts/wait_for_resources.sh \
  --max-ram 55 --ram-guard 85 --timeout 1800 \
  --log "$TASK_DIR/logs/wait_${RUN_TAG}.log" \
  --job-log "$TASK_DIR/logs/run_${RUN_TAG}.log" \
  -- env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  NUMEXPR_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 \
  TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  nice -n 10 "$PYTHON_BIN" -B "$TASK_DIR/smoke_replay.py" --run-gpu

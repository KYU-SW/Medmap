#!/usr/bin/env bash
# Same approved DEV10, native diagnosis output; preserve the numeric smoke.
set -euo pipefail
TASK_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
RUN_TAG="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$TASK_DIR/logs"
exec ~/scripts/wait_for_resources.sh \
  --max-ram 55 --ram-guard 85 --timeout 1800 \
  --log "$TASK_DIR/logs/native_wait_${RUN_TAG}.log" \
  --job-log "$TASK_DIR/logs/native_run_${RUN_TAG}.log" \
  -- env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  NUMEXPR_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 \
  TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
  nice -n 10 ~/medmap_b17_external/venv_diagagent/bin/python \
  -B "$TASK_DIR/native_smoke.py" --run-gpu

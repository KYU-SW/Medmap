#!/bin/bash
# 79회차 순차 실행(메모리 경합 방지): eICU 연결 → 평가 연결(계층·범위표·DiagBench DEV 3묶음) → 제거 실험
cd ~/medmap-worktrees/main-ai/exp/base19_eval
bash tools/run_eicu_chain.sh; echo "eicu_chain rc=$? $(date +%T)"
bash tools/run_79_eval_chain.sh; echo "eval_chain rc=$? $(date +%T)"
B19_VARIANTS=ablate B19_DEV_ONLY=1 B19_OUT=s8_ablate_dev ~/ai_env/bin/python tools/s8_diagbench.py 0 4 > logs/s8_ablate_dev.log 2>&1; echo "ablate rc=$? $(date +%T)"
exit 0

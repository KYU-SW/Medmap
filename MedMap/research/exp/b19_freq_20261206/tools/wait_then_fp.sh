#!/bin/bash
# 빈도 실험 연결(chainQ) 종료 확인 후에만 시작 — 동시 실행 금지. chainQ 실패 시 시작하지 않음.
cd ~/medmap-worktrees/main-ai/exp/b19_freq_20261206
until [ -e logs/chainQ.done ]; do sleep 20; done
grep -q "^rc=0 " logs/chainQ.done || { echo "chainQ 실패 — 시작 안 함"; exit 5; }
FIX="B19FR_DETERM=1 B19FR_GENERIC_SEED_EXCLUDE=1 B19FR_CC_ONLY_CHIEF=1"
exec tools/run_chain_fp.sh P1_fp "B19FR_SET=fp_main $FIX" P2_hpo "B19FR_SET=fp_main $FIX B19FP_KB_ONLY_HPO=1"

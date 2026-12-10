#!/bin/bash
cd ~/medmap-worktrees/main-ai/exp/b19_freq_20261206
until [ -e logs/chainB2.done ]; do sleep 20; done
grep -q "^rc=0 " logs/chainB2.done || { echo "chainB2 실패 — 시작 안 함"; exit 5; }
FIX="B19FR_DETERM=1 B19FR_GENERIC_SEED_EXCLUDE=1 B19FR_CC_ONLY_CHIEF=1"
exec tools/run_chain_alldoc.sh N1_nodoc "B19FR_SET=final_only $FIX B19FR_NO_DOCTOR=1"

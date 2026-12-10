#!/bin/bash
# 사용: chain.sh <이름접두> <N> <코호트...> — safe_run 으로 순차 실행, 단계 rc 확인
cd ~/medmap-worktrees/main-ai/exp/verify_core_v03_20261206
P=$1; N=$2; shift 2
for K in "$@"; do
  echo "[$(date +%T)] START $K"
  ~/ai_env/bin/python ../base19_eval/tools/safe_run.py v03_${P}_${K} -- ~/ai_env/bin/python -I tools/real/run_mimic.py $K $N ${P}_${K}; rc=$?
  echo "[$(date +%T)] END $K rc=$rc"
  [ $rc -ne 0 ] && { echo CHAIN_FAIL $K; exit $rc; }
done
echo CHAIN_OK

#!/bin/bash
# 사용: launch_safe.sh <이름> <감시GB> <스크립트> [인자] — safe_run 으로 백그라운드 실행 + 정확한 PID 에 job_guard 연결(ps grep 오인 방지)
cd ~/medmap-worktrees/main-ai/exp/base19_eval
N=$1; GB=$2; shift 2
setsid ~/ai_env/bin/python tools/safe_run.py "$N" -- ~/ai_env/bin/python "$@" > "logs/${N}_console.txt" 2>&1 &
P=$!
setsid ~/ai_env/bin/python ../base18_eval/tools/job_guard.py $P $GB 92 5 "logs/${N}_guard.log" > /dev/null 2>&1 &
echo "launched $N pid=$P"

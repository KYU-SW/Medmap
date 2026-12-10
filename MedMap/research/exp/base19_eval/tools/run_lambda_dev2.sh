#!/bin/bash
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/s7_graph.done ] && grep -q "rc=" logs/s3_cclik_console.txt 2>/dev/null; do sleep 20; done
B19_LAMBDA_GRID=1 B19_DEV_ONLY=1 B19_OUT=s8_lambda_dev ~/scripts/run_with_done_marker.sh logs/lam.done logs/lam.log -- ~/ai_env/bin/python tools/s8_diagbench.py 0 5 &
sleep 5; P=$(grep -o 'pid=[0-9]*' logs/lam.done.started | cut -d= -f2)
~/ai_env/bin/python ../base18_eval/tools/job_guard.py $P 14 92 10 logs/lam_guard.log &
wait %1

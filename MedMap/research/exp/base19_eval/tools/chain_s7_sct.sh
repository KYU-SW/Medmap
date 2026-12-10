#!/bin/bash
# s8 완료 후 s7(그래프) → s8b(ER-REASON SCT) 순차 실행. 각 단계 완료 파일 + 작업 메모리 감시.
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/s8_db.done ]; do sleep 20; done
grep -q "rc=0" logs/s8_db.done || { echo "s8 failed — chain stop"; exit 1; }
~/scripts/run_with_done_marker.sh logs/s7_graph.done logs/s7_graph.log -- ~/ai_env/bin/python tools/s7_graph_eval.py 5 &
sleep 5; P=$(grep -o 'pid=[0-9]*' logs/s7_graph.done.started | cut -d= -f2)
~/ai_env/bin/python ../base18_eval/tools/job_guard.py $P 14 92 10 logs/s7_graph_guard.log &
wait %1
~/scripts/run_with_done_marker.sh logs/s8_sct.done logs/s8_sct.log -- ~/ai_env/bin/python tools/s8_erreason_sct.py &
sleep 5; P=$(grep -o 'pid=[0-9]*' logs/s8_sct.done.started | cut -d= -f2)
~/ai_env/bin/python ../base18_eval/tools/job_guard.py $P 6 92 10 logs/s8_sct_guard.log &
wait %3
echo chain_done

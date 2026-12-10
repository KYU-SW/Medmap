#!/bin/bash
# 감시: 실행 묶음 실패(rc≠0) 즉시 · 실행 로그 10분 무변화(정체) · 전체 완료(chainN1.done rc=0) 중 하나가 되면 종료하며 상태 출력
cd ~/medmap-worktrees/main-ai/exp/b19_freq_20261206/logs
while true; do
  for d in chainAllB.done chainB2.done chainN1.done; do
    if [ -e $d ] && ! grep -q "^rc=0 " $d; then echo "FAIL $d: $(cat $d)"; tail -3 chainAllB.log chainB2.log chainN1.log 2>/dev/null; exit 1; fi
  done
  if [ -e chainN1.done ]; then echo "ALL_DONE $(cat chainN1.done)"; exit 0; fi
  newest=$(ls -t Q1b_fqmain.log Q2b_fqshrink.log P1_fp.log P2_hpo.log B2_alldoc.log N1_nodoc.log 2>/dev/null | head -1)
  age=$(( $(date +%s) - $(stat -c %Y "$newest") ))
  if [ $age -gt 600 ]; then echo "STALL: $newest 마지막 갱신 ${age}초 전"; tail -2 "$newest"; ps -eo pid,etime,cmd | grep -E "s8_f" | grep -v grep | head -3; exit 2; fi
  sleep 60
done

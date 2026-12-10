#!/bin/bash
# 사용: run_chain.sh <이름1> "<환경변수들1>" [<이름2> "<환경변수들2>" ...] — 순차 실행, 각 단계 rc 확인, 실패 시 즉시 중단(비0 종료)
set -u
cd ~/medmap-worktrees/main-ai/exp/b19_final_repair_20261206
DBS="$HOME/medmap_ext_data/cache/b19_kb/kb.sqlite $HOME/medmap_ext_data/cache/b19_stats/prior.sqlite $HOME/medmap_ext_data/cache/b19_stats/labcorr.sqlite"
while [ $# -ge 2 ]; do
  N=$1; ENVS=$2; shift 2
  echo "[$(date +%T)] START $N env=$ENVS db_mtime=$(stat -c %Y $DBS | tr '\n' ,)"
  env $ENVS B19FR_OUT=$N ~/ai_env/bin/python -I tools/s8_fr.py 4 > logs/$N.log 2>&1; rc=$?
  echo "[$(date +%T)] END $N rc=$rc db_mtime=$(stat -c %Y $DBS | tr '\n' ,) $(tail -1 logs/$N.log)"
  if [ $rc -ne 0 ]; then echo "CHAIN_FAIL at $N rc=$rc"; exit $rc; fi
done
echo CHAIN_OK
exit 0

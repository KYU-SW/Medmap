#!/bin/bash
# 79회차 A 자체 통계 연결 실행(순차 — prior.sqlite 동시 쓰기 방지): MIMIC 전체 검사(τ 4종) → MC-MED 전체 검사(τ 3종) → 주호소 5분할 → k DEV 선택
cd ~/medmap-worktrees/main-ai/exp/base19_eval
PY=~/ai_env/bin/python
for step in "s3_lablik_v3_mcmed ../base19_engine/stats/build_lablik_v3.py mcmed" "s3_lablik_v3_mimic ../base19_engine/stats/build_lablik_v3.py mimic" \
            "s3_cclik_fold ../base19_engine/stats/build_cclik_fold.py" "s3_k_select ../base19_engine/stats/k_select_dev.py" "a_lab_compare tools/a_lab_version_compare.py"; do
  set -- $step; N=$1; shift
  $PY tools/safe_run.py "$N" -- $PY "$@" > "logs/${N}_console.txt" 2>&1
  rc=$?; echo "$N rc=$rc $(date +%T)"
  [ $rc -ne 0 ] && exit $rc
done
exit 0

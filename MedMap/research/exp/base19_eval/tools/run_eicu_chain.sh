#!/bin/bash
# eICU A/B/C 순차: 검사·활력 통계 → 구간·k DEV 선택 → KDIGO 지침 상태
cd ~/medmap-worktrees/main-ai/exp/base19_eval
PY=~/ai_env/bin/python
for step in "s3_eicu_lab ../base19_engine/stats/build_eicu_lab.py" "s3_eicu_binsel ../base19_engine/stats/eicu_bin_select.py" "s3_eicu_guide ../base19_engine/stats/build_eicu_guideline.py"; do
  set -- $step; N=$1; shift
  $PY tools/safe_run.py "$N" -- $PY "$@" > "logs/${N}_console.txt" 2>&1
  rc=$?; echo "$N rc=$rc $(date +%T)"
  if [ $rc -ne 0 ]; then exit $rc; fi
done
exit 0

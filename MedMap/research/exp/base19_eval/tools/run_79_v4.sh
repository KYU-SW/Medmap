#!/bin/bash
# 79회차 3차 지시 4항: 검사 통계 v4(부등호 가능 범위 전체 판정) — 요인 분리 실행 뒤 순차. 새 표 lab_lik4(기존 표 무변경)
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/factor79.done ]; do sleep 30; done
PY=~/ai_env/bin/python
# v4 = 관측 최솟값 하한(보존용), v5 = 근거 확인된 하한만(4차 지시 1항, 최종 후보)
for step in "s3_lablik_v4_mcmed ../base19_engine/stats/build_lablik_v4.py mcmed" "s3_lablik_v4_mimic ../base19_engine/stats/build_lablik_v4.py mimic" "s3_lablik_v5_mcmed ../base19_engine/stats/build_lablik_v5.py mcmed" "s3_lablik_v5_mimic ../base19_engine/stats/build_lablik_v5.py mimic"; do
  set -- $step; N=$1; shift
  $PY tools/safe_run.py "$N" -- $PY "$@" > "logs/${N}_console.txt" 2>&1; rc=$?; echo "$N rc=$rc $(date +%T)"
  if [ $rc -ne 0 ]; then exit $rc; fi
done
$PY tools/safe_run.py s3_micro_lik -- $PY ../base19_engine/stats/build_micro_lik.py > logs/s3_micro_lik_console.txt 2>&1; echo "micro rc=$? $(date +%T)"
# S_C(증상 기록 통계) — 병렬 실행 시 메모리 감시 종료(15:34) → 순차로 이동. k 선택에 S_C 포함
$PY tools/safe_run.py s3_sclik -- $PY ../base19_engine/stats/build_sclik.py > logs/s3_sclik_console.txt 2>&1; echo "sclik rc=$? $(date +%T)"
B19_LAB_TABLE=lab_lik5 B19_KSEL_OUT=../base19_engine/stats/k_selected_dev_v5.json $PY tools/safe_run.py s3_k_select_v5 -- $PY ../base19_engine/stats/k_select_dev.py > logs/s3_k_select_v5_console.txt 2>&1; echo "kselect_v5 rc=$? $(date +%T)"
exit 0

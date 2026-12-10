#!/bin/bash
# 79회차 3차 지시 5항: eICU v2(다른 단위 별도·첫 값 보호 저장) → 학습 분할 경계 구간 선택. v4 통계 뒤 순차(메모리)
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/v479.done ]; do sleep 30; done
PY=~/ai_env/bin/python
$PY tools/safe_run.py s3_eicu_lab_v2 -- $PY ../base19_engine/stats/build_eicu_lab_v2.py > logs/s3_eicu_lab_v2_console.txt 2>&1; rc=$?; echo "eicu_v2 rc=$rc $(date +%T)"
[ $rc -ne 0 ] && exit $rc
$PY tools/safe_run.py s3_eicu_binsel_cv -- $PY ../base19_engine/stats/eicu_bin_select_cv.py > logs/s3_eicu_binsel_cv_console.txt 2>&1; echo "binsel_cv rc=$? $(date +%T)"
exit 0

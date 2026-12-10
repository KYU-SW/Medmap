#!/bin/bash
# 79회차: k 선택 v5(+S_C, 묶음 처리) → eICU v2·구간 선택 → 내부 모듈 제거 3회 (순차, 메모리 경합 방지)
cd ~/medmap-worktrees/main-ai/exp/base19_eval
PY=~/ai_env/bin/python
B19_LAB_TABLE=lab_lik5 B19_KSEL_OUT=../base19_engine/stats/k_selected_dev_v5.json $PY tools/safe_run.py s3_k_select_v5 -- $PY ../base19_engine/stats/k_select_dev.py > logs/s3_k_select_v5_console.txt 2>&1; rc=$?; echo "kselect_v5 rc=$rc $(date +%T)"
[ $rc -ne 0 ] && exit $rc
$PY tools/safe_run.py s3_eicu_lab_v2 -- $PY ../base19_engine/stats/build_eicu_lab_v2.py > logs/s3_eicu_lab_v2_console.txt 2>&1; echo "eicu_v2 rc=$? $(date +%T)"
$PY tools/safe_run.py s3_eicu_binsel_cv -- $PY ../base19_engine/stats/eicu_bin_select_cv.py > logs/s3_eicu_binsel_cv_console.txt 2>&1; echo "binsel_cv rc=$? $(date +%T)"
export B19_QUAL=1 B19_SC=1 B19_DOCLINK=prefer_kb2 B19_LAB_VERSION=v5 B19_KSEL=$HOME/medmap-worktrees/main-ai/exp/base19_engine/stats/k_selected_dev_v5.json
B19_VARIANTS=L0only B19_DEV_ONLY=1 B19_OUT=s8_modabl_base $PY tools/s8_diagbench.py 0 4 > logs/s8_modabl_base.log 2>&1; echo "base rc=$? $(date +%T)"
B19_ABLATE_MODULES=04B B19_VARIANTS=L0only B19_DEV_ONLY=1 B19_OUT=s8_modabl_no04b $PY tools/s8_diagbench.py 0 4 > logs/s8_modabl_no04b.log 2>&1; echo "no04b rc=$? $(date +%T)"
B19_EF_METHOD=04B-B6s B19_VARIANTS=L0only B19_DEV_ONLY=1 B19_OUT=s8_modabl_b6s $PY tools/s8_diagbench.py 0 4 > logs/s8_modabl_b6s.log 2>&1; echo "b6s rc=$? $(date +%T)"
exit 0

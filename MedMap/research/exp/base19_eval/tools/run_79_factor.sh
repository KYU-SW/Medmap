#!/bin/bash
# 79회차 원인 분리(2차 지시 2항): 이전 실행 대비 바뀐 요소를 하나씩 되돌린 DEV 실행(같은 535 사례·같은 채점) — 기존 코드·결과 무변경, 환경 설정만
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/rest79.done ]; do sleep 30; done
PY=~/ai_env/bin/python
B19_VARIANTS=factor B19_DEV_ONLY=1 B19_OUT=s8_factor_R0_cur $PY tools/s8_diagbench.py 0 4 > logs/s8_factor_R0.log 2>&1; echo "R0 rc=$? $(date +%T)"
B19_VARIANTS=factor B19_DEV_ONLY=1 B19_OUT=s8_factor_R1_labv1 B19_LAB_VERSION=v1 $PY tools/s8_diagbench.py 0 4 > logs/s8_factor_R1.log 2>&1; echo "R1 rc=$? $(date +%T)"
B19_VARIANTS=factor B19_DEV_ONLY=1 B19_OUT=s8_factor_R2_cck10 B19_CC_K=10 $PY tools/s8_diagbench.py 0 4 > logs/s8_factor_R2.log 2>&1; echo "R2 rc=$? $(date +%T)"
B19_VARIANTS=factor B19_DEV_ONLY=1 B19_OUT=s8_factor_R3_labv1_cck10 B19_LAB_VERSION=v1 B19_CC_K=10 $PY tools/s8_diagbench.py 0 4 > logs/s8_factor_R3.log 2>&1; echo "R3 rc=$? $(date +%T)"
exit 0

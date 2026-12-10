#!/usr/bin/env bash
# 봉인 TEST 준비 연쇄 — 단계 실패 시 멈춤. 각 단계 로그는 logs/sealed_<단계>.log
set -euo pipefail
cd "$(dirname "$0")/.."
PY=~/ai_env/bin/python
for s in cohort extract feat extra; do
  echo "STEP $s $(date +%T)"
  $PY -I tools/sealed_prepare90.py $s > logs/sealed_$s.log 2>&1
  tail -n 2 logs/sealed_$s.log
done
echo "STEP medmap $(date +%T)"
for k in 0 1 2; do $PY -I tools/sealed_prepare90.py medmap $k 3 > logs/sealed_medmap_$k.log 2>&1 & done
wait
for k in 0 1 2; do tail -n 1 logs/sealed_medmap_$k.log; done
echo "CHAIN_OK $(date +%T)"

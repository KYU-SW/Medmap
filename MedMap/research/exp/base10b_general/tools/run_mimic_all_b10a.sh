#!/bin/bash
# MIMIC 데모 예측(4방법) → 채점. 예측은 서로 다른 프로세스(같은 모듈 이름 충돌 방지).
set -e
cd "$(dirname "$0")/.."
PY=~/ai_env/bin/python
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py predict --method G --service-dir .
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py predict --method B --service-dir ../base09_general
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py predict --method A --service-dir ../base08_cdss
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py predict --method C
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py score

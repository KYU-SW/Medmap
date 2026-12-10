#!/bin/bash
# BASE-16: 다운로드 완료(파일명 확정)를 기다렸다가 해시 대조 → 분석 실행. 대상: $1 = eicu_lab | mimic3_notes
set -uo pipefail
cd "$(dirname "$0")/.."
DL=<WINDOWS_HOME>/Downloads
PY="$HOME/ai_env/bin/python -I"
if [ "$1" = eicu_lab ]; then
  until [ -e "$DL/lab.csv.gz" ]; do sleep 60; done; sleep 30
  $PY tools/e0_eicu_stage.py "$DL/SHA256SUMS (1).txt"
  grep -q '"lab.csv.gz": {[^}]*SHA_OK' outputs/e0/eicu_stage.json || python3 -c "import json,sys;d=json.load(open('outputs/e0/eicu_stage.json'));sys.exit(0 if d['lab.csv.gz'].get('sha_ok') else 1)" || { echo LAB_SHA_FAIL; exit 3; }
  $PY ../base17_eval/tools/e2_eicu_lab_v2.py
elif [ "$1" = mimic3_notes ]; then
  until [ -e "$DL/NOTEEVENTS.csv.gz" ]; do sleep 60; done; sleep 30
  $PY tools/e0_mimic3_stage.py "$DL/SHA256SUMS (2).txt" NOTEEVENTS.csv.gz
  python3 -c "import json,sys;d=json.load(open('outputs/e0/mimic3_stage.json'));sys.exit(0 if d['NOTEEVENTS.csv.gz']['status']=='SHA_OK' else 1)" || { echo NOTE_SHA_FAIL; exit 3; }
  $PY tools/e3_mimic3_notes.py
fi

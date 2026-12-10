#!/bin/bash
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
export MIMIC_DEMO_HOSP="${MIMIC_DEMO_HOSP:-$ROOT/data/mimic_demo_hosp}"
export MEDMAP_PRODUCT_ROOT="${MEDMAP_PRODUCT_ROOT:-$ROOT/product}"
cd "$ROOT/exp/base10a_general"
PY=${PYTHON:-python}
$PY -I tools/freeze_b10a.py
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py predict --method G --service-dir .
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py predict --method C
$PY -I -B -W ignore tools/eval_mimic_demo_b10a.py score

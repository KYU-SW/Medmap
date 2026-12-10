#!/bin/bash
# 공개 평가 전체 재생성(원본 입력 → 모든 비교 방법 예측 → 동결 대조 → 채점 → 원인 분해 → 성능표). 기존 예측·결과 파일을 쓰지 않는다(새 RUN 폴더).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
export MIMIC_DEMO_HOSP="${MIMIC_DEMO_HOSP:-$ROOT/data/mimic_demo_hosp}"
export MIMIC_DEMO_EXTRA="${MIMIC_DEMO_EXTRA:-$ROOT/data/mimic_demo_hosp_extra}"
export MEDMAP_PRODUCT_ROOT="${MEDMAP_PRODUCT_ROOT:-$ROOT/product}"
cd "$ROOT/exp/base10b_general"
PY=${PYTHON:-python}
RUN="${RUN:-public_$(date -u +%Y%m%dT%H%M%SZ)}"
$PY -I tools/freeze_b10b.py --check
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method FLAT
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method FLAT0
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method M10A
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method M10B
if [ -f ../base09_general/sources_local/GOLD2026_pocket.txt ]; then     # BASE-09(보존 코드)는 지침 원문 사본이 있어야 실행됨 — 없으면 참고 방법 M09 건너뜀
  $PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method M09
else
  echo "M09(참고) 건너뜀 — base09_general/sources_local 원문 사본 없음"
fi
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py predict --run "$RUN" --method M08
$PY -I -B -W ignore tools/eval_mimic_demo_b10b.py score --run "$RUN"
$PY -I -B -W ignore tools/fn_cause_b10b.py --run "$RUN"
$PY -I -B -W ignore tools/exposure_audit_b10b.py
export DDXPLUS_DIR="${DDXPLUS_DIR:-$MEDMAP_PRODUCT_ROOT/data/ddxplus/en}"
if [ -f "$DDXPLUS_DIR/release_train_patients" ]; then
  $PY -I -B -W ignore tools/eval_ddxplus_b10b.py --run "$RUN"
else
  echo "DDXPlus release_train_patients 없음 — DDXPlus 비교 건너뜀(README 참조)"
fi
$PY -I -B -W ignore tools/make_tables_b10b.py --run "$RUN"
echo "PUBLIC_EVAL_DONE run=$RUN"

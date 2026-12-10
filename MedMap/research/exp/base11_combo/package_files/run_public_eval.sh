#!/bin/bash
# BASE-11 공개 평가 재생성(원본 입력부터, 기존 예측 파일 미사용 — 새 RUN 폴더).
#  과제 1 MIMIC Demo: 동결 대조 → 입력 → 예측(FLAT·M10A·B11) → 채점
#  과제 2 DDXPlus: MedMap·MODEL_k10 예측 → (BASD 포획 파일이 있으면) 채점 — BASD 확보·학습은 external/fetch_and_train_basd.sh
set -euo pipefail
R="$(cd "$(dirname "$0")" && pwd)"
export MIMIC_DEMO_HOSP="${MIMIC_DEMO_HOSP:-$R/data/mimic_demo_hosp}"
export MEDMAP_PRODUCT_ROOT="${MEDMAP_PRODUCT_ROOT:-$R/product}"
export B11_EXTERNAL="${B11_EXTERNAL:-$R/external/work}"
PY=${PYTHON:-python}
RUN="${RUN:-public_$(date -u +%Y%m%dT%H%M%SZ)}"
cd "$R/exp/base11_combo"
PYTHON=$PY bash tools/run_mimic_b11.sh "$RUN"
$PY -I -B -W ignore tools/run_scenarios_b11.py | tail -n 1
if [ -f "$B11_EXTERNAL/data/compare_sample.csv" ]; then
  $PY -I -B -W ignore tools/eval_ddxplus_b11.py predict --run "$RUN"
  if [ -f "$B11_EXTERNAL/basd_capture_full.npz" ]; then
    $PY -I -B -W ignore tools/eval_ddxplus_b11.py score --run "$RUN" --basd-full "$B11_EXTERNAL/basd_capture_full.npz" --basd-common "$B11_EXTERNAL/basd_capture_common.npz"
  else
    echo "BASD 포획 파일 없음 — DDXPlus 채점 건너뜀(external/fetch_and_train_basd.sh 실행 필요)"
  fi
else
  echo "DDXPlus 비교 표본 없음 — 과제 2 건너뜀(external/fetch_and_train_basd.sh 가 만듦)"
fi
$PY -I -B -W ignore tools/make_tables_b11.py --run "$RUN" $( [ -f "outputs/ddxplus/$RUN/score_ddx_b11.json" ] && echo "--ddx-run $RUN" ) > /dev/null
echo "PUBLIC_EVAL_DONE run=$RUN"

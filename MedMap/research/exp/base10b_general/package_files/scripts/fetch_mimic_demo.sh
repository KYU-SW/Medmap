#!/bin/bash
# MIMIC-IV Clinical Database Demo 2.2(공개, ODbL — https://physionet.org/content/mimic-iv-demo/2.2/) hosp 표 5개 + 투약 표 1개(위음성 원인 분해 '치료 중' 확인용 — 예측 입력 아님).
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)"
D="$R/data/mimic_demo_hosp"; X="$R/data/mimic_demo_hosp_extra"
mkdir -p "$D" "$X"
for f in labevents d_labitems diagnoses_icd admissions patients; do
  curl -sSL --fail -o "$D/$f.csv.gz" "https://physionet.org/files/mimic-iv-demo/2.2/hosp/$f.csv.gz"
done
curl -sSL --fail -o "$X/prescriptions.csv.gz" "https://physionet.org/files/mimic-iv-demo/2.2/hosp/prescriptions.csv.gz"
(cd "$D" && sha256sum -c "$R/scripts/mimic_demo_sha256.txt") || { echo "해시가 BASE-10A/10B 기록과 다름 — 데모 판본 확인 필요"; exit 1; }
(cd "$X" && sha256sum -c "$R/scripts/mimic_demo_extra_sha256.txt") || { echo "투약 표 해시가 기록과 다름"; exit 1; }

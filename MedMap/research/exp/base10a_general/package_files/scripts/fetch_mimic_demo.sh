#!/bin/bash
# MIMIC-IV Clinical Database Demo 2.2(공개, ODbL — https://physionet.org/content/mimic-iv-demo/2.2/) hosp 표 5개.
set -e
D="$(cd "$(dirname "$0")/.." && pwd)/data/mimic_demo_hosp"
mkdir -p "$D" && cd "$D"
for f in labevents d_labitems diagnoses_icd admissions patients; do
  curl -sSL --fail -o "$f.csv.gz" "https://physionet.org/files/mimic-iv-demo/2.2/hosp/$f.csv.gz"
done
sha256sum -c "$(dirname "$0")/mimic_demo_sha256.txt" || echo "해시가 BASE-10A 기록과 다름 — 데모 판본 확인 필요"

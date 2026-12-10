#!/bin/bash
# Windows Downloads → WSL ~/medmap_ext_data 복사(원본 유지). 안전 기준: 시작 전 C: 여유 ≥ 30GB, 각 항목 복사 전 여유 재확인.
set -u
S=<WINDOWS_HOME>/Downloads; T=~/medmap_ext_data
free_gb() { df --output=avail -BG /mnt/c | tail -1 | tr -dc 0-9; }
cp_item() { src="$1"; dst="$2"; [ "$(free_gb)" -lt 30 ] && { echo "STOP low space $(free_gb)G before $src"; exit 2; }
  mkdir -p "$dst"; rsync -a "$src" "$dst/" && echo "OK $src -> $dst"; }
cp_item "$S/mimic_raw/mimiciv_3.1" "$T/mimic4"
cp_item "$S/mimic_raw/mimiciv_3.1_SHA256SUMS.txt" "$T/mimic4"
cp_item "$S/mimic_raw/mimic-iv-note_2.2" "$T/mimic4"
cp_item "$S/mimic_raw/mimic-iv-note_2.2_SHA256SUMS.txt" "$T/mimic4"
cp_item "$S/mimic_raw/mimic-iv-ecg_1.0" "$T/mimic4"
cp_item "$S/mimic-iv-ed-2.2.zip" "$T/mimic4"
cp_item "$S/MIMIC-IV-Ext-PE.csv" "$T/mimic4_ext"
cp_item "$S/mimic-iv-ext-cardiac-disease-1.0.0.zip" "$T/mimic4_ext"
cp_item "$S/mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip" "$T/mimic4_ext"
cp_item "$S/mc-med" "$T"
cp_item "$S/er-reason-1.1.0" "$T"
cp_item "$S/vitalAperiodic.csv.gz" "$T/eicu_download_check"
echo "C free after: $(free_gb)G"

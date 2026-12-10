#!/bin/bash
# 사용자 실행용: Windows 다운로드 폴더의 의료 자료 원본 삭제 → 같은 경로에 WSL 사본 링크(옛 BASE 코드 25개가 이 경로를 읽음).
# 사전 조건(2026-12-04 23:4x 검증 완료): WSL 사본 SHA256 = 공식 목록 30개·원본 대조 14개 일치.
# 각 항목: 사본 존재 + 크기 일치 확인 후에만 삭제. 하나라도 불일치면 그 항목은 건너뜀.
set -u
S=<WINDOWS_HOME>/Downloads; T=$HOME/medmap_ext_data
pair() { # 원본 사본
  o="$1"; c="$2"
  [ -e "$c" ] || { echo "SKIP(사본 없음) $o"; return; }
  [ -L "$o" ] && { echo "SKIP(이미 링크) $o"; return; }
  so=$(du -sb "$o" | cut -f1); sc=$(du -sbL "$c" | cut -f1)
  [ "$so" = "$sc" ] || { echo "SKIP(크기 불일치 $so vs $sc) $o"; return; }
  rm -rf -- "$o" && ln -s "$c" "$o" && echo "OK 삭제+링크 $o -> $c"
}
before=$(df --output=avail -BG /mnt/c | tail -1)
pair "$S/mimic_raw/mimiciv_3.1" "$T/mimic4/mimiciv_3.1"
pair "$S/mimic_raw/mimic-iv-note_2.2" "$T/mimic4/mimic-iv-note_2.2"
pair "$S/mimic_raw/mimic-iv-ecg_1.0" "$T/mimic4/mimic-iv-ecg_1.0"
pair "$S/mimic-iv-ed-2.2.zip" "$T/mimic4/mimic-iv-ed-2.2.zip"
pair "$S/MIMIC-IV-Ext-PE.csv" "$T/mimic4_ext/MIMIC-IV-Ext-PE.csv"
pair "$S/mimic-iv-ext-cardiac-disease-1.0.0.zip" "$T/mimic4_ext/mimic-iv-ext-cardiac-disease-1.0.0.zip"
pair "$S/mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip" "$T/mimic4_ext/mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip"
pair "$S/mc-med" "$T/mc-med"
pair "$S/er-reason-1.1.0" "$T/er-reason-1.1.0"
pair "$S/vitalAperiodic.csv.gz" "$T/eicu_download_check/vitalAperiodic.csv.gz"
echo "C: 여유 $before → $(df --output=avail -BG /mnt/c | tail -1)"

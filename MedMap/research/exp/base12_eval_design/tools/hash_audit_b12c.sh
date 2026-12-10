#!/usr/bin/env bash
# BASE-12C: 다운로드 로그에 SHA 대조 기록이 없는 로컬 파일만 sha256 계산 → 공식 SHA256SUMS 와 대조
set -uo pipefail
R=<WINDOWS_HOME>/Downloads
OUT=$1
: > "$OUT"
check() { # path listkey sumsfile
  local f="$1" key="$2" sums="$3"
  local h; h=$(sha256sum "$f" | cut -d' ' -f1)
  local want=""; [ -n "$sums" ] && want=$(grep -E "  ?$key\$| $key\$" "$sums" | head -1 | cut -d' ' -f1)
  local st=UNLISTED; [ -n "$want" ] && { [ "$h" = "$want" ] && st=SHA_OK || st=SHA_MISMATCH; }
  printf "%s\t%s\t%s\t%s\n" "$st" "$key" "$(stat -c %s "$f")" "$h" >> "$OUT"
}
S31=$R/mimic_raw/mimiciv_3.1_SHA256SUMS.txt
for t in diagnoses_icd d_icd_diagnoses prescriptions pharmacy poe poe_detail emar emar_detail; do
  check "$R/mimic_raw/mimiciv_3.1/hosp/$t.csv.gz" "hosp/$t.csv.gz" "$S31"
done
check "$R/mimic_raw/mimic-iv-note_2.2/note/discharge.csv.gz" "note/discharge.csv.gz" "$R/mimic_raw/mimic-iv-note_2.2_SHA256SUMS.txt"
check "$R/mimic-iv-ed-2.2.zip" "mimic-iv-ed-2.2.zip" ""
check "$R/MIMIC-IV-Ext-PE.csv" "MIMIC-IV-Ext-PE.csv" ""
echo END >> "$OUT"

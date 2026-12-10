#!/bin/bash
T=~/medmap_ext_data; S=<WINDOWS_HOME>/Downloads
chk_official() { base="$1"; sums="$2"; n=0; bad=0
  while read -r h f; do f="${f#\*}"; [ -e "$base/$f" ] || continue; n=$((n+1)); a=$(sha256sum "$base/$f" | cut -d' ' -f1); [ "$a" = "$h" ] || { bad=$((bad+1)); echo "MISMATCH $base/$f"; }; done < "$sums"
  echo "official $base checked=$n mismatch=$bad"; }
chk_official "$T/mimic4/mimiciv_3.1" "$T/mimic4/mimiciv_3.1_SHA256SUMS.txt"
chk_official "$T/mimic4/mimic-iv-note_2.2" "$T/mimic4/mimic-iv-note_2.2_SHA256SUMS.txt"
chk_official "$T/er-reason-1.1.0" "$T/er-reason-1.1.0/SHA256SUMS.txt"
n=0; bad=0
for f in mc-med/visits.csv mc-med/labs.csv mc-med/meds.csv mc-med/orders.csv mc-med/pmh.csv mc-med/rads.csv mc-med/numerics.csv mc-med/split_chrono_train.csv mc-med/split_chrono_val.csv mc-med/split_chrono_test.csv; do
  n=$((n+1)); [ "$(sha256sum "$S/$f" | cut -d' ' -f1)" = "$(sha256sum "$T/$f" | cut -d' ' -f1)" ] || { bad=$((bad+1)); echo "DIFF $f"; }; done
for f in mimic-iv-ed-2.2.zip; do n=$((n+1)); [ "$(sha256sum "$S/$f"|cut -d' ' -f1)" = "$(sha256sum "$T/mimic4/$f"|cut -d' ' -f1)" ] || { bad=$((bad+1)); echo DIFF $f; }; done
for f in MIMIC-IV-Ext-PE.csv mimic-iv-ext-cardiac-disease-1.0.0.zip mimic-iv-ecg-ext-icd-diagnostic-labels-for-mimic-iv-ecg-1.0.1.zip; do n=$((n+1)); [ "$(sha256sum "$S/$f"|cut -d' ' -f1)" = "$(sha256sum "$T/mimic4_ext/$f"|cut -d' ' -f1)" ] || { bad=$((bad+1)); echo DIFF $f; }; done
echo "pairwise checked=$n diff=$bad"

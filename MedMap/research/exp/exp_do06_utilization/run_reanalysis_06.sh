#!/bin/bash
# EXP-DO-06 단계 2 재분석 실행. 출력은 봉인 폴더(700) 안 로그로만(실행기가 /proc/self/fd 로 검증).
#   bash run_audit_06.sh run | status
set -u
cd "$(dirname "$0")"
PY=~/ai_env/bin/python
RUN=${RUN:-RUN_06_REANALYSIS_20261128}
SEALED=~/medmap_exp_do06_sealed
LOG=$SEALED/_run_$RUN.log
PUB=outputs/run06_public_$RUN.json
mkdir -p logs outputs
case "${1:-}" in
run)
  out=$(env -u MEDMAP_UNITTEST_NEVER_REALDATA $PY -I governance_06.py --check "$RUN"); echo "$out"
  case "$out" in GATE_PASS*) ;; *) echo "관문 미통과 — 데이터 접근 없이 종료"; exit 2;; esac
  [ -e "logs/$RUN.done" ] && { echo "이미 실행한 RUN"; exit 3; }
  mkdir -p "$SEALED" && chmod 700 "$SEALED"
  nohup ~/scripts/run_with_done_marker.sh "logs/$RUN.done" "$LOG" -- env -u MEDMAP_UNITTEST_NEVER_REALDATA $PY -I run_06.py --real "$RUN" --i-have-approval > /dev/null 2>&1 &
  JOB=$!
  nohup bash ~/scripts/ram_guard.sh "$JOB" 90 60 "logs/ram_guard_$RUN.log" > /dev/null 2>&1 &
  echo "시작: PID $JOB RUN=$RUN"
  ;;
status)
  [ -e "logs/$RUN.done" ] || { echo "진행 중(또는 미시작)"; exit 0; }
  cat "logs/$RUN.done"
  if [ "$(wc -l < "$LOG")" -le 1 ] && grep -qE '^(SEALED_WRITTEN|FAILED:[A-Za-z_]+|REFUSED:[A-Za-z0-9_: ]+)$' "$LOG"; then echo "결과: $(cat "$LOG")"; else echo "결과: LOG_NOT_SAFE_TO_DISPLAY"; fi
  if [ -e "$SEALED/$RUN/run06_sealed.json" ] && grep -qx 'SEALED_WRITTEN' "$LOG"; then
    [ -e "$PUB" ] || $PY -I public_06.py --sealed "$SEALED/$RUN/run06_sealed.json" --out "$PUB"
    echo "공개 집계: $(pwd)/$PUB"
  fi
  ;;
*) echo "사용: bash run_audit_06.sh run|status"; exit 1;;
esac

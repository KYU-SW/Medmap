#!/bin/bash
# STEP 3-B 실데이터 실행. 실행기 표준 출력·오류는 항상 봉인 폴더(700) 안 로그로만 간다(개정 2: 실행기가 /proc/self/fd 로 직접 검증, 아니면 C12 거부).
#   bash run_step3b_user.sh run     → 관문 확인 후 백그라운드 실행(관문 통과 못 하면 데이터 접근 없이 종료)
#   bash run_step3b_user.sh status  → 진행·결과 확인, 성공 시 공개 후보 집계 생성
set -u
cd "$(dirname "$0")"
PY=~/ai_env/bin/python
RUN=${RUN:-RUN_V5_STEP3B_20261128}
SEALED=~/medmap_exp_do04_r1_sealed_v5
PUB=outputs/public_v5_$RUN.json
mkdir -p logs outputs
LOG=$SEALED/_run_$RUN.log
case "${1:-}" in
run)
  grep -qi microsoft /proc/version || { echo "WSL 환경이 아님 — 중단"; exit 1; }
  out=$(env -u MEDMAP_UNITTEST_NEVER_REALDATA $PY -I governance_v5.py --check "$RUN" --assume-isolated); echo "$out"
  case "$out" in GATE_PASS*) ;; *) echo "관문 미통과 — 데이터에 접근하지 않고 종료"; exit 2;; esac
  [ -e "logs/$RUN.done" ] && { echo "이미 실행한 RUN — RUN=새이름 bash run_step3b_user.sh run"; exit 3; }
  mkdir -p "$SEALED" && chmod 700 "$SEALED"
  nohup ~/scripts/run_with_done_marker.sh "logs/$RUN.done" "$LOG" -- env -u MEDMAP_UNITTEST_NEVER_REALDATA $PY -I run_04r1_v5.py --real "$RUN" --i-have-approval > /dev/null 2>&1 &
  JOB=$!
  nohup bash ~/scripts/ram_guard.sh "$JOB" 90 60 "logs/ram_guard_$RUN.log" > /dev/null 2>&1 &
  echo "시작: PID $JOB, RUN=$RUN. 확인: bash run_step3b_user.sh status"
  ;;
status)
  if [ ! -e "logs/$RUN.done" ]; then echo "진행 중(또는 미시작): $(cat logs/$RUN.done.started 2>/dev/null)"; tail -3 "logs/ram_guard_$RUN.log" 2>/dev/null; exit 0; fi
  cat "logs/$RUN.done"
  # 로그는 안전한 한 줄 형식일 때만 표시(그 외 내용은 환자 값이 섞였을 수 있어 표시하지 않음)
  if [ "$(wc -l < "$LOG")" -le 1 ] && grep -qE '^(SEALED_WRITTEN|FAILED:[A-Za-z_]+|REFUSED:[A-Za-z0-9_: ]+)$' "$LOG"; then echo "결과: $(cat "$LOG")"; else echo "결과: LOG_NOT_SAFE_TO_DISPLAY(봉인 폴더에서 사용자가 직접 확인)"; fi
  if [ -e "$SEALED/$RUN/sealed_v5.json" ] && grep -qx 'SEALED_WRITTEN' "$LOG"; then
    [ -e "$PUB" ] || $PY -I public_summary_v5.py --sealed "$SEALED/$RUN/sealed_v5.json" --out "$PUB"
    echo "공개 후보 집계: $(pwd)/$PUB  ← 먼저 직접 열어 확인한 뒤 Claude 에게 이 파일만 전달"
  fi
  ;;
*) echo "사용: bash run_step3b_user.sh run|status"; exit 1;;
esac

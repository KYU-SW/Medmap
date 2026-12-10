#!/bin/bash
# 79회차 나머지 순차(메모리 경합 방지): eICU 구간 선택 → KDIGO 지침 상태 → 평가 연결 → 제거 실험 (eICU 통계 빌드는 11:30 완료)
cd ~/medmap-worktrees/main-ai/exp/base19_eval
PY=~/ai_env/bin/python
$PY tools/safe_run.py s3_eicu_binsel -- $PY ../base19_engine/stats/eicu_bin_select.py > logs/s3_eicu_binsel_console.txt 2>&1; echo "binsel rc=$? $(date +%T)"
$PY tools/safe_run.py s3_eicu_guide -- $PY ../base19_engine/stats/build_eicu_guideline.py > logs/s3_eicu_guide_console.txt 2>&1; echo "guide rc=$? $(date +%T)"
bash tools/run_79_eval_chain.sh; echo "eval_chain rc=$? $(date +%T)"
B19_VARIANTS=ablate B19_DEV_ONLY=1 B19_OUT=s8_ablate_dev $PY tools/s8_diagbench.py 0 4 > logs/s8_ablate_dev.log 2>&1; echo "ablate rc=$? $(date +%T)"
exit 0

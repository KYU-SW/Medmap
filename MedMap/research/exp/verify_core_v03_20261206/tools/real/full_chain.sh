#!/bin/bash
cd ~/medmap-worktrees/main-ai/exp/verify_core_v03_20261206
SR="$HOME/ai_env/bin/python ../base19_eval/tools/safe_run.py"
run() { echo "[$(date +%T)] START $1"; $SR "$@"; rc=$?; echo "[$(date +%T)] END $1 rc=$rc"; [ $rc -ne 0 ] && { echo CHAIN_FAIL $1; exit $rc; }; }
run v03_full_T2D -- ~/ai_env/bin/python -I tools/real/run_mimic.py T2D 400 full_T2D
run v03_full_ID -- ~/ai_env/bin/python -I tools/real/run_mimic.py ID 400 full_ID
run v03_full_PE -- ~/ai_env/bin/python -I tools/real/run_mimic.py PE 200 full_PE
run v03_inventory -- ~/ai_env/bin/python -I tools/real/inventory.py
run v03_er_reason -- ~/ai_env/bin/python -I tools/real/er_reason_cited.py 80
echo CHAIN_OK

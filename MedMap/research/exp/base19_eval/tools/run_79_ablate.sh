#!/bin/bash
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/e79_chain.done ]; do sleep 30; done
grep -q "rc=0" logs/e79_chain.done || { echo "e79 failed"; exit 3; }
B19_VARIANTS=ablate B19_DEV_ONLY=1 B19_OUT=s8_ablate_dev ~/ai_env/bin/python tools/s8_diagbench.py 0 4 > logs/s8_ablate_dev.log 2>&1; echo "ablate rc=$? $(date +%T)"

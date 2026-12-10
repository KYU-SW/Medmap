#!/bin/bash
cd ~/medmap-worktrees/main-ai/exp/verify_core_v03_20261206
P=~/ai_env/bin/python
echo "run_cases: $($P -I tests/run_cases.py 2>&1 | grep -E 'FAIL|FAILS' | tr '\n' ' ')"
echo "test_v02: $($P -I tests/test_v02.py 2>&1 | grep -E 'FAIL|FAILS' | tr '\n' ' ')"
echo "test_v03: $($P -I tests/test_v03.py 2>&1 | grep -E 'FAIL|FAILS' | tr '\n' ' ')"
for s in 1 2 3 4 5; do echo "test_mds seed$s: $(PYTHONHASHSEED=$s $P tests/test_mds.py 2>&1 | grep -E '무작위|FAILS' | tr '\n' ' ')"; done
$P -I tools/consistency_summary.py > /dev/null 2>&1; echo "consistency: $(python3 -c "import json;d=json.load(open('outputs/consistency_summary.json'));print(d['packs_compared'],len(d['differences']),d['exhaustive_checks'],d['exhaustive_equal'],d['incomplete_paths'])")"

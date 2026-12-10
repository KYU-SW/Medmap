#!/bin/bash
# 79회차 평가 연결(공개 DiagBench DEV 만 — 선택은 DEV 에서만, EVAL 은 이번 연결에서 실행 안 함). A 통계 연결 완료 후 시작.
cd ~/medmap-worktrees/main-ai/exp/base19_eval
PY=~/ai_env/bin/python
until [ -e logs/a_chain.done ]; do sleep 20; done
[ "$(grep -c " rc=0 " logs/a_chain.log)" -ge 5 ] || { echo "a_chain step failed"; exit 3; }
$PY tools/safe_run.py s3_hier -- $PY ../base19_engine/stats/hier_compare_dev.py > logs/s3_hier_console.txt 2>&1; echo "hier rc=$? $(date +%T)"
$PY tools/safe_run.py s3_answer_cov -- $PY ../base19_engine/stats/answer_prob_coverage.py > logs/s3_answer_cov_console.txt 2>&1; echo "cov rc=$? $(date +%T)"
B19_VARIANTS=litdedup B19_DEV_ONLY=1 B19_OUT=s8_litdedup_dev $PY tools/s8_diagbench.py 0 4 > logs/s8_litdedup_dev.log 2>&1; echo "litdedup rc=$? $(date +%T)"
B19_VARIANTS=dep B19_DEV_ONLY=1 B19_OUT=s8_dep_dev $PY tools/s8_diagbench.py 0 4 > logs/s8_dep_dev.log 2>&1; echo "dep rc=$? $(date +%T)"
B19_VARIANTS=L0only B19_DOCLINK=first B19_DEV_ONLY=1 B19_OUT=s8_doclink_first_dev $PY tools/s8_diagbench.py 0 4 > logs/s8_doclink_first_dev.log 2>&1; echo "doclink rc=$? $(date +%T)"

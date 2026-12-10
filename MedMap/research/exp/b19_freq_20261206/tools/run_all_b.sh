#!/bin/bash
# 빈도 실험(엔진 b19fq) → 관계 수 보정·HPO 전용(엔진 b19fp) 순차. 각 단계 rc 확인, 실패 시 중단.
set -u
cd ~/medmap-worktrees/main-ai/exp/b19_freq_20261206
FIX="B19FR_DETERM=1 B19FR_GENERIC_SEED_EXCLUDE=1 B19FR_CC_ONLY_CHIEF=1"
tools/run_chain.sh Q1b_fqmain "B19FR_SET=fq_main $FIX" Q2b_fqshrink "B19FR_SET=fq_shrink $FIX B19FQ_SHRINK=1" || exit $?
tools/run_chain_fp.sh P1_fp "B19FR_SET=fp_main $FIX" P2_hpo "B19FR_SET=fp_main $FIX B19FP_KB_ONLY_HPO=1" || exit $?
echo ALL_OK
exit 0

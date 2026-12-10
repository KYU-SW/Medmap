#!/bin/bash
# 79회차 3차 지시 8항: 내부 모듈 제거 실험(BASE-11 실행기 안 함수 교체, 원본 무수정). 같은 엔진·같은 설정(L0)에서 기준 / 04B 판단 기여 제거 / EXP-DO-04 통합 논증(B6s) 판정 방식
cd ~/medmap-worktrees/main-ai/exp/base19_eval
until [ -e logs/eicu279.done ]; do sleep 30; done
PY=~/ai_env/bin/python
# 새 연결 모두 켬(정성 결과·의사 판단 연결 prefer_kb2·검사 통계 v5 와 그 k) — 모듈 제거는 통합된 엔진 위에서
export B19_QUAL=1 B19_SC=1 B19_DOCLINK=prefer_kb2 B19_LAB_VERSION=v5 B19_KSEL=$HOME/medmap-worktrees/main-ai/exp/base19_engine/stats/k_selected_dev_v5.json
B19_VARIANTS=L0only B19_DEV_ONLY=1 B19_OUT=s8_modabl_base $PY tools/s8_diagbench.py 0 4 > logs/s8_modabl_base.log 2>&1; echo "base rc=$? $(date +%T)"
B19_ABLATE_MODULES=04B B19_VARIANTS=L0only B19_DEV_ONLY=1 B19_OUT=s8_modabl_no04b $PY tools/s8_diagbench.py 0 4 > logs/s8_modabl_no04b.log 2>&1; echo "no04b rc=$? $(date +%T)"
B19_EF_METHOD=04B-B6s B19_VARIANTS=L0only B19_DEV_ONLY=1 B19_OUT=s8_modabl_b6s $PY tools/s8_diagbench.py 0 4 > logs/s8_modabl_b6s.log 2>&1; echo "b6s rc=$? $(date +%T)"
exit 0

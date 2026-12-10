# 재현 명령(82회차 통합 판단 검증)
환경 `~/ai_env/bin/python` · 의존: `exp/verify_core_v03_20261206/vcore`(원본 무수정 import) · BASE-10B 지식 묶음 · B19 지식 DB(`~/medmap_ext_data/cache/b19_kb/kb.sqlite`) · MIMIC-IV DEV2(제한, safe_run).
```bash
cd ~/medmap-worktrees/main-ai/exp/jv_integrated_20261207
P=~/ai_env/bin/python
$P tests/test_followup.py                       # 3-7 반례(v0.3 vs 수정)
$P tools/eval_ctrl.py                            # 합성 통제 47사례 × B0·B1·B3·B7·JV·JV_LIST·JV_G0 (약 25분)
$P tools/exp_b_ddx.py                            # EXP-B 근거 타당성(DDXPlus)
$P tools/safe_run.py real_ctrl -- $P tools/tb_lines.py tools/real_ctrl.py 150        # 실제 환자 통제(개발 150×2)
$P tools/safe_run.py real_ctrl_heldout -- $P tools/tb_lines.py tools/real_ctrl.py 150 150   # 보류(새 환자 150×2, 코드 해시 logs/frozen_heldout_hash.txt)
$P tools/make_tables.py
# MC-MED 재실행(ideal_bench 폴더): mcmed_prep_v2.py · mcmed_bench_v2.py (safe_run) · DDXPlus 경량 학습: ddx_learn_nosim.py → ddx_bench.py --pols LEARN_RANK_NOSIM,LEARN_GBM_NOSIM
```

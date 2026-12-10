# 재현 명령(이상적 입력 벤치, 2026-12-07)

환경: `~/ai_env/bin/python`(numpy·pandas·polars·scikit-learn 1.9.0·lightgbm 4.6.0·scipy). CPU 전용.
외부 의존: BASE-15 `exp/base15_eval/tools/f1_doctor_review.py`(k10 엔진·우도표·hyp_for) · 제품 패키지 `~/medmap/medmap`(읽기 전용) ·
v0.3 `exp/verify_core_v03_20261206/vcore/mds.py`·`tools/synth_compare.py`(논리 트랙) · DDXPlus holdout 파일 `~/medmap_b11_external/data/` · MC-MED `~/medmap_ext_data/mc-med/`(제한 자료).

```bash
cd ~/medmap-worktrees/main-ai/exp/ideal_bench_20261207
P=~/ai_env/bin/python
$P tools/ddx_splits.py                                   # 분할(TRAIN_L 4000·VAL_L 1000·DEV_I 1500·EVAL_I 2000, 내용 중복 0)
$P tools/ddx_bench.py --split DEV_I --procs 8 --pols RANDOM,IG_ALL,IG_HALT,DISC,MEDMAP,MEDMAP_NOHYP,HBIN_LR,SIM_HBIN,SIM_MARGIN,ORACLE1,LOOK2,HBIN2_IG,SIMH2_IG
$P tests/test_reuse_equiv.py ""                          # BASE-16 기존 예측과 질문·s 일치(DEV 전체: 인자 "")
bash tests/test_determinism.sh                           # 해시 시드 1·2·3 동일
$P tools/ddx_learn.py gen VAL_L 8 && $P tools/ddx_learn.py gen TRAIN_L 8 && $P tools/ddx_learn.py train
$P tools/ddx_bench.py --split DEV_I --procs 8 --models outputs/learn/models.pkl --pols LEARN_LIN,LEARN_TREE,LEARN_GBM,LEARN_RANK,LEARN_MLP
$P -W ignore tools/ddx_bench.py --split EVAL_I --procs 8 --models outputs/learn/models.pkl --pols <PREREG_EVAL_I.md 의 전체 목록>
$P tools/ddx_score.py EVAL_I ; $P tools/ddx_score.py DEV_I
$P tools/logic_exact.py                                   # 트랙 L
$P tools/ddx_cite.py DEV_I 3 && $P tools/ddx_cite.py EVAL_I 3 && $P tools/ddx_cite_score.py EVAL_I
CITE_INJ=RANDOM $P tools/ddx_cite.py DEV_I 3 && CITE_INJ=RANDOM $P tools/ddx_cite.py EVAL_I 3 && CITE_SUF=_R $P tools/ddx_cite_score.py EVAL_I
# 제한 자료(세션은 집계만):
$P tools/safe_run.py mcmed_prep -- $P tools/tb_lines.py tools/mcmed_prep.py
$P tools/safe_run.py mcmed_bench -- $P tools/tb_lines.py tools/mcmed_bench.py
```
시드: 분할 20261207 · 실행 SEED+사례 번호 · 부트스트랩 20261207. 모델 파일(`outputs/learn/models.pkl`)은 DDXPlus(공개 합성) 학습 — 공유 가능. MC-MED 모델·사례 파일은 `local_protected/`(공유 금지).

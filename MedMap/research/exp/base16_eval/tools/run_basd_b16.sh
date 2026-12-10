#!/bin/bash
# BASE-16: BASD 공식 추론(가중치 재사용, 재학습 없음) — 질문 상한 L 별 실행(공식 인자 interaction_length). L=30 = 공식 기본값(자연 종료).
set -euo pipefail
cd $HOME/medmap_b11_external/runs/basd_official
for C in DEV:b15_f1_DEV EVAL16:b16_EVAL16; do N=${C%%:*}; Z=${C##*:}
 for L in 1 2 3 5 7 10 30; do
  PYTHONPATH=$HOME/medmap_b11_external/shim ~/ai_env/bin/python -u ../../shim/infer_basd_capture.py ../../basd_capture_b16_${N}_L${L}.npz ../../ddxplus/code/basd/main.py --cuda_idx 0 --seed 2919 --n_workers 2 --thres 0.5 --min_rec_ratio 1.0 --output "./" --run_mode "test" --evi_meta_path ../../data/release_evidences.json --patho_meta_path ../../data/release_conditions.json --eval_batch_size 4139 --interaction_length $L --data ../../data/${Z}.zip --only_diff_at_end 1 --hidden_size 2048 --num_layers 3 --masked_inquired_actions --include_turns_in_state --compute_metrics_flag --eval_prefix "b16_${N}_L${L}_"
 done; done
echo INFER_DONE

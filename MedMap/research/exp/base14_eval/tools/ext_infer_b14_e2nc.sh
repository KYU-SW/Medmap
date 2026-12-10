#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for C in e2_DEV e2_EVAL; do
  D=../../data/b14_$C.zip
  PYTHONPATH=$HOME/medmap_b11_external/shim ~/ai_env/bin/python -u ../../shim/infer_basd_capture_nocheck.py ../../basd_capture_b14_$C.npz ../../ddxplus/code/basd/main.py --cuda_idx 0 --seed 2919 --n_workers 2 --thres 0.5 --min_rec_ratio 1.0 --output "./" --run_mode "test" --evi_meta_path ../../data/release_evidences.json --patho_meta_path ../../data/release_conditions.json --eval_batch_size 4139 --interaction_length 30 --data $D --only_diff_at_end 1 --hidden_size 2048 --num_layers 3 --masked_inquired_actions --include_turns_in_state --compute_metrics_flag --eval_prefix "b14_${C}_"
done
echo INFER_DONE

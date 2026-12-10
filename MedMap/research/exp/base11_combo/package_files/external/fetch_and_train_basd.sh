#!/bin/bash
# 외부 CDSS(BASD — DDXPlus 공식 저장소) 확보·학습·추론(BASE-11). 공개 가중치 없음 → 공식 학습 명령으로 학습. 공식 코드는 수정하지 않음(shim/ 의 실행기 2개만).
# 필요: DDXPlus 공개 자료(figshare https://figshare.com/articles/dataset/DDXPlus_Dataset/20043374 — release_train_patients·release_evidences.json·release_conditions.json, CC-BY 4.0)를 $DDXPLUS_DIR 에.
# 시험·검증 분할(release_test/validate)은 이 연구에서 봉인 — 사용하지 않음. GPU 권장(RTX 4060 Ti 8GB 에서 1에폭 약 2분 + 적재 수 분).
set -euo pipefail
R="$(cd "$(dirname "$0")" && pwd)"
W="${BASD_WORK:-$R/work}"; mkdir -p "$W/data" "$W/runs/basd_official"
DDXPLUS_DIR="${DDXPLUS_DIR:?DDXPlus 자료 폴더를 지정하세요}"
PY=${PYTHON:-python}
[ -d "$W/ddxplus" ] || git clone -q https://github.com/mila-iqia/ddxplus.git "$W/ddxplus"
git -C "$W/ddxplus" checkout -q 69e8cf50a15ebb8979a57bb1f30ba5bb7f587f66
cp "$DDXPLUS_DIR"/release_evidences.json "$DDXPLUS_DIR"/release_conditions.json "$W/data/"
DDXPLUS_DIR="$DDXPLUS_DIR" $PY -I "$R/prep_basd_data.py" "$W/data"       # 학습 80% · holdout A(조기 종료 검증) · holdout B(비교 후보군)
$PY -I "$R/prep_compare.py" "$W/data"                                    # 비교 표본(공식 입력·공통 입력)
cd "$W/runs/basd_official"
if [ "${SKIP_TRAIN:-0}" != "1" ]; then
PYTHONPATH="$R/shim" $PY -u "$R/shim/run_basd.py" "$W/ddxplus/code/basd/main.py" --cuda_idx 0 --seed 2919 --n_workers 4 --thres 0.5 --min_rec_ratio 1.0 --output "./" --run_mode "train" \
  --evi_meta_path ../../data/release_evidences.json --patho_meta_path ../../data/release_conditions.json --eval_batch_size 4139 --batch_size 2657 --num_epochs 100 \
  --interaction_length 30 --patience 20 --data ../../data/basd_train80.zip --eval_data ../../data/basd_val_holdoutA.zip --lr 0.0003469 --only_diff_at_end 1 \
  --hidden_size 2048 --num_layers 3 --masked_inquired_actions --include_turns_in_state --compute_metrics_flag
fi
for C in full common; do
  PYTHONPATH="$R/shim" $PY -u "$R/shim/infer_basd_capture.py" "$W/basd_capture_$C.npz" "$W/ddxplus/code/basd/main.py" --cuda_idx 0 --seed 2919 --n_workers 4 --thres 0.5 \
    --min_rec_ratio 1.0 --output "./" --run_mode "test" --evi_meta_path ../../data/release_evidences.json --patho_meta_path ../../data/release_conditions.json \
    --eval_batch_size 4139 --interaction_length 30 --data ../../data/compare_$C.zip --only_diff_at_end 1 --hidden_size 2048 --num_layers 3 \
    --masked_inquired_actions --include_turns_in_state --compute_metrics_flag --eval_prefix "compare_${C}_"
done
echo "BASD_DONE $W"

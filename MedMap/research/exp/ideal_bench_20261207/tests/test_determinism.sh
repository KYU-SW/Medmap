#!/bin/bash
# 해시 시드 1·2·3 으로 같은 100 사례를 다시 실행 → 질문·s 동일한지(SIM_HBIN·LOOK2·HBIN_LR·MEDMAP)
cd "$(dirname "$0")/.."
for hs in 1 2 3; do
  PYTHONHASHSEED=$hs ~/ai_env/bin/python tools/ddx_bench.py --split DEV_I --n 100 --procs 3 --tag _det$hs --pols HBIN_LR,SIM_HBIN,LOOK2,MEDMAP > /dev/null
done
~/ai_env/bin/python - <<'PY'
import json
bad=0
for pol in ["HBIN_LR","SIM_HBIN","LOOK2","MEDMAP"]:
    ref={json.loads(l)["i"]:json.loads(l) for l in open(f"outputs/ddx/pred_DEV_I_{pol}.jsonl")}
    for hs in (1,2,3):
        for l in open(f"outputs/ddx/pred_DEV_I_det{hs}_{pol}.jsonl"):
            o=json.loads(l); r=ref[o["i"]]
            if o["qs"]!=r["qs"] or any(abs(a-b)>1e-6 for a,b in zip(o["s"],r["s"])): bad+=1
print("mismatch", bad); assert bad==0
print("PASS")
PY

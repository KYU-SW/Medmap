"""재사용 정확성: 이 벤치의 IG_ALL·IG_HALT·DISC·MEDMAP·RANDOM 이 BASE-16 기존 예측(pred_DEV_P1.jsonl, 같은 DEV 1,500)과 같은 질문·s 를 내는지(질문 0~5).
RANDOM 은 시드 체계가 달라 제외. 불일치 수를 보고(0 이어야 재사용 정확)."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
old = {}
for l in open(H.parent / "base16_eval/outputs/b16/pred_DEV_P1.jsonl"):
    o = json.loads(l); old[o["i"]] = o
res = {}
for pol in ["IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_NOHYP"]:
    f = H / f"outputs/ddx/pred_DEV_I{sys.argv[1] if len(sys.argv)>1 else '_smoke'}_{pol}.jsonl"
    mism_q = mism_s = n = 0
    for l in open(f):
        o = json.loads(l); b = old[o["i"]][pol]; n += 1
        if [x["e"] for x in b[:5]] != o["qs"]: mism_q += 1
        if any(abs(b[q]["s"] - o["s"][q]) > 1e-4 for q in range(6)): mism_s += 1
    res[pol] = {"n": n, "question_mismatch": mism_q, "s_mismatch": mism_s}
print(json.dumps(res))
assert all(v["question_mismatch"] == 0 and v["s_mismatch"] == 0 for v in res.values()), res
print("PASS")

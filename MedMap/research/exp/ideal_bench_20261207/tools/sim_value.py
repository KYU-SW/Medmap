"""지시 17절: 가상 응답(판정 엔진 시뮬레이션)의 추가 가치 — SIM_HBIN vs HBIN_LR(같은 목적, 우도표 근사), EVAL_I.
첫 질문 일치율 · 첫 질문이 다른 사례에서 질문 1개 후 s 의 정답 방향 이동 차이(사례 부트스트랩)."""
import json, numpy as np
from pathlib import Path
H = Path(__file__).resolve().parents[1]
def L(p, split="EVAL_I"): return sorted([json.loads(l) for l in open(H/f"outputs/ddx/pred_{split}_{p}.jsonl")], key=lambda r: r["i"])
out = {}
for split in ("DEV_I", "EVAL_I"):
    a, b = L("SIM_HBIN", split), L("HBIN_LR", split)
    same1 = np.array([x["qs"][:1] == y["qs"][:1] for x, y in zip(a, b)])
    same3 = np.array([x["qs"][:3] == y["qs"][:3] for x, y in zip(a, b)])
    d = np.array([(1 if x["kind"] == "WRONG" else -1) * ((x["s"][1] - x["s"][0]) - (y["s"][1] - y["s"][0])) for x, y in zip(a, b)])
    dd = d[~same1]
    rng = np.random.default_rng(0)
    bs = [rng.choice(dd, len(dd)).mean() for _ in range(2000)] if len(dd) else [0]
    out[split] = {"n": len(a), "first_q_same": float(same1.mean()), "first3_same": float(same3.mean()), "n_first_diff": int((~same1).sum()),
                  "mean_truthward_ds1_diff_when_differ": float(dd.mean()) if len(dd) else None, "ci95": [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))],
                  "share_sim_better_when_differ": float((dd > 0).mean()) if len(dd) else None}
(H/"outputs/sim_value.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))

"""BASE-17 추가 실험 7 — DiagAgent-7B 1개씩 생성 응답 시간(실행 대기열 종료 후, GPU 단독). 공개 EVAL EXAM 작업 30개. 출력: outputs/x7/latency_diagagent_single.json"""
import json, sys, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(HERE / "tools"))
import diagagent_adapter as A
J = [j for j in A.jobs("EXAM", "EVAL") if "skip" not in j][:31]
ag = A.Agent(); ts = []
for k, j in enumerate(J):
    t = time.perf_counter(); ag.gen([j["conv"]], j["tail"]); dt = time.perf_counter() - t
    if k: ts.append(dt)
import torch
res = {"n": len(ts), "median_sec": float(np.median(ts)), "mean_sec": float(np.mean(ts)), "p95_sec": float(np.quantile(ts, .95)), "max_gpu_mem_gb": torch.cuda.max_memory_allocated() / 1e9}
(HERE / "outputs" / "x7" / "latency_diagagent_single.json").write_text(json.dumps(res, indent=1)); print(res)

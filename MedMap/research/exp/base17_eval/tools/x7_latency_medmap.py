"""BASE-17 추가 실험 7 — 판단 1회 응답 시간(MedMap 연구 엔진, CPU 단일 프로세스, 2026-12-04).
입력 = DDXPlus EVAL16 합성 환자 200명의 '첫 증상 + 실제 답 0·3·5개' 상태와 BASE-16 모의 의사 판단. 호출 1회 = 판단 검토 + 다음 질문 1개(b16_engine.review).
처음 1회(모델 적재 직후)는 제외하고 측정. 출력: outputs/x7/latency_medmap.json"""
from __future__ import annotations

import ast
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import b16_engine as E  # noqa: E402
import f1_doctor_review as F1  # noqa: E402


def main():
    import pandas as pd
    out = HERE / "outputs" / "x7"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    eng = E.Engine()
    load_s = time.perf_counter() - t0
    df = pd.read_csv(E.B.OUTD / "set_EVAL16.csv").head(200)
    times = {0: [], 3: [], 5: []}
    first = True
    for r in df.itertuples():
        typ, H = F1.hyp_for(r)
        codes = [t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)]
        for k in (0, 3, 5):
            ans = {}
            for e in codes:
                if e != r.INITIAL_EVIDENCE and e in eng.sim.pyes and len(ans) < k:
                    ans[e] = True
            inp = {"age": r.AGE, "sex": r.SEX, "initial_evidence": r.INITIAL_EVIDENCE, "answers": ans,
                   "doctor": {"hypotheses": [H], "status": "suspected", "known_conditions": []}, "budget_left": 5}
            t1 = time.perf_counter()
            eng.review(inp)
            dt = time.perf_counter() - t1
            if first:
                first = False
                continue
            times[k].append(dt)
    allt = np.concatenate([np.array(v) for v in times.values()])
    res = {"doc": __doc__.split("출력:")[0].strip(), "cpu": platform.processor() or platform.machine(), "engine_load_sec": load_s,
           "per_call_sec": {"mean": float(allt.mean()), "median": float(np.median(allt)), "p95": float(np.quantile(allt, .95)), "n": int(len(allt))},
           "by_answers": {k: {"median": float(np.median(v)), "p95": float(np.quantile(v, .95))} for k, v in times.items()}}
    (out / "latency_medmap.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res, ensure_ascii=False)[:800])


if __name__ == "__main__":
    main()

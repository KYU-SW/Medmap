"""79회차 원인 분리 분석(3·4차 지시 2·7항): 이전 0.2199 → 현재 0.2016 하락의 요소별 기여. DiagBench 공개 DEV 535 사례·정답 성분 873.
조건: R0 현재 · R1 검사 통계 v1(78회차 표·k10) · R2 주호소 k=10 · R3 둘 다 — 각각 F_base(같은 관측 1개) / F_raw(같은 관측 이중 계산 = 이전 방식, 원인 확인용).
기준: 이전 s8_lambda_dev 'w0.25'(0.2199) · 현재 s8_litdedup_dev 'L0_name'(0.2016, 문맥 판별 미적용 시점).
차이 신뢰구간: 사례 단위 부트스트랩 2000회(같은 사례 대응). 출력: outputs/s8_factor_analysis.json + 표 출력."""
import json
import numpy as np
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "outputs"
KS = (1, 3, 5, 10, 20, 50)


def load(d, tag):
    rows = {}
    for l in open(HERE / d / "diagbench_rows.jsonl"):
        r = json.loads(l)
        if "error" not in r:
            rows[r["id"]] = r[f"{tag}_comp_rank"]
    return rows


conds = {"prev_w0.25": ("s8_lambda_dev", "w0.25"), "cur_litdedup_L0_name": ("s8_litdedup_dev", "L0_name")}
for R, d in (("R0_cur", "s8_factor_R0_cur"), ("R1_labv1", "s8_factor_R1_labv1"), ("R2_cck10", "s8_factor_R2_cck10"), ("R3_labv1_cck10", "s8_factor_R3_labv1_cck10"), ("R4_all_prev", "s8_factor_R4_all_prev")):
    for t in ("F_base", "F_raw"):
        conds[f"{R}|{t}"] = (d, t)
data = {k: load(*v) for k, v in conds.items() if (HERE / v[0] / "diagbench_rows.jsonl").exists()}
ids = sorted(set.intersection(*[set(v) for v in data.values()]))
per_case = {k: np.array([[sum(x is not None and x < K for x in v[i]) for K in KS] for i in ids], float) for k, v in data.items()}
ncomp = np.array([len(data["prev_w0.25"][i]) for i in ids], float)
res = {"n_cases": len(ids), "n_components": int(ncomp.sum()), "recall": {}, "diff_vs_prev_top20": {}}
rng = np.random.default_rng(20261205)
B = rng.integers(0, len(ids), (2000, len(ids)))
for k, m in per_case.items():
    res["recall"][k] = {f"top{K}": round(float(m[:, j].sum() / ncomp.sum()), 4) for j, K in enumerate(KS)}
j20 = KS.index(20)
base = per_case["prev_w0.25"][:, j20]
for k, m in per_case.items():
    d = m[:, j20] - base
    bs = [(d[b].sum() / ncomp[b].sum()) for b in B]
    res["diff_vs_prev_top20"][k] = {"diff": round(float(d.sum() / ncomp.sum()), 4), "ci95": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]}
(HERE / "s8_factor_analysis.json").write_text(json.dumps(res, indent=1))
print("cases", res["n_cases"], "components", res["n_components"])
for k in res["recall"]:
    r = res["recall"][k]
    print(f"{k:28s}", " ".join(f"{r[f'top{K}']:.4f}" for K in KS), "| top20 diff vs prev", res["diff_vs_prev_top20"][k])

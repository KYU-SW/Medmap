"""내부 모듈 제거 분석(79회차 3차 지시 8항): 기준(연결 모두 켬) 대 04B 판단 기여 제거 대 EXP-DO-04 통합 논증(B6s) 판정 — 같은 535 사례.
지표: 상위 K 포함률 · 판단 검토(민감도·표시율) · 기준 대비 바뀐 사례 비율(판단 검토 상태·상위10·질문 상위3) · 실제 호출 여부는 별도(B19_TRACE_ENTRY)."""
import json
from pathlib import Path
O = Path(__file__).resolve().parents[1] / "outputs"
runs = {"base": "s8_modabl_base", "no04b": "s8_modabl_no04b", "b6s": "s8_modabl_b6s"}
rows = {k: {r["id"]: r for r in map(json.loads, open(O / v / "diagbench_rows.jsonl")) if "error" not in r} for k, v in runs.items() if (O / v / "diagbench_rows.jsonl").exists()}
ids = sorted(set.intersection(*[set(v) for v in rows.values()]))
res = {"n_cases": len(ids)}
for k, R in rows.items():
    ev = json.load(open(O / runs[k] / "diagbench_eval.json"))["splits"]["DEV"]["L0"]
    res[k] = {"recall": ev["recall@K"], "review": {x: ev["review"][x] for x in ("flag_rate", "sensitivity", "flag_on_consistent", "precision")},
              "errors": json.load(open(O / runs[k] / "errors.json"))["n_errors"]}
    if k != "base":
        B = rows["base"]
        res[k]["changed_vs_base"] = {f: round(sum(R[i][f"L0_{f}"] != B[i][f"L0_{f}"] for i in ids) / len(ids), 4) for f in ("review", "top10", "q_sig")}
(O / "s8_modabl_analysis.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1)[:2500])

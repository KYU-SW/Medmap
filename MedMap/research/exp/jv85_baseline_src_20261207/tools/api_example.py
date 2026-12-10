"""제품 연결 계약 실행 예시(합성 사례) — docs/API_CONTRACT_84.md. 출력: outputs/api_example.json"""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv import acquire as AQ, pipeline as P  # noqa: E402

case = {"case_id": "api-demo-1", "timezone": "Asia/Seoul",
        "judgment": {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": "2026-01-01T10:00:00+09:00",
                     "reasons": [{"text": "glucose", "value": 250, "unit": "mg/dL", "b09_test": "GLU"}]},
        "observations": [{"obs_type": "lab", "name": "glucose", "b09_test": "GLU", "value": 250, "unit": "mg/dL",
                          "observed_at": "2026-01-01T08:00:00+09:00", "available_at": "2026-01-01T09:00:00+09:00"}]}
out = P.run2(case)
plan = AQ.plan(case, out, "T3")
ans = [{"obs_type": "symptom_finding", "b09_code": "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", "name": "polyuria/polydipsia", "polarity": "PRESENT",
        "observed_at": "2026-01-01T10:20:00+09:00", "available_at": "2026-01-01T10:20:00+09:00"}]
upd = P.update2(case, out, ans, "2026-01-01T10:30:00+09:00")
case2 = dict(case, observations=case["observations"] + ans, review_at="2026-01-01T10:30:00+09:00")
plan2 = AQ.plan(case2, upd["updated"], "T3")
strip = lambda o: {k: v for k, v in o.items() if not k.startswith("_")}
res = {"input": case, "run2": strip(out), "plan": plan, "actual_answer": ans, "update_changes": upd["changes"] | {"alternatives_before": None},
       "plan_after": plan2}
(H / "outputs" / "api_example.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print("states", out["states"], "→", upd["updated"]["states"], "| tests before", [(t["names"][0], t["test_status"]) for t in plan["tests"]], "after", [(t["names"][0], t["test_status"]) for t in plan2["tests"]])

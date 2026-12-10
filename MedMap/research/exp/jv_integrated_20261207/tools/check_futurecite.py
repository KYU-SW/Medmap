"""보류 평가 FUTURECITE 에서 MATCH 가 나온 사례의 원인 집계(숫자만): 인용한 미래 값이 판단 시점 이전 같은 검사 기록(최신 아님)에도 있었는가."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H)); sys.path.insert(0, str(H / "tools"))
import real_ctrl as R
R.OFFSET = 150
from collections import Counter
cnt = Counter()
for kind in ("ID", "T2D"):
    recs, _ = R.RM.build_lab_cohort(kind, 300)
    for rec in recs[150:]:
        for vname, case, g in R.variants(kind, rec):
            if vname != "FUTURECITE":
                continue
            short = R.ANCHOR[kind][0]
            at = rec["case"]["judgment"]["at"]
            v = case["judgment"]["reasons"][0]["value"]
            prior_vals = [o["value"] for o in rec["case"]["observations"] if o.get("b09_test") == short and o.get("available_at") and o["available_at"] <= at]
            o = R.P.run(case, light=True)
            st = o["cited_fact_checks"][0]["status"]
            a = R.latest(rec["case"]["observations"], short, at)["value"]
            cnt[f"{kind}:{st}:within_1pct_of_latest={abs(v - a) <= abs(a) * 0.01}"] += 1
(H / "outputs" / "check_futurecite.json").write_text(json.dumps(dict(cnt), indent=1)); print(dict(cnt))

"""3-4: MIMIC T2D 재평가 사례별 대조(같은 400 사례 · 같은 v0.2 코어 · 연결 규칙만 다름: v03 vs v2). 제한 자료 — safe_run 으로만, 집계 숫자만 출력.
'잘못 연결된 재검사' = v03 규칙이 연결했으나 공통 독립 반복 판정이 거부한 경우(같은 채취·같은 검체·결과<채취·이전 검사 없음 등 — 사유는 v2 실행의 연결 판정 기록 분포)."""
import json
import sys
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
L = H / "local_protected"


def load(name):
    return {r["cid"]: r for r in (json.loads(x) for x in (L / f"real_{name}.jsonl").read_text().splitlines()) if not r.get("error")}


a, b = load("T2D_rule_v03"), load("T2D_rule_v2")
common = sorted(set(a) & set(b))
out = {"n_common": len(common), "methods": {}}
for m in ("RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW"):
    c = Counter()
    for cid in common:
        x, y = a[cid]["methods"][m], b[cid]["methods"][m]
        c[f"picked_same={x['picked'] == y['picked']}"] += 1
        if x["picked"] != y["picked"]:
            continue
        kind = str(x.get("picked_kind"))
        c[f"link {kind}: v03={x['followup']} v2={y['followup']}"] += 1
        c[f"decided: v03={x['decided']} v2={y['decided']}"] += 1
        c[f"k3_decided: v03={x.get('k3_decided')} v2={y.get('k3_decided')}"] += 1
    out["methods"][m] = dict(sorted(c.items()))
# 후보별 연결 여부(모든 후보, 사례 기준)
cf = Counter()
for cid in common:
    for k, v in (a[cid].get("cand_followup") or {}).items():
        v2 = (b[cid].get("cand_followup") or {}).get(k)
        cf[f"{k.split(':')[0]}|v03={v}|v2={v2}"] += 1
out["candidate_followup_pairs"] = dict(sorted(cf.items()))
(H / "outputs" / "real" / "compare_T2D_rules.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("ok", len(common))
sys.exit(0)

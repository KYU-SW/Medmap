"""b19rv 보조 집계: 설명 부족 소견을 특이도 1.0(질환 연결 0 — 비임상 표현 포함) / 0.5~1 / <0.5 로 분리, SUPPORTED 판정 경로 분해."""
import json, sys
from collections import Counter
from pathlib import Path
A = Path(__file__).resolve().parents[1]
rows = [json.loads(l) for l in (A / "outputs" / sys.argv[1] / "rows.jsonl").open()]
S = ["SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE"]
out = {}
for s in S:
    xs = [r["F0_rv"] for r in rows if r["F0_rv"]["state"] == s]
    def u(rv, lo, hi): return [x for x in rv.get("unexplained", []) if not x["generic_seed"] and lo <= x["ic"] < hi]
    out[s] = {
        "n": len(xs),
        "unexpl_ic1_ge1": sum(bool(u(rv, 1.0, 9)) for rv in xs),
        "unexpl_ic05_1_ge1": sum(bool(u(rv, 0.5, 1.0)) for rv in xs),
        "unexpl_ic05_1_ge2": sum(len(u(rv, 0.5, 1.0)) >= 2 for rv in xs),
        "unexpl_ic05_1_ge1_no_alt_explaining": sum(bool(u(rv, 0.5, 1.0)) and not any((rv.get("alt_explain") or {}).values()) for rv in xs),
        "h_below_all_top3": sum(rv.get("h_rank") is None or all(a is not None and a < rv["h_rank"] for a in rv.get("alt_ranks", [])) for rv in xs),
        "h_not_in_ranked60": sum(rv.get("h_rank") is None for rv in xs),
        "mention_eid_none": sum(any(sp["m"] in ("MENTION", "MENTION_SUSPECTED") and not sp["eid"] for sp in rv.get("support", [])) for rv in xs),
        "mention_dup_same_concept": sum(max(Counter(sp["f"] for sp in rv.get("support", []) if sp["m"] in ("MENTION", "MENTION_SUSPECTED")).values() or [0]) >= 2 for rv in xs),
        "mention_of_other_concept(child/equiv)": sum(any(sp["m"] in ("MENTION", "MENTION_SUSPECTED") and sp["f"] != rv["h"] for sp in rv.get("support", [])) for rv in xs),
        "clin_support_disease_kind": sum(any(sp["m"] in ("EXACT", "HIER") and sp.get("f_kind") == "disease" for sp in rv.get("support", [])) for rv in xs),
    }
sup = [r["F0_rv"] for r in rows if r["F0_rv"]["state"] == "SUPPORTED"]
# 엔진 7단계 분기 재현: n_prof>0 · 반대 0 · alt_expl 없음 또는 h 가 첫 설명 대안보다 위 → SUPPORTED
out["SUPPORTED_path"] = {
    "no_alt_explains_any_unexplained": sum(not any((rv.get("alt_explain") or {}).values()) for rv in sup),
    "alt_explains_but_h_ranked_above": sum(any((rv.get("alt_explain") or {}).values()) for rv in sup),
}
(A / "metrics" / f"{sys.argv[1]}_extra.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))

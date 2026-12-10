"""explore_candidates.py 출력 집계(현재 추출기·지식 DB 기준 탐색값 — R0 재현 아님). 출력: work/cand_summary.json"""
import json
import statistics as S
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

W = Path(__file__).resolve().parents[1] / "work"
C = [json.loads(l) for l in open(W / "cand_cases.jsonl")]
G = [json.loads(l) for l in open(W / "gold_reach.jsonl")]
F = json.loads((W / "cand_findings.json").read_text())


def dist(v):
    v = [x for x in v if x is not None]
    return {"n": len(v), "mean": round(float(np.mean(v)), 1), "median": float(np.median(v)), "min": min(v), "max": max(v), "p90": float(np.percentile(v, 90))}


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return round(float(np.corrcoef(ra, rb)[0, 1]), 3)


out = {"note": "현재 추출기(extractor_b19 15:29판)·kb.sqlite 7404aa98… 기준 탐색. R0 실행값과 섞지 않음."}
for k in ("n_evidence", "n_present", "n_findings_used", "n_absent", "n_labs", "n_history", "n_drugs", "n_cand_cui", "n_disease_cui",
          "n_disease_groups_exact", "n_disease_groups_equiv", "n_disease_groups_name", "hier_only_cands", "lit_only_cands", "cc_only_cands", "pairwise_jaccard_mean"):
    out[k] = dist([c[k] for c in C])
out["kinds_total"] = dict(sum((Counter(c["kinds"]) for c in C), Counter()))
out["kinds_share_mean"] = {k: round(float(np.mean([c["kinds"].get(k, 0) / c["n_cand_cui"] for c in C if c["n_cand_cui"]])), 4) for k in out["kinds_total"]}
out["route_has_mean"] = {r: round(float(np.mean([c["route_has"][r] for c in C])), 1) for r in C[0]["route_has"]}
out["route_only_mean"] = {r: round(float(np.mean([c["route_only"][r] for c in C])), 1) for r in C[0]["route_only"]}
tot = sum((Counter(c["n_routes_per_cand"]) for c in C), Counter())
out["routes_per_cand_share"] = {k: round(v / sum(tot.values()), 4) for k, v in sorted(tot.items())}
tf = sum((Counter(c["n_findings_per_cand"]) for c in C), Counter())
out["findings_per_cand_share"] = {k: round(v / sum(tf.values()), 4) for k, v in sorted(tf.items())}
out["spearman_findings_vs_cands"] = spearman([c["n_findings_used"] for c in C], [c["n_cand_cui"] for c in C])
top1 = [c["cand_per_finding"][0] / c["n_cand_cui"] for c in C if c["cand_per_finding"] and c["n_cand_cui"]]
out["largest_single_finding_share_of_pool"] = dist([round(x, 3) for x in top1])
out["whatif_pool"] = {m: dist([c["whatif_pool"][m] for c in C]) for m in C[0]["whatif_pool"]}
# 소견별
rows = [dict(cid=f, **v) for f, v in F.items()]
out["n_distinct_findings"] = len(rows)
out["top20_by_mean_candidates(n_occ>=5)"] = [{k: r[k] for k in ("cid", "name", "kind", "n_occ", "cand_total_mean", "cand_exact_mean", "cand_hier_extra_mean")}
                                             for r in sorted([r for r in rows if r["n_occ"] >= 5], key=lambda r: -r["cand_total_mean"])[:20]]
out["top20_by_frequency"] = [{k: r[k] for k in ("cid", "name", "kind", "n_occ", "cand_total_mean")} for r in sorted(rows, key=lambda r: -r["n_occ"])[:20]]
rk = Counter()
for r in rows:
    for k, v in r["by_rk"].items():
        rk[k] += v * 1  # 이미 발생 합계
out["relation_rows_by_kind_match(전 소견·전 발생 합)"] = dict(rk.most_common())
out["finding_kind_counts"] = dict(Counter(r["kind"] for r in rows))
# 정답 연결(탐색 — 실제 후보 재현율 아님)
n = len(G)
out["gold"] = {"n_cui_components": n, "in_pool_rate": round(sum(g["in_pool"] for g in G) / n, 4),
               "via_finding_direct_rate": round(sum(g["via_finding_direct"] for g in G) / n, 4),
               "matches_doctor_rate": round(sum(g["matches_doctor"] for g in G) / n, 4),
               "routes_reaching(count)": dict(Counter(r for g in G for r in g["routes"])),
               "only_one_route": dict(Counter(g["routes"][0] for g in G if len(g["routes"]) == 1)),
               "n_findings_link_dist": dict(Counter(min(g["n_findings_link"], 5) for g in G if g["in_pool"])),
               "kept_rate_by_whatif": {m: round(sum(g["kept"][m] for g in G) / n, 4) for m in G[0]["kept"]}}
add = [g for g in G if g["multi"] and not g["matches_doctor"]]
out["gold_additional(복합 사례·의사 판단과 다른 성분)"] = {"n": len(add), "in_pool_rate": round(sum(g["in_pool"] for g in add) / len(add), 4),
                                                   "kept_rate_by_whatif": {m: round(sum(g["kept"][m] for g in add) / len(add), 4) for m in add[0]["kept"]},
                                                   "routes_reaching(count)": dict(Counter(r for g in add for r in g["routes"]))}
(W / "cand_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False)[:9000])

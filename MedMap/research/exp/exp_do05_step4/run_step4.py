"""STEP 4 합성 논리 시험 실행: 방법 5종 × 반례 17종, 불변성, 제거 시험, 경고 등급. 결과 → outputs/step4_<ts>/results.json(합성, 실제 환자 없음)."""
import json
import sys
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adi as A  # noqa: E402
from cases import CASES, KB  # noqa: E402

PAIRS = frozenset()            # 독립을 선언한 원본 쌍 없음(기본 UNKNOWN)


def outcome(review, req):
    rv = review in A.REVIEWED
    if req == "REQUIRED":
        return "OK" if rv else "MISSED"
    if req == "NOT_REQUIRED":
        return "EXCESS" if rv else "OK"
    return "OK" if review == "HOLD_INFO" else ("EXCESS" if rv else "FALSE_NEGATIVE_HOLD")


def run():
    res = {"cases": [], "summary": {}, "invariance": {}, "ablation": {}, "tiers": {}}
    per = {m: Counter() for m in A.METHODS}
    for cid, desc, obs, ctx, (exp_rev, exp_h, req) in CASES:
        row = {"id": cid, "desc": desc, "required": req, "expected_adi": [exp_rev, list(exp_h)], "methods": {}}
        for m, fn in A.METHODS.items():
            r = fn(obs, KB, ctx, independent_pairs=PAIRS) if m == "M_ADI" else fn(obs, KB, ctx)
            oc = outcome(r.review, req)
            per[m][oc] += 1
            row["methods"][m] = {"review": r.review, "tier": r.tier, "outcome": oc, "hyps": list(r.hyps)}
            if m == "M_ADI":
                row["adi_detail"] = asdict(r)
                row["adi_matches_expected"] = (r.review == exp_rev and tuple(r.hyps) == tuple(exp_h))
        res["cases"].append(row)
    res["summary"] = {m: dict(c) for m, c in per.items()}
    for m, fn in A.METHODS.items():
        flips = []
        for cid, _d, obs, ctx, _e in CASES:
            got, inv = A.chronic_invariance(fn, obs, KB, ctx)
            if not inv:
                flips.append({"id": cid, "by_context": got})
        res["invariance"][m] = {"n_cases_decision_changes_with_chronic_hypothesis": len(flips), "cases": flips}
    full = {cid: A.m_adi(obs, KB, ctx) for cid, _d, obs, ctx, _e in CASES}
    for name, kw in A.ABLATIONS.items():
        diff, oc = [], Counter()
        for cid, _d, obs, ctx, (_er, _eh, req) in CASES:
            r = A.m_adi(obs, KB, ctx, **kw)
            f = full[cid]
            oc[outcome(r.review, req)] += 1
            keys = ("review", "tier", "hyps", "n_disc_sources", "independence", "info_requests")
            ch = {k: [getattr(f, k), getattr(r, k)] for k in keys if getattr(f, k) != getattr(r, k)}
            if ch:
                diff.append({"id": cid, "changed": {k: [list(v) if isinstance(v, tuple) else v for v in vv] for k, vv in ch.items()}})
        res["ablation"][name] = {"n_cases_changed": len(diff), "outcomes": dict(oc), "cases": diff}
    adi = [A.m_adi(obs, KB, ctx) for _c, _d, obs, ctx, _e in CASES]
    res["tiers"] = {"ADI_tier1_reviews": sum(r.tier == 1 for r in adi), "ADI_tier2_reviews": sum(r.tier == 2 for r in adi),
                    "ADI_hold": sum(r.tier == 3 for r in adi),
                    "GEN_reviews": sum(A.m_gen(obs, KB, ctx).review in A.REVIEWED for _c, _d, obs, ctx, _e in CASES),
                    "RESID_reviews": sum(A.m_resid(obs, KB, ctx).review in A.REVIEWED for _c, _d, obs, ctx, _e in CASES),
                    "PCT_reviews": sum(A.m_pct(obs, KB, ctx).review in A.REVIEWED for _c, _d, obs, ctx, _e in CASES)}
    gen_set = {cid for cid, _d, obs, ctx, _e in CASES if A.m_gen(obs, KB, ctx).review in A.REVIEWED}
    adi_set = {cid for (cid, *_), r in zip(CASES, adi) if r.review in A.REVIEWED}
    t1_set = {cid for (cid, *_), r in zip(CASES, adi) if r.tier == 1}
    res_set = {cid for cid, _d, obs, ctx, _e in CASES if A.m_resid(obs, KB, ctx).review in A.REVIEWED}
    res["sets"] = {"ADI_review_eq_GEN_review": adi_set == gen_set, "ADI_minus_GEN": sorted(adi_set - gen_set), "GEN_minus_ADI": sorted(gen_set - adi_set),
                   "ADI_tier1_eq_RESID": t1_set == res_set, "ADI_tier1_minus_RESID": sorted(t1_set - res_set), "RESID_minus_ADI_tier1": sorted(res_set - t1_set)}
    res["adi_expected_mismatch"] = [r["id"] for r in res["cases"] if not r["adi_matches_expected"]]
    return res


if __name__ == "__main__":
    r = run()
    d = HERE / "outputs" / f"step4_{datetime.now():%Y%m%d_%H%M%S}"
    d.mkdir(parents=True, exist_ok=False)
    (d / "results.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    print(json.dumps({k: r[k] for k in ("summary", "tiers", "sets", "adi_expected_mismatch")}, ensure_ascii=False))
    print(json.dumps({m: v["n_cases_decision_changes_with_chronic_hypothesis"] for m, v in r["invariance"].items()}))
    print(json.dumps({k: (v["n_cases_changed"], v["outcomes"]) for k, v in r["ablation"].items()}, ensure_ascii=False))
    print(d)

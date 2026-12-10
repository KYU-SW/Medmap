"""b19rv 대표 사례: 규칙으로 고른 사례(각 유형 첫 2건, ID 정렬)의 개념 이름·근거 구성만 출력(문장 없음). 사용: python -I cases_rv.py RV_F0"""
import json, sys
from pathlib import Path
A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A.parent / "b19fp_engine_20261206"))
import knowledge_b19 as K
rows = sorted((json.loads(l) for l in (A / "outputs" / sys.argv[1] / "rows.jsonl").open()), key=lambda r: r["id"])
def m(r): return any(r.get("F0_comp_in_doctor") or [])
def clin(rv): return [s for s in rv.get("support", []) if s["m"] in ("EXACT", "HIER", "DATA_CC")]
T = {
 "1_SUPPORTED_근거0_최종불일치": lambda r, rv: rv["state"] == "SUPPORTED" and rv.get("n_sup_all") == 0 and not m(r),
 "2_SUPPORTED_언급만": lambda r, rv: rv["state"] == "SUPPORTED" and not clin(rv) and rv.get("n_sup_mention", 0) > 0 and not m(r),
 "3_SUPPORTED_설명부족_대안없음": lambda r, rv: rv["state"] == "SUPPORTED" and len([u for u in rv.get("unexplained", []) if u["ic"] >= .5 and not u["generic_seed"]]) >= 4 and not any(rv.get("alt_explain", {}).values()),
 "4_INSUFFICIENT_소견개념연결": lambda r, rv: rv["state"] == "INSUFFICIENT" and rv.get("h_kind") == "finding",
 "5_INSUFFICIENT_반대근거가림": lambda r, rv: rv["state"] == "INSUFFICIENT" and rv.get("oppose"),
 "6_NEEDS_CHECK_직접근거_최종일치": lambda r, rv: rv["state"] == "NEEDS_CHECK" and any(s["m"] == "EXACT" and s.get("ic", 0) >= .5 for s in clin(rv)) and m(r),
}
out = {}
for k, f in T.items():
    hit = [r for r in rows if "F0_rv" in r and f(r, r["F0_rv"])]
    out[k] = {"n": len(hit), "examples": []}
    for r in hit[:2]:
        rv = r["F0_rv"]
        out[k]["examples"].append({
            "id": r["id"], "state": rv["state"], "doctor": K.name(rv["h"]) if rv.get("h") else None, "h_kind": rv.get("h_kind"),
            "doctor_matches_final": m(r), "n_prof": rv.get("n_prof"),
            "support": [(K.name(s["f"]) if not str(s["f"]).startswith(("CRIT", "B05")) else s["f"], s["m"], s["g"], s.get("ic")) for s in rv.get("support", [])][:8],
            "oppose": [(K.name(o["f"]), o["why"]) for o in rv.get("oppose", [])][:4],
            "unexplained": [(K.name(u["f"]), u["ic"]) for u in rv.get("unexplained", [])][:8],
            "alts_top3": [K.name(a) for a in rv.get("alts_top3", [])], "alt_explain": {K.name(a): [K.name(x) for x in v] for a, v in (rv.get("alt_explain") or {}).items() if v},
            "h_rank": rv.get("h_rank"), "alt_ranks": rv.get("alt_ranks"), "n_questions": rv.get("n_questions"), "alert_new": rv.get("alert_new")})
(A / "metrics" / f"{sys.argv[1]}_cases_examples.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))

"""JV v0.2 통합 진입점(run2) 통제 평가 — 기존 47사례 정답 + 대안·구별 질문·검사 사례(자체 개발 시험).
지시 11절: 포함 여부만이 아니라 금지 결과·불필요 결과를 함께 채점. 정답 작성자 = 알고리즘 작성자(Claude) — 개발 평가.
모듈: STATE · CITED · REASON · ALT(필수 대안 A/B 포함) · ALT_NOISE(근거 없는 A/B 금지) · COMORB · QUESTION · Q_EMPTY(현재 검증·구별 질문 모두 없음)
      · RECORD · TEST · T_EMPTY(현재·구별 검사 모두 없음) · T_LIMITS · URGENT · UPDATE · DQ_ALT(구별 질문·검사가 지정 대안을 겨냥) · DQ_NONE(구별 항목 없어야 함)
      · CONSIST(설명 논증 상태 = 판단 상태)
전체 과정 성공 = 그 사례의 모든 정답 모듈 통과."""
from __future__ import annotations

import json
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
from jv import pipeline as P  # noqa: E402
import ctrl_cases as CC  # noqa: E402
from ctrl_cases import CP, CTPA, PROB, A1C, FPG, R_A1C, R_FPG, R_CP, J_, C, PE_T, T2D_T, code  # noqa: E402


def extra_cases():
    L = []

    def add(name, case, **g):
        L.append({"type": "D", "name": name, "case": case, "gold": g})
    add("d1 PE 의심·흉통만 — MI 감별(지침) + 구별 항목이 MI 를 겨냥", C("d1", J_(PE_T, reasons=[R_CP()]), [CP()]),
        alt_inc=["MM:MYOCARDIAL_INFARCTION"], dq_alt=["MM:MYOCARDIAL_INFARCTION"], states_inc=["SUPPORTED"])
    add("d3 T2D 확정·기준 충족 — 대안·구별 항목 불필요", C("d3", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]), [A1C(), FPG()]),
        alt_supported_none=True, dq_none=True, q_empty=True, test_empty=True, states_inc=["SUPPORTED"])
    add("d4 PE 확정(CTPA+확률 높음) + LVEF 30 + 심부전 징후 — 심부전 동반 검토", C("d4", J_(PE_T, "CONFIRMED", [R_CP()]),
                                                                 [PROB("HIGH"), CTPA("SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), code("OBS:LVEF", 30, name="LVEF"), code("MM:HEART_FAILURE_SIGNS", name="HF signs")]),
        comorb_inc=["MM:HEART_FAILURE"], states_inc=["SUPPORTED"])
    return L


def checks(o, g, upd=None):
    R = {}
    S = set(o["states"])
    if "states_inc" in g or "states_exc" in g:
        miss = [s for s in g.get("states_inc", []) if s not in S]
        bad = [s for s in g.get("states_exc", []) if s in S]
        R["STATE"] = (not miss and not bad, {"got": sorted(S), "missing": miss, "forbidden": bad})
    if "cited" in g:
        got = [c["status"] for c in o["cited_fact_checks"]]
        R["CITED"] = (got == g["cited"], {"got": got, "want": g["cited"]})
    rc = {r["code"] for r in o["reasons"]}
    if "reasons_inc" in g or "reasons_exc" in g:
        miss = [x for x in g.get("reasons_inc", []) if x not in rc]
        bad = [x for x in g.get("reasons_exc", []) if x in rc]
        R["REASON"] = (not miss and not bad, {"got": sorted(rc), "missing": miss, "forbidden": bad})
    ab = [a for a in o["alternatives"] + o["comorbidity"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
    if "alt_inc" in g:
        R["ALT"] = (all(x in {a["disease"] for a in ab} for x in g["alt_inc"]), {"got": [a["disease"] for a in ab]})
    if "comorb_inc" in g:
        cm = {a["disease"] for a in o["comorbidity"]}
        R["COMORB"] = (all(x in cm for x in g["comorb_inc"]), {"got": sorted(cm)})
    if g.get("alt_supported_none"):
        R["ALT_NOISE"] = (not ab, {"got": [a["disease"] for a in ab]})
    qk = [(q.get("leaf") or "") + "|" + (q.get("key") or "") for q in o["questions"]]
    if "q_inc" in g:
        R["QUESTION"] = (all(any(x in k for k in qk) for x in g["q_inc"]), {"got": qk})
    if g.get("q_empty"):
        R["Q_EMPTY"] = (not o["questions"] and not o["distinguishing_questions"], {"got": qk, "dq": [q["item"] for q in o["distinguishing_questions"]]})
    if "rec_inc" in g:
        rk = [r.get("key") or "" for r in o["record_checks"]]
        R["RECORD"] = (all(any(x in k for k in rk) for x in g["rec_inc"]), {"got": rk})
    tid = [t["id"] for t in o["tests"]]
    if "test_inc" in g or "test_exc" in g:
        miss = [x for x in g.get("test_inc", []) if x not in tid]
        bad = [x for x in g.get("test_exc", []) if x in tid]
        R["TEST"] = (not miss and not bad, {"got": tid, "missing": miss, "forbidden": bad})
    if g.get("test_empty"):
        R["T_EMPTY"] = (not tid and not o["distinguishing_tests"], {"got": tid, "dt": [t["id"] for t in o["distinguishing_tests"]]})
    if g.get("test_limits"):
        R["T_LIMITS"] = (bool([l for t in o["tests"] for l in t["limits"]]), {})
    if "urgent" in g:
        R["URGENT"] = (bool(o["urgent"]) == g["urgent"], {"got": [u["id"] for u in o["urgent"]]})
    if "dq_alt" in g:
        tg = {q["alt"] for q in o["distinguishing_questions"]} | {t["alt"] for t in o["distinguishing_tests"]}
        R["DQ_ALT"] = (all(x in tg for x in g["dq_alt"]), {"got": sorted(tg)})
    if g.get("dq_none"):
        R["DQ_NONE"] = (not o["distinguishing_questions"] and not o["distinguishing_tests"], {})
    R["CONSIST"] = (o["argument"]["consistent_with_state"], {"arg_states": o["states_by_algorithm"].get(P.EXPLAIN_ALGO), "states": o["states"]})
    if upd is not None:
        u = g["update"]
        new = upd["updated"]
        ok = all(s in new["states"] for s in u.get("states_inc", []))
        if u.get("crit_after") is not None:
            ok = ok and new["sufficiency"]["criteria_state"] == u["crit_after"]
        if u.get("refuted_after") is not None:
            ok = ok and bool(new["sufficiency"]["refuted"]) == u["refuted_after"]
        ok = ok and upd["previous"]["states"] == o["states"]
        R["UPDATE"] = (ok, {"after": new["states"], "crit": new["sufficiency"]["criteria_state"]})
    return R


def main():
    t0 = time.time()
    L = [c for c in CC.cases() if not c["gold"].get("premise_invalid")] + extra_cases()
    alt_mode = sys.argv[2] if len(sys.argv) > 2 else "B19"
    rows, agg, full = [], defaultdict(lambda: [0, 0]), [0, 0]
    for item in L:
        g = item["gold"]
        try:
            o = P.run2(item["case"], alt_mode=alt_mode)
            upd = P.update2(item["case"], o, g["update"]["obs"], CC.RV, alt_mode=alt_mode) if "update" in g else None
            R, err = checks(o, g, upd), None
        except Exception:  # noqa: BLE001
            R, err, o = {}, traceback.format_exc()[-1500:], None
        for m, (ok, _d) in R.items():
            agg[m][0] += int(ok)
            agg[m][1] += 1
        okall = bool(R) and err is None and all(ok for m, (ok, _) in R.items() if m != "CONSIST")   # CONSIST = 알고리즘 간 일치(정답 아님) — 별도 보고
        full[0] += int(okall)
        full[1] += 1
        rows.append({"type": item["type"], "name": item["name"], "error": err, "checks": {m: {"ok": ok, **d} for m, (ok, d) in R.items()},
                     "n_alt_AB": len([a for a in (o or {}).get("alternatives", []) + (o or {}).get("comorbidity", []) if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]) if o else None,
                     "n_shared_only": (o or {}).get("shared_only_count"), "n_q": len((o or {}).get("questions", [])) if o else None,
                     "n_dq": len((o or {}).get("distinguishing_questions", [])) if o else None, "n_tests": len((o or {}).get("tests", [])) if o else None,
                     "n_dt": len((o or {}).get("distinguishing_tests", [])) if o else None})
        print(f"[{time.time() - t0:.0f}s] {item['type']} {item['name'][:30]} {'OK' if okall else 'FAIL'}", flush=True)
    tag = sys.argv[1] if len(sys.argv) > 1 else "ctrl2"
    res = {"n": len(L), "alt_mode": alt_mode, "module_pass": {m: {"pass": a[0], "n": a[1]} for m, a in agg.items()}, "full_process": {"pass": full[0], "n": full[1]},
           "rows": rows, "sec": round(time.time() - t0, 1), "note": "자체 개발 시험 — 개발 평가"}
    (H / "outputs" / f"{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    md = [f"# JV v0.2 run2 통제 평가({tag}, 대안 모드 {alt_mode}) — 사례 {len(L)}", "", "| 모듈 | 통과 |", "|---|---|"]
    md += [f"| {m} | {a[0]}/{a[1]} |" for m, a in sorted(agg.items())]
    md += ["", f"전체 과정: {full[0]}/{full[1]}", "",
           f"출력 양(사례 평균): A/B 대안 {sum(r['n_alt_AB'] or 0 for r in rows)/len(rows):.2f} · 공통 소견만 후보 {sum(r['n_shared_only'] or 0 for r in rows)/len(rows):.1f} · 현재 검증 질문 {sum(r['n_q'] or 0 for r in rows)/len(rows):.2f} · 구별 질문 {sum(r['n_dq'] or 0 for r in rows)/len(rows):.2f} · 현재 검사 {sum(r['n_tests'] or 0 for r in rows)/len(rows):.2f} · 구별 검사 {sum(r['n_dt'] or 0 for r in rows)/len(rows):.2f}",
           "", "## 실패", ""]
    for r in rows:
        bad = {m: c for m, c in r["checks"].items() if not c["ok"]}
        if bad or r["error"]:
            md.append(f"- {r['type']} {r['name']}: " + ("오류 " + r["error"].splitlines()[-1] if r["error"] else json.dumps(bad, ensure_ascii=False)[:400]))
    (H / "docs" / f"{tag.upper()}_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()

"""85회차 질문·검사 정책 비교(지시 9·17절 연구 질문 4·5) — T0 기존 동시 나열 · T1 단순 단계 · T2 경로 기반 · T3 경로+양방향 구별.
정답 = 84회차에 고정한 자체 개발 정답(cases84 개발 18 · cases84_holdout 보류 10 — 보류 사례는 84회차에 이미 노출: 독립 검증 아님, 개발 평가).
채점 = tools/eval84.score_case 그대로(85회차에서 정답·채점 규칙 무수정) + 85회차 추가 측정:
  · T3 가 T2 보다 더 낸 항목(질문·활성 새 검사)이 실제로 해결하는 문제: 구별 가치(discriminates) · 지침 감별 확인 수단 · 동반 질환 독립 근거 · 없음
  · 출력 계약 위반(jv/contract85) — 정책별
사용: python eval85/eval_policies85.py <태그> [holdout]  → outputs/<태그>.json · docs/<태그>_TABLES.md"""
import json
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

H = Path(__file__).resolve().parents[1]
for p in (H, H / "tests", H / "tools"):
    sys.path.insert(0, str(p))
from jv import acquire as AQ, bidir as B, contract85 as CT, explain85 as X, pipeline as P  # noqa: E402
import eval84 as E84  # noqa: E402
import policy_score86 as PS86  # noqa: E402

ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")
POL = ("T0", "T1", "T2", "T3")


def items_of(pl):
    q = {str(x.get("key") or x.get("label")) for x in pl["questions"]}
    t = {str(x.get("key")) for x in pl["tests"] if x["test_status"] in ACTIVE and x.get("kind", "NEW_TEST_REVIEW") == "NEW_TEST_REVIEW"}
    return q, t


def extra_value(pl3, an, extra_keys):
    """T3 추가 항목 → 해결 가치 분류(항목 단위)."""
    bykey = {it["key"]: it for it in an.get("items") or []}
    out = {}
    for k in extra_keys:
        labs, disc, tool, comorb = set(), False, False, False
        for pr in (bykey.get(k) or {}).get("pairs") or []:
            d = pr["D3"]
            labs |= set(d["labels"])
            disc |= bool(d.get("discriminates"))
            tool |= "GUIDELINE_DIFFERENTIAL_TOOL" in d["labels"]
            comorb |= pr.get("role") == "B_COMORBIDITY_REVIEW" and bool(set(d["labels"]) & {"ALT_INDEPENDENT_SUPPORT", "COEXISTENCE_REVIEW", "VERIFIED_FAVORS_ALT", "EXCLUDES_ALT"})
        addr = []
        for x in pl3["questions"] + pl3["tests"]:
            if str(x.get("key")) == k:
                addr += x.get("addresses") or []
        out[k] = ("DISCRIMINATES" if disc else "GUIDELINE_TOOL" if tool else "COMORBIDITY_INDEPENDENT" if comorb else
                  "CURRENT_JUDGMENT" if [a for a in addr if not a.startswith(("DISC:", "COMORB:"))] else "NO_VERIFIED_VALUE")
    return out


def main():
    tag = sys.argv[1]
    hold = "holdout" in sys.argv[2:]
    if hold:
        import cases84_holdout as GH
        cases = GH.full_cases()
    else:
        import cases84 as G
        cases = G.full_cases()
    agg = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    full = defaultdict(lambda: [0, 0])
    eff = defaultdict(lambda: defaultdict(float))
    xv = defaultdict(int)
    contract = defaultdict(int)
    strict_counts = defaultdict(lambda: defaultdict(int))
    rows = []
    t0 = time.time()
    for item in cases:
        g = item["gold"]
        row = {"type": item["type"], "name": item["name"], "policies": {}}
        active_policy = None
        try:
            o = P.run2(item["case"])
            led = o["_ledger"]
            has = bool(((led.get("criteria") or [{}])[0]).get("disease"))
            alts = [a for a in o.get("_alts_full") or [] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
            an = B.analyze(item["case"], led, alts) if has else {"items": []}
            plans = {}
            for pol in POL:
                active_policy = pol
                pl = AQ.plan(item["case"], o, pol, an=an if pol == "T3" else None)
                plans[pol] = pl
                R = E84.score_case(o, pl, g)
                violations = CT.check_all(item["case"], o, pl, an)
                claims = X.claims(o, an, pl)
                claim_errors = X.check_claims(claims, o, an, pl)
                strict = PS86.score_policy(o, pl, g, claim_errors=claim_errors, contract_violations=violations)
                if "update" in g:
                    u = g["update"]
                    up = P.update2(item["case"], o, u["obs"], u["review_at"])
                    c2 = dict(item["case"], observations=list(item["case"]["observations"]) + [dict(x, origin="REAL_FOLLOWUP") for x in u["obs"]], review_at=u["review_at"])
                    pl2 = AQ.plan(c2, up["updated"], pol)
                    ok = True
                    if "crit_after" in u:
                        ok &= up["updated"]["sufficiency"]["criteria_state"] == u["crit_after"]
                    if "states_req" in u:
                        ok &= all(x in up["updated"]["states"] for x in u["states_req"])
                    if u.get("t_none_active"):
                        ok &= not [t for t in pl2["tests"] if t["test_status"] in ACTIVE and t.get("kind", "NEW_TEST_REVIEW") == "NEW_TEST_REVIEW"]
                    if "problems_req" in u and pol != "T0":
                        ok &= all(x in {p["id"] for p in pl2["problems"]} for x in u["problems_req"])
                    R["UPDATE"] = ok
                for m, ok in R.items():
                    agg[pol][m][0] += int(ok)
                    agg[pol][m][1] += 1
                allok = bool(R) and all(R.values())
                full[pol][0] += int(allok)
                full[pol][1] += 1
                q, t = items_of(pl)
                eff[pol]["items"] += len(q) + len(t)
                eff[pol]["new_tests"] += len(t)
                if pol != "T0":
                    v = CT.check_plan(pl, an if pol == "T3" else None, item["case"], led)
                    contract[pol] += len(v)
                row["policies"][pol] = {"legacy_partial_checks": R, "legacy_all": allok, "strict": strict, "questions": sorted(q), "tests": sorted(t)}
                strict_counts[pol][strict["case"]] += 1
                active_policy = None
            q2, t2 = items_of(plans["T2"])
            q3, t3 = items_of(plans["T3"])
            extra = sorted((q3 | t3) - (q2 | t2))
            ev = extra_value(plans["T3"], an, extra)
            for k, c in ev.items():
                xv[c] += 1
            row["t3_extra"] = ev
            row["t3_fixes_t2_fail"] = [m for m in row["policies"]["T3"]["legacy_partial_checks"] if row["policies"]["T3"]["legacy_partial_checks"][m] and not row["policies"]["T2"]["legacy_partial_checks"].get(m, True)]
            row["t3_breaks_t2_pass"] = [m for m in row["policies"]["T2"]["legacy_partial_checks"] if row["policies"]["T2"]["legacy_partial_checks"][m] and not row["policies"]["T3"]["legacy_partial_checks"].get(m, True)]
        except Exception as exc:  # noqa: BLE001
            row["error"] = type(exc).__name__
            row["strict_error_policy"] = active_policy
        rows.append(row)
        print(item["name"][:40], " ".join(f"{p}:{'OK' if row['policies'].get(p, {}).get('legacy_all') else 'X'}" for p in POL), flush=True)
    n = len(rows)
    per_case = {}
    for p in POL:
        measured = [r["policies"][p] for r in rows if p in r["policies"]]
        count = len(measured)
        per_case[p] = {
            "n_expected": n,
            "n_measured": count,
            "n_missing": n - count,
            "coverage": count / n if n else None,
            "items": round(sum(len(v["questions"]) + len(v["tests"]) for v in measured) / count, 2) if count else None,
            "new_tests": round(sum(len(v["tests"]) for v in measured) / count, 2) if count else None,
        }
    out = {"note": "자체 개발 시험 — 정답·알고리즘 작성자 동일(Claude). 보류 사례는 84회차 노출(개발 평가).", "holdout": hold, "n": n,
           "legacy_all_items": {p: {"pass": full[p][0], "n": full[p][1]} for p in POL},
           "strict_case_counts": {p: {"n_expected": n, "n_scored": sum(strict_counts[p].values()),
                                      "n_error": sum(r.get("strict_error_policy") == p for r in rows),
                                      "n_not_run": n - sum(strict_counts[p].values()) - sum(r.get("strict_error_policy") == p for r in rows),
                                      "verdicts": dict(strict_counts[p])} for p in POL},
           "agg": {p: {m: {"pass": a[0], "n": a[1]} for m, a in agg[p].items()} for p in POL},
           "per_case": per_case,
           "t3_extra_items_value": dict(xv), "contract_violations": dict(contract),
           "t3_fixes_t2_fail_cases": sum(1 for r in rows if r.get("t3_fixes_t2_fail")), "t3_breaks_t2_pass_cases": sum(1 for r in rows if r.get("t3_breaks_t2_pass")),
           "errors": sum(1 for r in rows if r.get("error")), "sec": round(time.time() - t0), "rows": rows}
    (H / "outputs" / f"{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    mods = sorted({m for d in agg.values() for m in d})
    md = [f"# 85회차 질문·검사 정책 비교 — {tag}{' (보류 사례 · 84회차 노출)' if hold else ' (개발 사례)'}", "", "자체 개발 시험(정답·알고리즘 작성자 동일). 임상 검증 아님.", "",
          "| 항목 | " + " | ".join(POL) + " |", "|---|" + "---|" * len(POL)]
    md += [f"| {m} | " + " | ".join(f"{agg[p][m][0]}/{agg[p][m][1]}" if agg[p][m][1] else "—" for p in POL) + " |" for m in mods]
    md += [f"| 기존 부분 평가 항목 동시 만족 (임상 전체 성공 아님) | " + " | ".join(f"{full[p][0]}/{full[p][1]}" for p in POL) + " |",
           f"| 사례당 확인 항목 | " + " | ".join(str(out['per_case'][p].get('items')) for p in POL) + " |",
           f"| 사례당 활성 새 검사 | " + " | ".join(str(out['per_case'][p].get('new_tests')) for p in POL) + " |",
           f"| 부담 측정 사례 / 전체 사례 | " + " | ".join(f"{out['per_case'][p]['n_measured']}/{out['per_case'][p]['n_expected']}" for p in POL) + " |",
           f"| 출력 계약 위반 | — | " + " | ".join(str(contract.get(p, 0)) for p in POL[1:]) + " |", "",
           "## T3 가 T2 보다 더 낸 항목의 해결 가치(항목 수)", "", "| 분류 | 수 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(xv.items())]
    md += ["", f"T3 가 T2 실패 항목을 고친 사례 {out['t3_fixes_t2_fail_cases']} · T3 가 T2 통과 항목을 깨뜨린 사례 {out['t3_breaks_t2_pass_cases']} · 오류 {out['errors']}"]
    (H / "docs" / f"{tag.upper()}_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()

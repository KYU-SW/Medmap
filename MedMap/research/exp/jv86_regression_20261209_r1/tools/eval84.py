"""84회차 평가: (1) 양방향 구별 D0–D3 (2) 전체 사례 × 질문·검사 정책 T0–T3 (3) 대안 후보 E0–E3. 자체 개발 시험(정답 = tests/cases84.py, 실행 전 정의).
출력: outputs/<tag>.json · docs/<TAG>_TABLES.md. 사용: python -I tools/eval84.py <tag> [part…]"""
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
from jv import acquire as AQ, bidir as B, differential as DF, pipeline as P  # noqa: E402
import cases84 as G  # noqa: E402

ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")


# ---------------- (1) D0–D3 ----------------
def eval_bidir():
    rows, agg = [], defaultdict(lambda: [0, 0])
    cache = {}
    for g in G.bidir_gold():
        cid = g["case"]["case_id"]
        if cid not in cache:
            o = P.run2(g["case"])
            alts = [a for a in o["_alts_full"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
            cache[cid] = (o, B.analyze(g["case"], o["_ledger"], alts), B.d0_items(g["case"], o["_ledger"], o["states"], alts))
        o, an, d0 = cache[cid]
        it = next((x for x in an["items"] if x["key"] == g["key"]), None)
        pr = next((p for p in (it or {}).get("pairs", []) if p["alt"] == g["alt"]), None)
        # D0: 기존 출력에 키(또는 그 조건 이름)가 있으면 '대안 쪽 구별 근거'로 제시한 것으로 간주
        d0_hit = any((q.get("leaf") and q["leaf"] in g["key"]) or (q.get("cid") and q["cid"] in g["key"]) or (q.get("item") and str(q.get("item")) in g["key"]) for q in d0 if q.get("alt") == g["alt"])
        lab = {"D0": (["FAVORS_ALT"] if d0_hit else []), "D0_disc": "STRONG" if d0_hit else "NONE"}
        for d in ("D1", "D2", "D3"):
            if pr is None:
                lab[d], lab[d + "_disc"] = ["NOT_PRESENTED"], "NONE"
            elif d == "D2":
                s = pr["D2"]["status"]
                lab[d], lab[d + "_disc"] = ([s] if s.startswith("FAVORS") else []), ("STRONG" if s.startswith("FAVORS") else "NONE")
            else:
                lab[d], lab[d + "_disc"] = pr[d]["labels"], pr[d]["discrimination"]
        res = {}
        for d in ("D0", "D1", "D2", "D3"):
            got = set(lab[d])
            ok = all(x in got for x in g["req"]) and not (got & set(g["forb"])) and lab[d + "_disc"] not in g.get("disc_forb", [])
            res[d] = ok
            agg[d][0] += int(ok)
            agg[d][1] += 1
        rows.append({"case": cid, "alt": g["alt"], "key": g["key"], "why": g["why"], "labels": lab, "pass": res})
    return rows, agg


# ---------------- (2) 전체 사례 × T0–T3 ----------------
def _names(t):
    return " ".join(t.get("names") or [t.get("name") or t.get("id") or t.get("key") or ""]) + " " + " ".join(t.get("keys") or [str(t.get("key") or "")])


def score_case(o, pl, g):
    R = {}
    S = set(o["states"])
    if "states_req" in g or "states_forb" in g:
        R["STATE"] = all(x in S for x in g.get("states_req", [])) and not (S & set(g.get("states_forb", [])))
    ab = {a["disease"]: a["role"] for a in o["alternatives"] + o["comorbidity"]}
    abAB = {d for d, r in ab.items() if r in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")}
    if "alt_req" in g:
        R["ALT"] = all(x in abAB for x in g["alt_req"])
    if "alt_forb" in g:
        R["ALT_NOISE"] = not (abAB & set(g["alt_forb"]))
    if "comorb_req" in g:
        R["COMORB"] = all(ab.get(x) == "B_COMORBIDITY_REVIEW" for x in g["comorb_req"])
    if "role_forb" in g:
        R["ROLE"] = all(ab.get(d) != r for d, r in g["role_forb"].items())
    if "cand_req" in g:
        allc = set(ab) | {a["disease"] for a in o.get("_alts_full") or []}
        R["CAND"] = all(x in allc for x in g["cand_req"])
    if pl is None:
        return R
    qk = [str(q.get("key") or q.get("leaf") or q.get("item") or "") for q in pl["questions"]]
    if "q_req" in g:
        R["Q_REQ"] = all(any(x in k for k in qk) for x in g["q_req"])
    if "q_method" in g:
        R["Q_METHOD"] = all(any(x in str(q.get("key")) and q.get("method_q") == m for q in pl["questions"]) for x, m in g["q_method"].items())
    if g.get("q_none_new"):
        R["Q_NONE"] = not [q for q in pl["questions"] if q.get("method_q") == "Q1"]
    if "q_first" in g:
        R["Q_FIRST"] = bool(pl["questions"]) and g["q_first"] in str(pl["questions"][0].get("key"))
    T = pl["tests"]
    if "t_status" in g:
        R["T_STATUS"] = all(any(n in _names(t) and t["test_status"] in ok for t in T) for n, ok in g["t_status"].items())
    if "t_forb_active" in g:
        R["T_FORB"] = not [t for t in T if t["test_status"] in ACTIVE and any(n in _names(t) for n in g["t_forb_active"])]
    if g.get("t_none_active"):
        R["T_NONE"] = not [t for t in T if t["test_status"] in ACTIVE and t.get("kind", "NEW_TEST_REVIEW") == "NEW_TEST_REVIEW"]
    pids = {p["id"] for p in pl.get("problems") or []}
    if "problems_req" in g and pl.get("problems") is not None and pl["policy"] != "T0":
        R["PROB_REQ"] = all(x in pids for x in g["problems_req"])
    if "problems_forb" in g and pl["policy"] != "T0":
        R["PROB_FORB"] = not (pids & set(g["problems_forb"]))
    return R


def eval_full(policies=("T0", "T1", "T2", "T3"), cases=None):
    rows, agg, full = [], defaultdict(lambda: defaultdict(lambda: [0, 0])), defaultdict(lambda: [0, 0])
    eff = defaultdict(lambda: defaultdict(float))
    for item in (cases if cases is not None else G.full_cases()):
        g = item["gold"]
        row = {"type": item["type"], "name": item["name"], "policies": {}}
        try:
            t0 = time.time()
            o = P.run2(item["case"])
            t_run = time.time() - t0
            upd = None
            if "update" in g:
                u = g["update"]
                up = P.update2(item["case"], o, u["obs"], u["review_at"])
                upd = up["updated"]
            for pol in policies:
                t1 = time.time()
                pl = AQ.plan(item["case"], o, pol)
                R = score_case(o, pl, g)
                if upd is not None:
                    c2 = dict(item["case"], observations=list(item["case"]["observations"]) + [dict(x, origin="REAL_FOLLOWUP") for x in g["update"]["obs"]], review_at=g["update"]["review_at"])
                    pl2 = AQ.plan(c2, upd, pol)
                    u = g["update"]
                    ok = True
                    if "crit_after" in u:
                        ok &= upd["sufficiency"]["criteria_state"] == u["crit_after"]
                    if "states_req" in u:
                        ok &= all(x in upd["states"] for x in u["states_req"])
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
                n_new = len([t for t in pl["tests"] if t["test_status"] in ACTIVE and t.get("kind", "NEW_TEST_REVIEW") == "NEW_TEST_REVIEW"])
                eff[pol]["items"] += len(pl["questions"]) + n_new
                eff[pol]["new_tests"] += n_new
                eff[pol]["sec"] += t_run + (time.time() - t1)
                row["policies"][pol] = {"checks": R, "all": allok, "n_q": len(pl["questions"]), "n_new_tests_active": n_new,
                                        "tests": [(t.get("names") or [t.get("name")])[0] if (t.get("names") or t.get("name")) else t.get("key") for t in pl["tests"]][:8],
                                        "test_status": [t["test_status"] for t in pl["tests"]][:8], "questions": [q.get("key") or q.get("label") for q in pl["questions"]][:8]}
            row["states"] = o["states"]
        except Exception:  # noqa: BLE001
            row["error"] = traceback.format_exc()[-1500:]
        rows.append(row)
        print(f"{item['type']} {item['name'][:30]} " + " ".join(f"{p}:{'OK' if row['policies'].get(p, {}).get('all') else 'X'}" for p in policies), flush=True)
    n = len(rows)
    return rows, agg, full, {p: {k: round(v / n, 2) for k, v in d.items()} for p, d in eff.items()}


# ---------------- (3) E0–E3 ----------------
def eval_alt_modes():
    items = [c for c in G.full_cases() if any(k in c["gold"] for k in ("alt_req", "alt_forb", "comorb_req", "role_forb", "cand_req"))]
    res = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    sizes = defaultdict(list)
    for item in items:
        g = item["gold"]
        o = P.run2(item["case"], alt_mode="B19")
        led = o["_ledger"]
        e0 = set(DF.candidates(item["case"], led, "LIST"))
        e1 = set(DF.candidates(item["case"], led, "B19"))
        alts = o["_alts_full"]
        ab = {a["disease"] for a in alts if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")}
        dlist = {a["disease"] for a in alts if a["role"] == "D_KNOWLEDGE_LIMITED"}
        an = B.analyze(item["case"], led, [a for a in alts if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")])
        strong = {p["alt"] for it in an["items"] for p in it["pairs"] if p["D1"]["discrimination"] == "STRONG"}
        comorb = {a["disease"] for a in alts if a["role"] == "B_COMORBIDITY_REVIEW"}
        e2 = ab | dlist
        e3 = (ab & (strong | comorb)) | dlist
        for name, pres in (("E0", e0), ("E1", e1), ("E2", e2), ("E3", e3)):
            sizes[name].append(len(pres))
            if "alt_req" in g:
                res[name]["REQ"][0] += int(all(x in pres for x in g["alt_req"]))
                res[name]["REQ"][1] += 1
            if "comorb_req" in g:
                res[name]["COMORB_PRESENT"][0] += int(all(x in pres for x in g["comorb_req"]))
                res[name]["COMORB_PRESENT"][1] += 1
            if "alt_forb" in g:
                res[name]["NOISE_FREE"][0] += int(not (pres & set(g["alt_forb"])))
                res[name]["NOISE_FREE"][1] += 1
            if "cand_req" in g:
                res[name]["OUTSIDE_FOUND"][0] += int(all(x in pres for x in g["cand_req"]))
                res[name]["OUTSIDE_FOUND"][1] += 1
    return res, {k: round(sum(v) / len(v), 1) for k, v in sizes.items()}


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else "eval84"
    parts = sys.argv[2:] or ["bidir", "full", "alt"]
    out, md = {"note": "자체 개발 시험 — 정답·알고리즘 작성자 동일(Claude), 임상 전문가 정답 아님"}, [f"# 84회차 평가({tag}) — 자체 개발 시험", ""]
    t0 = time.time()
    if "bidir" in parts:
        rows, agg = eval_bidir()
        out["bidir"] = {"rows": rows, "agg": {k: {"pass": v[0], "n": v[1]} for k, v in agg.items()}}
        md += ["## 양방향 구별 D0–D3(관측 × 질환 쌍 정답)", "", "| 방식 | 통과 |", "|---|---|"] + [f"| {k} | {v[0]}/{v[1]} |" for k, v in agg.items()] + [""]
        md += [f"- {r['case']} {r['alt']} {r['key']}: " + " · ".join(f"{d}={'O' if r['pass'][d] else 'X'} {r['labels'][d]}" for d in ("D0", "D1", "D2", "D3")) for r in rows] + [""]
    if "full" in parts or "holdout" in parts:
        if "holdout" in parts:
            import cases84_holdout as GH
            rows, agg, full, eff = eval_full(cases=GH.full_cases())
            md.append("**보류 사례(규칙 고정 후 1회 실행)**")
        else:
            rows, agg, full, eff = eval_full()
        out["full"] = {"rows": rows, "agg": {p: {m: {"pass": a[0], "n": a[1]} for m, a in d.items()} for p, d in agg.items()},
                       "all_items": {p: {"pass": v[0], "n": v[1]} for p, v in full.items()}, "efficiency_per_case": eff}
        mods = sorted({m for d in agg.values() for m in d})
        md += ["## 전체 사례 × 질문·검사 정책 T0–T3", "", "| 항목 | " + " | ".join(agg) + " |", "|---|" + "---|" * len(agg)]
        md += [f"| {m} | " + " | ".join(f"{agg[p][m][0]}/{agg[p][m][1]}" if agg[p][m][1] else "—" for p in agg) + " |" for m in mods]
        md += [f"| 모든 평가 가능 항목 동시 만족 | " + " | ".join(f"{full[p][0]}/{full[p][1]}" for p in agg) + " |",
               f"| 사례당 확인 항목(질문+활성 새 검사) | " + " | ".join(str(eff[p]["items"]) for p in agg) + " |",
               f"| 사례당 활성 새 검사(현재·조건부) | " + " | ".join(str(eff[p]["new_tests"]) for p in agg) + " |",
               f"| 사례당 실행 초 | " + " | ".join(str(eff[p]["sec"]) for p in agg) + " |", ""]
        for r in rows:
            if r.get("error"):
                md.append(f"- {r['type']} {r['name']}: 오류 {r['error'].splitlines()[-1]}")
                continue
            bad = {p: [m for m, ok in d["checks"].items() if not ok] for p, d in r["policies"].items()}
            if any(bad.values()):
                md.append(f"- {r['type']} {r['name']}: " + "; ".join(f"{p} 실패 {v}" for p, v in bad.items() if v))
        md.append("")
    if "alt" in parts:
        res, sizes = eval_alt_modes()
        out["alt_modes"] = {"res": {k: {m: {"pass": a[0], "n": a[1]} for m, a in d.items()} for k, d in res.items()}, "mean_presented": sizes}
        md += ["## 대안 후보 E0–E3", "", "| 방식 | 필수 대안 | 동반 질환 포함 | 근거 없는 대안 없음 | 10개 밖 출처 있는 후보 | 사례당 제시 수 |", "|---|---|---|---|---|---|"]
        for k in ("E0", "E1", "E2", "E3"):
            d = res[k]
            md.append(f"| {k} | " + " | ".join(f"{d[m][0]}/{d[m][1]}" if d[m][1] else "—" for m in ("REQ", "COMORB_PRESENT", "NOISE_FREE", "OUTSIDE_FOUND")) + f" | {sizes.get(k)} |")
    out["sec"] = round(time.time() - t0, 1)
    (H / "outputs" / f"{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    (H / "docs" / f"{tag.upper()}_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()

"""판단 타당성 알고리즘 비교(V0–V6) — 같은 근거 장부·같은 정답(자체 개발 시험).
출력: outputs/validity_eval.json · docs/VALIDITY_TABLES.md(결과에서 생성).
채점(지시 11절): 필수 상태 존재 · 금지 상태 부재 · (정의된 경우) 허용 집합 밖 상태 부재 — 셋 다 만족해야 '상태 정답'.
인용 근거만의 단계 상태 · 특이성(D3) · 근거 가치 분류 · 독립 단위 수는 별도 항목.
"""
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
from jv import pipeline as P, validity as V  # noqa: E402
import validity_cases as VC  # noqa: E402


def score_states(got, g, req_key="req", forb_key="forb", allowed_key="allowed"):
    """반환 (정답 여부, 상세). 정답 필드가 없으면 None."""
    if not any(k in g for k in (req_key, forb_key, allowed_key)):
        return None, None
    S = set(got or [])
    miss = [s for s in g.get(req_key, []) if s not in S]
    bad = [s for s in g.get(forb_key, []) if s in S]
    extra = sorted(S - set(g[allowed_key]) - {"NO_CITED_REASON"}) if allowed_key in g else []
    return (not miss and not bad and not extra), {"got": sorted(S), "missing": miss, "forbidden": bad, "outside_allowed": extra}


def evaluate(items, algos=V.ALGOS):
    rows, agg = [], defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for it in items:
        g = it["gold"]
        row = {"name": it["name"], "set": it["set"], "algos": {}, "error": None}
        try:
            o = P.run(it["case"], light=True)
            led, ls = o["_ledger"], o["sufficiency"]["leaf_states"]
            cl = P.cited_only_ledger(it["case"], led)
            r = V.assess(led, ls, o["states"], algos, cited=cl)
        except Exception:  # noqa: BLE001
            row["error"] = traceback.format_exc()[-1200:]
            rows.append(row)
            for a in algos:
                agg[(it["set"], a)]["STATE"][1] += 1
            continue
        ev = r["B_evidence"]
        for a in algos:
            c = r["C"][a]
            res = {}
            ok, d = score_states(c["states"], g)
            if ok is not None:
                res["STATE"] = (ok, d)
            if a != "V0" and ("cited_req" in g or "cited_forb" in g):
                ok2, d2 = score_states(c.get("cited_only_states"), g, "cited_req", "cited_forb", "_none")
                res["CITED_REASONING"] = (ok2, d2)
            if "d3" in g and a in ("V4", "V6"):
                res["D3"] = (r["D3"]["flag"] == g["d3"], r["D3"])
            for m, (okm, _d) in res.items():
                agg[(it["set"], a)][m][0] += int(bool(okm))
                agg[(it["set"], a)][m][1] += 1
            row["algos"][a] = {m: {"ok": bool(okm), "detail": dd} for m, (okm, dd) in res.items()}
            row["algos"][a]["trace"] = c.get("trace")
        # 알고리즘 공통(B): 근거 가치·독립 단위
        if "value" in g:
            byname = defaultdict(set)
            for e in ev:
                byname[e["name"]].add(e["value_class"])
            vok = all(byname.get(n) and byname[n] <= set(ok_) for n, ok_ in g["value"].items())
            row["value"] = {"ok": vok, "got": {n: sorted(byname.get(n, [])) for n in g["value"]}}
            agg[(it["set"], "B")]["VALUE"][0] += int(vok)
            agg[(it["set"], "B")]["VALUE"][1] += 1
        if "units" in g:
            cnt = defaultdict(int)
            for e in ev:
                cnt[e["name"]] += 1
            uok = all(cnt.get(n, 0) == k for n, k in g["units"].items())
            row["units"] = {"ok": uok, "got": {n: cnt.get(n, 0) for n in g["units"]}}
            agg[(it["set"], "B")]["UNITS"][0] += int(uok)
            agg[(it["set"], "B")]["UNITS"][1] += 1
        row["evidence"] = [{k: e[k] for k in ("name", "value_class", "guideline_roles", "b19_category")} | {"lr": (e.get("stat") or {}).get("lr_pos"), "ci": (e.get("stat") or {}).get("lr_pos_ci")} for e in ev]
        rows.append(row)
    return rows, agg


def main():
    t0 = time.time()
    items = VC.cases() + VC.ctrl_as_validity()
    rows, agg = evaluate(items)
    out = {"n": len(items), "rows": rows, "agg": {f"{s}|{a}": {m: {"pass": v[0], "n": v[1]} for m, v in d.items()} for (s, a), d in agg.items()},
           "sec": round(time.time() - t0, 1), "note": "자체 개발 시험 — 정답 작성자와 알고리즘 작성자 동일(Claude). 임상 전문가 정답 아님."}
    tag = sys.argv[1] if len(sys.argv) > 1 else "validity_eval"
    (H / "outputs" / f"{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    md = [f"# 판단 타당성 알고리즘 비교 — 사례 {len(items)}(VALIDITY {sum(1 for i in items if i['set']=='VALIDITY')} · CTRL47 상태 정답 {sum(1 for i in items if i['set']=='CTRL47')})", "",
          "자체 개발 시험(정답·알고리즘 작성자 동일). 상태 정답 = 필수 존재 + 금지 부재 + 허용 집합 밖 부재.", "",
          "| 집합 | 항목 | " + " | ".join(V.ALGOS) + " |", "|---|---|" + "---|" * len(V.ALGOS)]
    for s in ("VALIDITY", "CTRL47"):
        for m in ("STATE", "CITED_REASONING", "D3"):
            cells = []
            for a in V.ALGOS:
                v = agg.get((s, a), {}).get(m)
                cells.append(f"{v[0]}/{v[1]}" if v and v[1] else "—")
            if any(c != "—" for c in cells):
                md.append(f"| {s} | {m} | " + " | ".join(cells) + " |")
    for s in ("VALIDITY", "CTRL47"):
        for m in ("VALUE", "UNITS"):
            v = agg.get((s, "B"), {}).get(m)
            if v and v[1]:
                md.append(f"| {s} | {m}(알고리즘 공통 B) | {v[0]}/{v[1]} |" + " |" * (len(V.ALGOS) - 1))
    md += ["", "## 사례별 상태 실패(알고리즘: 상세)", ""]
    for r in rows:
        if r["error"]:
            md.append(f"- {r['name']}: 오류 {r['error'].splitlines()[-1]}")
            continue
        bad = {a: {m: x["detail"] for m, x in d.items() if m != "trace" and not x["ok"]} for a, d in r["algos"].items()}
        bad = {a: v for a, v in bad.items() if v}
        if bad:
            md.append(f"- {r['name']}: " + "; ".join(f"{a} " + json.dumps(v, ensure_ascii=False)[:160] for a, v in bad.items()))
        for k in ("value", "units"):
            if k in r and not r[k]["ok"]:
                md.append(f"- {r['name']}: {k} 실패 {r[k]['got']}")
    (H / "docs" / f"{tag.upper()}_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:20]))
    print("sec", out["sec"])


if __name__ == "__main__":
    main()

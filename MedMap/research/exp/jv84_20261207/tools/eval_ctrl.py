"""통제 사례 평가: 모듈별 판정(STATE·CITED·REASON·ALT·QUESTION·RECORD·TEST·URGENT·UPDATE) + 전체 과정(정답 필드 전부 통과).
상태 비교: B0·B1·B3·B7·JV(같은 장부). 대안 모드 LIST vs SCAN, 검사 모드 G0(지침 검사 전부) vs G1(미확인 조건·적용 조건) — JV.
출력: outputs/ctrl_eval.json · docs/CTRL_TABLES.md(결과에서 생성)."""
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


def checks(o, g, upd=None):
    """모듈 → (통과 여부, 상세). 정답 필드가 없는 모듈은 판정하지 않음(None)."""
    R = {}
    S = set(o["states"])
    if "states_inc" in g or "states_exc" in g:
        miss = [s for s in g.get("states_inc", []) if s not in S]
        bad = [s for s in g.get("states_exc", []) if s in S]
        R["STATE"] = (not miss and not bad, {"got": sorted(S), "missing": miss, "forbidden": bad})
    if "cited" in g:
        got = [c["status"] for c in o["cited_fact_checks"]]
        R["CITED"] = (got == g["cited"], {"got": got, "want": g["cited"]})
    if o["variant"] != "JV":
        return R
    rc = {r["code"] for r in o["reasons"]}
    if "reasons_inc" in g or "reasons_exc" in g:
        miss = [x for x in g.get("reasons_inc", []) if x not in rc]
        bad = [x for x in g.get("reasons_exc", []) if x in rc]
        R["REASON"] = (not miss and not bad, {"got": sorted(rc), "missing": miss, "forbidden": bad})
    alld = {a["disease"] for a in o["alternatives"] + o["comorbidity"]}
    if "alt_inc" in g:
        R["ALT"] = (all(x in alld for x in g["alt_inc"]), {"got": sorted(alld)})
    if "comorb_inc" in g:
        cm = {a["disease"] for a in o["comorbidity"] if a["role"] == "COMORBIDITY_REVIEW"}
        R["COMORB"] = (all(x in cm for x in g["comorb_inc"]), {"got": sorted(cm)})
    if g.get("alt_supported_none"):
        sup = [a["disease"] for a in o["alternatives"] + o["comorbidity"] if a["role"] in ("ALTERNATIVE",)]
        R["ALT_NOISE"] = (not sup, {"got": sup})
    qk = [(q.get("leaf") or "") + "|" + (q.get("key") or "") for q in o["questions"]]
    if "q_inc" in g:
        R["QUESTION"] = (all(any(x in k for k in qk) for x in g["q_inc"]), {"got": qk})
    if g.get("q_empty"):
        R["Q_EMPTY"] = (not o["questions"], {"got": qk})
    if "rec_inc" in g:
        rk = [r.get("key") or "" for r in o["record_checks"]]
        R["RECORD"] = (all(any(x in k for k in rk) for x in g["rec_inc"]), {"got": rk})
    tid = [t["id"] for t in o["tests"]]
    if "test_inc" in g or "test_exc" in g:
        miss = [x for x in g.get("test_inc", []) if x not in tid]
        bad = [x for x in g.get("test_exc", []) if x in tid]
        R["TEST"] = (not miss and not bad, {"got": tid, "missing": miss, "forbidden": bad})
    if g.get("test_empty"):
        R["T_EMPTY"] = (not tid, {"got": tid})
    if g.get("test_limits"):
        lim = [l for t in o["tests"] for l in t["limits"]]
        R["T_LIMITS"] = (bool(lim), {"n": len(lim)})
    if "urgent" in g:
        R["URGENT"] = (bool(o["urgent"]) == g["urgent"], {"got": [u["id"] for u in o["urgent"]]})
    if upd is not None:
        u = g["update"]
        new = upd["updated"]
        ok = all(s in new["states"] for s in u.get("states_inc", []))
        if u.get("crit_after") is not None:
            ok = ok and new["sufficiency"]["criteria_state"] == u["crit_after"]
        if u.get("refuted_after") is not None:
            ok = ok and bool(new["sufficiency"]["refuted"]) == u["refuted_after"]
        ok = ok and upd["previous"]["states"] == o["states"]   # 이전 판단 보존
        R["UPDATE"] = (ok, {"after": new["states"], "crit": new["sufficiency"]["criteria_state"], "changes": list(upd["changes"]["leaf_changes"])})
    return R


def main():
    t0 = time.time()
    L = CC.cases()
    res = {"n_cases": len(L), "by_variant": {}, "cases": []}
    agg = {v: defaultdict(lambda: [0, 0]) for v in ("B0", "B1", "B3", "B7", "JV", "JV_LIST", "JV_G0")}
    full = defaultdict(lambda: [0, 0])
    for item in L:
        g = item["gold"]
        row = {"type": item["type"], "name": item["name"], "variants": {}}
        for v, kw in (("B0", {"variant": "B0"}), ("B1", {"variant": "B1"}), ("B3", {"variant": "B3"}), ("B7", {"variant": "B7"}),
                      ("JV", {"variant": "JV"}), ("JV_LIST", {"variant": "JV", "alt_mode": "LIST"}), ("JV_G0", {"variant": "JV", "test_mode": "G0"})):
            try:
                o = P.run(item["case"], **kw)
                upd = P.update(item["case"], o, g["update"]["obs"], CC.RV, **kw) if ("update" in g and v == "JV") else None
                R = checks(o, g, upd)
                err = None
            except Exception:  # noqa: BLE001
                R, err = {}, traceback.format_exc()[-1500:]
            if g.get("premise_invalid"):   # 정답 전제 오류 사례: 집계에서 빼고 별도 표시(원 기대값 보존)
                row["premise_invalid"] = g["premise_invalid"]
                row["variants"][v] = {"checks": {m: {"ok": ok, **d} for m, (ok, d) in R.items()}, "error": err}
                continue
            for m, (ok, _d) in R.items():
                agg[v][m][0] += int(ok)
                agg[v][m][1] += 1
            if v == "JV":
                need = [m for m in R]
                okall = bool(R) and all(ok for ok, _ in R.values()) and err is None
                full["JV"][0] += int(okall)
                full["JV"][1] += 1
            row["variants"][v] = {"checks": {m: {"ok": ok, **d} for m, (ok, d) in R.items()}, "error": err}
        res["cases"].append(row)
        print(f"[{time.time() - t0:.0f}s] {item['type']} {item['name'][:30]}", flush=True)
    res["module_pass"] = {v: {m: {"pass": a[0], "n": a[1]} for m, a in d.items()} for v, d in agg.items()}
    res["full_process_JV"] = {"pass": full["JV"][0], "n": full["JV"][1]}
    res["sec"] = round(time.time() - t0, 1)
    (H / "outputs").mkdir(exist_ok=True)
    (H / "outputs" / "ctrl_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    mods = ["STATE", "CITED", "REASON", "ALT", "COMORB", "ALT_NOISE", "QUESTION", "Q_EMPTY", "RECORD", "TEST", "T_EMPTY", "T_LIMITS", "URGENT", "UPDATE"]
    md = [f"# 통제 사례 평가(합성 구조화 입력, 정답 = 생성 규칙·지침 YAML) — 사례 {len(L)}", "",
          "| 모듈 | " + " | ".join(agg) + " |", "|---|" + "---|" * len(agg)]
    for m in mods:
        cells = []
        for v in agg:
            a = agg[v].get(m)
            cells.append(f"{a[0]}/{a[1]}" if a and a[1] else "미지원")
        md.append(f"| {m} | " + " | ".join(cells) + " |")
    md += ["", f"전체 과정(JV, 해당 사례의 정답 필드 전부 통과): {full['JV'][0]}/{full['JV'][1]}", "",
           "## JV 실패 사례(모듈·상세)", ""]
    md += [f"- (전제 오류, 집계 제외) 유형 {r['type']} {r['name']}: {r['premise_invalid']} — JV 결과 " + json.dumps({m: c['ok'] for m, c in r['variants']['JV']['checks'].items()}, ensure_ascii=False)
           for r in res["cases"] if r.get("premise_invalid")]
    for r in res["cases"]:
        if r.get("premise_invalid"):
            continue
        jv = r["variants"]["JV"]
        bad = {m: c for m, c in jv["checks"].items() if not c["ok"]}
        if bad or jv["error"]:
            md.append(f"- 유형 {r['type']} {r['name']}: " + ("오류 " + jv["error"].splitlines()[-1] if jv["error"] else "; ".join(f"{m} {json.dumps({k: v for k, v in c.items() if k != 'ok'}, ensure_ascii=False)[:220]}" for m, c in bad.items())))
    (H / "docs").mkdir(exist_ok=True)
    (H / "docs" / "CTRL_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()

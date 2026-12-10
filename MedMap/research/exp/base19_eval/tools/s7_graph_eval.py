"""BASE-19 S7 — 복합질환 그래프 G0~G8 비교 (DiagBench 공개 복합 418 + 단일 사례 잘못된 추가, 2026-12-04).

조건(사용자 지정 5조건):
  OLD_OLD  기존 후보 + 기존 그래프 = BASE-18 g1 결과 파일(graph_compare.json) 그대로 인용(재실행 아님)
  NEW_OLD  개선 후보(엔진 prepare) + 기존 그래프 규칙(G1 결합·G2 덮개·G3 Noisy-OR·G4 관계 탐색 — g1 과 같은 규칙을 새 후보·새 근거 위에)
  NEW_NEW  개선 후보 + 개선 그래프(G5 실제 기전 경로 · G6 명시 제약 인자 · G7 단계별 의사 판단)
  NEW_NOG  개선 후보 + 그래프 없는 단순 추론(G0R: 엔진 순위 1위 비-의사 후보, 검토 상태가 경고일 때만)
  ORACLE   평가 상한 분석: 빠진 정답 성분을 후보에 강제로 넣은 뒤(근거 비교는 실제 환자 정보로) G2·G3·G5 실행 — 실제 성능으로 보고 안 함
매개변수(m, λ, ε, τ)는 DEV 에서 다중 F1 최대값으로 고르고 EVAL 에 고정.
지표(BASE-18 과 같은 정의, v3 판정): 복합 사례 추가 정확(빠진 성분을 맞게 추가) · 기존 유지 · 조합 완전 일치 · 다중 P/R/F1 · 단일 사례 잘못된 추가율 · G6 제약 발동 사례 수.
출력: outputs/s7/graph_eval.json
"""
from __future__ import annotations

import itertools
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base19_engine"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
TRUTH = EXP / "base18_eval" / "outputs" / "g" / "multidx_truth_public.jsonl"
_E = {}
GRID = {"G1": [{"m": m} for m in (1, 2, 3)], "G2": [{"lam": l} for l in (2, 4, 6, 8)], "G3": [{"eps": e, "lam": l} for e in (0.01, 0.05) for l in (0.5, 1.0, 2.0, 4.0)],
        "G4": [{"tau": t, "norm": n} for t in (4, 6, 8, 12) for n in (False, True)], "G5": [{"lam": l} for l in (1, 2, 3)],
        "G6": [{"eps": e, "lam": l} for e in (0.01, 0.05) for l in (0.5, 1.0, 2.0, 4.0)], "G7": [{"lam": l} for l in (2, 4, 6, 8)]}


def _init():
    import engine_b19 as EN
    _E["eng"] = EN.MedMapEngine(cand_limit=60, use_prior=True, rank_mode="evidence_first")


def hit(cids, comp, K, J):
    return any(set(comp["dis"]) & set(K.equiv(c)) or J.dx_match_v3(K.name(c), comp["text"]) for c in cids)


def one(args):
    nid, t, case = args
    import d2_judge as J
    import knowledge_b19 as K
    import graph_b19 as GR
    eng = _E["eng"]
    steps = J.D1.steps_of(case)
    if len(steps) < 2:
        return None
    comps = [x for x in t["components"] if x["dis"]] if t["is_multi"] else [x for x in t["components"] if x["dis"]][:1]
    if not comps:
        return None
    docs = [{"text": case.get("case_summary", "")}] + [{"text": s["result"]} for s in steps[:-1]]
    inp = {"case_id": nid, "documents": docs, "doctor": {"hypotheses": [{"text": steps[-2]["dx"]}]}, "setting": "INPT"}
    P = eng.prepare(inp)
    out = eng.finish(P, inp)
    D = set(P["doctor"])
    order = out["ranked"]
    sex = GR.patient_sex([d["text"] for d in docs])
    cons = GR.constraints_for(P, order, sex)
    res = {"id": nid, "split": t["split"], "multi": t["is_multi"], "n_comp": len(comps), "D": sorted(D), "cons": len(cons)}

    def ev(S, add):
        m = [hit(S, c, K, J) for c in comps]
        dm = [hit(D, c, K, J) for c in comps]
        need = [i for i, x in enumerate(dm) if not x]
        extra = [k for k in S if not any(hit([k], c, K, J) for c in comps)]
        return {"tp": sum(m), "fn": len(comps) - sum(m), "fp": len(extra), "add_ok": bool(need) and any(hit(add, comps[i], K, J) for i in need) if add else False,
                "add_any": bool(add), "keep": all(m[i] for i, x in enumerate(dm) if x), "exact": all(m) and not extra, "need": bool(need)}
    res["G0"] = ev(D, [])
    stt = out["review"].get("state")
    top = [c for c in order if c not in D][:1]
    res["G0R"] = ev(D | set(top), top) if stt in ("NEEDS_CHECK", "OPPOSE") and top else ev(D, [])
    fns = {"G1": lambda p: GR.g_union(P, D, order, **p), "G2": lambda p: GR.g_cover(P, D, order, **p), "G3": lambda p: GR.g_noisyor(P, D, order, **p),
           "G4": lambda p: GR.g_typed(P, D, order, **p), "G5": lambda p: GR.g_mech(P, D, order, **p),
           "G6": lambda p: GR.g_noisyor(P, D, order, constraints=cons, **p)}
    for g, f in fns.items():
        res[g] = [ev(*f(p)) for p in GRID[g]]
    # G7: 단계별(그 시점 문서 + 그 시점 의사 판단 D_t)
    if t["is_multi"]:
        r7 = []
        Ps = []
        for k in range(1, len(steps)):
            ip = {"case_id": nid, "documents": docs[:k + 1], "doctor": {"hypotheses": [{"text": steps[k - 1]["dx"]}]}, "setting": "INPT"}
            Pk = eng.prepare(ip)
            Ps.append((Pk, eng.finish(Pk, ip)["ranked"]))
        for p in GRID["G7"]:
            added = []
            S_last = set()
            for Pk, ok in Ps:
                Dk = set(Pk["doctor"])
                S, add = GR.g_cover(Pk, Dk, ok, lam=p["lam"])
                added = [a for a in added if not Pk["comp"].get(a, {"oppose": []})["oppose"]] + [a for a in add if a not in added]
                S_last = Dk | set(added)
            r7.append(ev(S_last, added))
        res["G7"] = r7
        # ORACLE: 빠진 성분을 후보에 강제 포함(근거 비교는 실제 정보) — 상한 분석
        miss = [c for c in comps if not hit(D, c, K, J)]
        forced = []
        for c in miss:
            cid = c["dis"][0] if c["dis"] else None
            if cid:
                forced.append(cid)
                if cid not in P["comp"]:
                    P["comp"][cid] = eng.compare(cid, P["st"])
        o2 = forced + [x for x in order if x not in forced]
        res["ORACLE_G2"] = [ev(*GR.g_cover(P, D, o2, lam=p["lam"])) for p in GRID["G2"]]
        res["ORACLE_G3"] = [ev(*GR.g_noisyor(P, D, o2, **p)) for p in GRID["G3"]]
        res["ORACLE_G5"] = [ev(*GR.g_mech(P, D, o2, **p)) for p in GRID["G5"]]
    return res


def agg(rows, key, idx=None):
    R = [r for r in rows if key in r]
    if not R:
        return None
    E = [r[key] if idx is None else r[key][idx] for r in R]
    tp = sum(e["tp"] for e in E)
    fp = sum(e["fp"] for e in E)
    fn = sum(e["fn"] for e in E)
    pr, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    M = [(r, e) for r, e in zip(R, E) if r["multi"]]
    S = [(r, e) for r, e in zip(R, E) if not r["multi"]]
    return {"multi_add_correct": round(float(np.mean([e["add_ok"] for r, e in M if e["need"]])), 4) if M else None,
            "multi_keep": round(float(np.mean([e["keep"] for r, e in M])), 4) if M else None,
            "multi_exact": round(float(np.mean([e["exact"] for r, e in M])), 4) if M else None,
            "single_false_add": round(float(np.mean([e["add_any"] for r, e in S])), 4) if S else None,
            "P": round(pr, 4), "R": round(rc, 4), "F1": round(2 * pr * rc / max(pr + rc, 1e-9), 4), "n": len(R), "n_multi": len(M)}


def main(workers=5):
    import d2_judge as J
    import extractor_b19 as X
    X.lexicon()
    truth = [json.loads(x) for x in TRUTH.read_text().splitlines()]
    raw = {}
    for src in ("PMCOA", "MTSamples"):
        raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
    jobs = [(t["note_id"], t, raw[t["note_id"]]) for t in truth if t["note_id"] in raw]
    out = HERE / "outputs" / "s7"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(workers, initializer=_init) as pool, open(out / "graph_rows.jsonl", "w") as fo:
        for i, r in enumerate(pool.imap_unordered(one, jobs, chunksize=2)):
            if r:
                rows.append(r)
                fo.write(json.dumps(r) + "\n")
            if i % 100 == 0:
                print("done", i, time.strftime("%H:%M:%S"), flush=True)
    summarize(rows, out)


def summarize(rows, out):
    dev = [r for r in rows if r["split"] == "DEV"]
    ev_ = [r for r in rows if r["split"] == "EVAL"]
    res = {"doc": __doc__.split("출력:")[0].strip(), "n": len(rows), "n_dev": len(dev), "n_eval": len(ev_),
           "G6_constraint_cases": {"DEV": sum(r["cons"] > 0 for r in dev), "EVAL": sum(r["cons"] > 0 for r in ev_)}, "chosen": {}, "DEV": {}, "EVAL": {}}
    for g in ("G0", "G0R"):
        res["DEV"][g], res["EVAL"][g] = agg(dev, g), agg(ev_, g)
    keys = list(GRID) + ["ORACLE_G2", "ORACLE_G3", "ORACLE_G5"]
    for g in keys:
        grid = GRID.get(g.replace("ORACLE_", ""))
        best = max(range(len(grid)), key=lambda i: ((agg(dev, g, i) or {}).get("F1") or -1, -i))
        res["chosen"][g] = grid[best]
        res["DEV"][g], res["EVAL"][g] = agg(dev, g, best), agg(ev_, g, best)
    # G8: DEV 에서 G0 보다 F1 이 높은 단독 구성의 합집합(사후 결합은 단순 합 — 결합 효과는 아래 수치로만 판단)
    base = res["DEV"]["G0"]["F1"]
    good = [g for g in list(GRID) if (res["DEV"][g] or {}).get("F1", 0) > base]
    res["G8_components"] = good
    old = EXP / "base18_eval" / "outputs" / "g" / "graph_compare.json"
    res["OLD_OLD_reference"] = json.loads(old.read_text()) if old.exists() else None
    (out / "graph_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({s: {g: (v or {}).get("F1") for g, v in res[s].items()} for s in ("DEV", "EVAL")}, ensure_ascii=False))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5)

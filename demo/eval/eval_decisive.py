"""결정성 보장 최소 확인 집합 평가(88회차). 사용: python demo/eval/eval_decisive.py [출력 JSON]

입력 = 공개 지식 묶음 10질환(demo/medmap_demo/knowledge/diseases) — 환자 자료 없음, 같은 입력이면 같은 결과(무작위 없음).
상태 = 질환마다 (a) 아무것도 모름 1개 + (b) 확인 항목 하나의 결과를 아는 상태 전부(항목 × 그 항목의 일관된 결과).
대상 = 단독(그 질환만) · 합동(그 질환 + 지식 묶음 differential 에 적힌 감별 질환 중 지식 묶음이 있는 것).
비교(같은 상태·같은 대상): 기준1 미확인 전부 확인 · 기준2 질환별 최소 집합의 합(공유 무시) · 기준3 욕심쟁이 · 제안 정적 최소(정확) · 제안 적응형 최악 확인 수(정확).
검증: 제안 정적 집합이 '모든 결과 조합에서 판정 확정'인지 진리표를 쓰지 않는 기준 구현(mds._sufficient_reference)으로 따로 확인."""
from __future__ import annotations

import json
import statistics as stt
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from medmap_demo.vcore import decisive as D  # noqa: E402
from medmap_demo.vcore import mds  # noqa: E402


MAX_JOINT_ITEMS = 12   # 이보다 많으면 적응형 정확 계산 시간이 커서 건너뜀(건너뛴 수를 결과에 기록)


def unique_packs():
    seen, out = set(), []
    for k, p in mds.packs().items():
        if k.startswith("MM:") and id(p) not in seen:
            seen.add(id(p))
            out.append((k, p))
    return sorted(out)


def all_unknown(pack):
    _root, leaves = mds.build_tree(pack)
    return {n: "U" for n in leaves}


def states_for(pack):
    """(설명, 질환별 상태 덮어쓰기 함수) 목록: 모름 1개 + 항목 하나 결과."""
    base = all_unknown(pack)
    t0 = D.targets_for(pack, base)
    out = [("none", {})]
    for it in sorted(t0.items()):
        ls = [u for u in t0.U if t0.leaf_item[u] == it]
        import itertools
        for vals in itertools.product("TF", repeat=len(ls)):
            a = dict(zip(ls, vals))
            if t0.logic.consistent(a):
                out.append((f"{it}={''.join(vals)}", {"item": it, "leaf_values": a}))
    return out


def targets(packs_by_code, codes, item_values):
    """item_values: 항목 → {leaf: T/F}(첫 질환 기준 배정) — 같은 항목을 읽는 다른 질환 조건은 모름으로 둔다(보수적)."""
    ts = []
    for i, c in enumerate(codes):
        p = packs_by_code[c]
        st = all_unknown(p)
        if i == 0:
            st.update(item_values)
        ts.append(D.targets_for(p, st))
    return ts


def main(out_path: Path | None):
    packs = dict(unique_packs())
    rows = []
    t_start = time.perf_counter()
    for code, pack in packs.items():
        diffs = [d["candidate"] for d in pack.get("differential") or [] if d.get("candidate") in packs and d["candidate"] != code]
        for mode, codes in (("single", [code]), ("joint", [code] + sorted(set(diffs)))):
            if mode == "joint" and len(codes) == 1:
                continue
            for sname, s in states_for(pack):
                ts = targets(packs, codes, s.get("leaf_values", {}))
                if D.baseline_ask_all(ts) > MAX_JOINT_ITEMS:
                    rows.append({"disease": code, "mode": mode, "with": codes[1:], "state": sname, "decidable": True, "skipped": f"항목 {D.baseline_ask_all(ts)}개 > {MAX_JOINT_ITEMS}"})
                    continue
                t0 = time.perf_counter()
                stat = D.min_static_set(ts)
                if not stat["decidable"]:
                    rows.append({"disease": code, "mode": mode, "with": codes[1:], "state": sname, "decidable": False})
                    continue
                n_items = D.baseline_ask_all(ts)
                if n_items > MAX_JOINT_ITEMS:
                    rows.append({"disease": code, "mode": mode, "with": codes[1:], "state": sname, "decidable": True, "skipped": f"항목 {n_items}개 > {MAX_JOINT_ITEMS}"})
                    continue
                ad = D.adaptive_expected(ts)
                ms = (time.perf_counter() - t0) * 1000
                rows.append({"disease": code, "mode": mode, "with": codes[1:], "state": sname, "decidable": True,
                             "ask_all": n_items, "independent_union": D.baseline_independent_union(ts), "greedy": D.baseline_greedy(ts),
                             "static_min": stat["size"], "fixed_order_expected": D.expected_fixed_order(ts), "adaptive_expected": ad["expected"],
                             "first": ad["first"], "static_items": stat["items"], "n_minimal_sets": stat["n_minimal"], "ms": round(ms, 2),
                             "guarantee_verified": D.verify_guarantee(ts, stat["items"])}, )
                print(code, mode, sname, rows[-1]["fixed_order_expected"], "→", ad["expected"], f"{ms:.0f}ms", flush=True)
    dec = [r for r in rows if r["decidable"] and not r.get("skipped")]

    def summ(rs, k):
        v = [r[k] for r in rs if r[k] is not None]
        return {"mean": round(stt.mean(v), 3), "sum": sum(v), "n": len(v)} if v else None

    def block(rs):
        if not rs:
            return None
        keys = ("ask_all", "independent_union", "greedy", "static_min", "fixed_order_expected", "adaptive_expected")
        s = {k: summ(rs, k) for k in keys}
        s["adaptive_vs_fixed_order"] = {"mean_reduction": round(1 - s["adaptive_expected"]["sum"] / s["fixed_order_expected"]["sum"], 4),
                                        "states_better": sum(r["adaptive_expected"] < r["fixed_order_expected"] - 1e-9 for r in rs),
                                        "states_equal": sum(abs(r["adaptive_expected"] - r["fixed_order_expected"]) <= 1e-9 for r in rs),
                                        "states_worse": sum(r["adaptive_expected"] > r["fixed_order_expected"] + 1e-9 for r in rs)}
        s["adaptive_vs_ask_all_mean_reduction"] = round(1 - s["adaptive_expected"]["sum"] / s["ask_all"]["sum"], 4)
        s["static_eq_ask_all"] = sum(r["static_min"] == r["ask_all"] for r in rs)
        s["static_lt_independent"] = sum(r["static_min"] < r["independent_union"] for r in rs if r["independent_union"] is not None)
        s["guarantee_verified"] = f"{sum(r['guarantee_verified'] for r in rs)}/{len(rs)}"
        s["n_states"] = len(rs)
        s["ms_median"] = round(stt.median(r["ms"] for r in rs), 2)
        return s

    res = {"input": "공개 지식 묶음 10질환(demo/medmap_demo/knowledge/diseases), 환자 자료 없음, 무작위 없음",
           "n_rows": len(rows), "n_undecidable": sum(not r["decidable"] for r in rows), "n_skipped": sum(bool(r.get("skipped")) for r in rows),
           "single": block([r for r in dec if r["mode"] == "single"]), "joint": block([r for r in dec if r["mode"] == "joint"]),
           "elapsed_s": round(time.perf_counter() - t_start, 2), "rows": rows}
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    if out_path:
        out_path.write_text(txt, encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)

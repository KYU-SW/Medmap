"""판정 취약성 평가(89회차). 사용: python demo/eval/eval_fragility.py [출력 JSON]

입력 = 공개 지식 묶음 10질환 진단 기준(환자 자료 없음, 무작위 없음).
상태 = 질환마다 진단 기준 조건 전부가 확인된(있음·없음) 일관된 배정 전체(조건 수 ≤ 12 인 질환만 — 넘으면 건너뛴 수를 기록).
측정 = 판정(충족·불충족)별로 '판정이 바뀌려면 틀려야 하는 기록 사실 최소 수' 분포.
독립 확인 = 찾은 뒤집기 조합마다, 3값 판정을 진리표 전수(mds.brute_force — 모르는 조건 없음이면 eval 과 같음)가 아닌
            단순 재귀 평가(아래 naive_eval)로 다시 계산해 판정이 실제로 바뀌는지, 그보다 작은 조합으로는 안 바뀌는지 확인."""
from __future__ import annotations

import itertools
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from medmap_demo.vcore import fragility as FR  # noqa: E402
from medmap_demo.vcore import mds  # noqa: E402

MAX_LEAVES = 12


def naive_eval(node, a):
    t = node[0]
    if t == "LEAF":
        return a[node[1]] == "T"
    if t == "NOT":
        return not naive_eval(node[1], a)
    if t == "AND":
        return all(naive_eval(k, a) for k in node[1])
    if t == "OR":
        return any(naive_eval(k, a) for k in node[1])
    if t == "ATLEAST":
        return sum(naive_eval(k, a) for k in node[2]) >= node[1]
    raise ValueError(t)


def main(out_path=None):
    seen, res = set(), {}
    for code, p in sorted(mds.packs().items()):
        if not code.startswith("MM:") or id(p) in seen:
            continue
        seen.add(id(p))
        root, leaves = mds.build_tree(p, "criteria")
        names = sorted(mds.leaf_names(root))
        if len(names) > MAX_LEAVES:
            res[code] = {"skipped": f"조건 {len(names)}개 > {MAX_LEAVES}"}
            continue
        dist = {"MET": Counter(), "NOT_MET": Counter()}
        n_states = n_checked = n_fail = 0
        for vals in itertools.product("TF", repeat=len(names)):
            st = dict(zip(names, vals))
            if not mds.Logic(root, leaves, st).consistent({}):
                continue
            n_states += 1
            fr = FR.fragility(root, leaves, st, max_k=len(names))
            key = fr["min_flips"] if fr["min_flips"] else f">{fr.get('min_flips_gt')}"
            dist[fr["state"]][str(key)] += 1
            # 독립 확인: 모든 조건이 확인된 상태 → 판정 = 단순 재귀 평가. 뒤집기 조합이 판정을 바꾸는지, 더 작은 조합은 못 바꾸는지
            base = naive_eval(root, st)
            for h in fr["flip_sets"]:
                st2 = {n: ("F" if n in h["flip"] and st[n] == "T" else "T" if n in h["flip"] else st[n]) for n in names}
                n_checked += 1
                if naive_eval(root, st2) == base:
                    n_fail += 1
            k = fr["min_flips"] or 0
            for kk in range(1, k):
                for comb in itertools.combinations(names, kk):
                    st2 = {n: ("F" if st[n] == "T" else "T") if n in comb else st[n] for n in names}
                    if mds.Logic(root, leaves, st2).consistent({}) and naive_eval(root, st2) != base:
                        n_fail += 1
        res[code] = {"n_leaves": len(names), "n_states": n_states, "MET": dict(dist["MET"]), "NOT_MET": dict(dist["NOT_MET"]),
                     "independent_checks": n_checked, "independent_failures": n_fail}
    s = json.dumps(res, ensure_ascii=False, indent=1)
    if out_path:
        Path(out_path).write_text(s + "\n", encoding="utf-8")
    print(s)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)

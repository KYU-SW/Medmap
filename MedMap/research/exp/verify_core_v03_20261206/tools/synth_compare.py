"""합성 비교(지시 11절 합성 부분): 논리 수준에서 질문 선택 방법 비교 — 모든 일관된 '세계'(미확인 조건의 참/거짓 완성)에 대해
질문 1개(그리고 2개, 적응형) 후 기준이 결정된 세계 수 · 남은 최소 확인 수. 확률 가중 없음(세계 수).
방법: RANDOM · YAML_ORDER(논리식 잎 순서) · MDS_ONLY(최소 개수 충족 경로 소속) · MOST_CONNECTED(최소 경로 등장 수) · NEW(qvalue 와 같은 가치 정의: 전부 결정 > 일부 결정 > 최악 남은 수 > 최선 남은 수 > 경로 크기 합)
입력: 무작위 논리식(seed 고정) + 실제 기준 3종(T2D·PE·ID) 논리 구조. 출력 outputs/synth_compare.json · docs/SYNTH_COMPARE.md"""
from __future__ import annotations

import itertools
import json
import random
import sys
from pathlib import Path

A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A))
from vcore import mds  # noqa: E402


def rem_of(lg):
    st, sat, unsat, _d, _n = lg.resolved()
    if st != "U":
        return st, 0
    return st, min([len(p) for p in sat + unsat], default=None)


def ranked(lg, method, rnd):
    U = [x for x in lg.unknowns()]
    if not U:
        return []
    a = lg.analyze()
    if method == "RANDOM":
        u = sorted(U)
        rnd.shuffle(u)
        return u
    order = {}
    for i, x in enumerate(sorted(mds.leaf_names(lg.root), key=lambda n: _first_pos(lg.root, n))):
        order[x] = i
    if method == "YAML_ORDER":
        return sorted(U, key=lambda x: order.get(x, 99))
    sm = a["sat_min_cardinality"]
    paths = sm + a["unsat_paths"]
    if method == "MDS_ONLY":
        return sorted(U, key=lambda x: (not any(x in p for p in sm), order.get(x, 99)))
    if method == "MOST_CONNECTED":
        return sorted(U, key=lambda x: (-sum(1 for p in paths if x in p), order.get(x, 99)))
    if method == "NEW":
        def vk(x):
            o = a["outcomes"].get(x)
            if not o:
                return (9,)
            res = {}
            for v in "TF":
                sub = mds.Logic(lg.root, lg.leaves, {**lg.status, x: v})
                st, s2, u2, _d, _n = sub.resolved()
                res[v] = (st, 0 if st != "U" else min([len(p) for p in s2 + u2], default=99), sum(len(p) for p in s2 + u2) if st == "U" else 0)
            dec = [res[v][0] != "U" for v in "TF"]
            return (0 if all(dec) else (1 if any(dec) else 2), max(r[1] for r in res.values()), min(r[1] for r in res.values()), max(r[2] for r in res.values()), order.get(x, 99))
        return sorted(U, key=vk)
    raise ValueError(method)


def _first_pos(node, name, pos=[0]):
    seq = []

    def walk(n):
        if n[0] == "LEAF":
            seq.append(n[1])
        elif n[0] == "NOT":
            walk(n[1])
        else:
            for k in (n[2] if n[0] == "ATLEAST" else n[1]):
                walk(k)
    walk(node)
    return seq.index(name) if name in seq else 99


def evaluate(lg, methods, rnd_seed):
    U = lg.unknowns()
    worlds = [dict(zip(U, v)) for v in itertools.product("TF", repeat=len(U))]
    worlds = [w for w in worlds if lg.consistent(w)]
    out = {}
    for m in methods:
        rnd = random.Random(rnd_seed)
        r1 = ranked(lg, m, rnd)
        if not r1:
            out[m] = None
            continue
        q = r1[0]
        dec1 = dec2 = 0
        rem1 = rem2 = 0
        for w in worlds:
            l1 = mds.Logic(lg.root, lg.leaves, {**lg.status, q: w[q]})
            s1, r_1 = rem_of(l1)
            dec1 += s1 != "U"
            rem1 += r_1 or 0
            if s1 == "U":   # 적응형 2번째 질문(같은 방법을 새 상태에 다시 적용)
                r2 = ranked(l1, m, random.Random(rnd_seed + 1))
                q2 = r2[0] if r2 else None
                l2 = mds.Logic(lg.root, lg.leaves, {**l1.status, q2: w[q2]}) if q2 else l1
                s2, r_2 = rem_of(l2)
            else:
                s2, r_2 = s1, 0
            dec2 += s2 != "U"
            rem2 += r_2 or 0
        out[m] = {"q": q, "worlds": len(worlds), "decided_q1": dec1, "decided_q2": dec2, "sum_remaining_q1": rem1, "sum_remaining_q2": rem2}
    return out


def main():
    methods = ["RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW"]
    rnd = random.Random(20261206)
    names = ["A", "B", "C", "D", "E", "F"]
    leaves = {n: {"name": n, "kind": "CODE"} for n in names}

    def gen(d):
        if d == 0 or rnd.random() < 0.3:
            return ("LEAF", rnd.choice(names))
        t = rnd.choice(["AND", "OR", "NOT", "ATLEAST"])
        if t == "NOT":
            return ("NOT", gen(d - 1))
        kids = [gen(d - 1) for _ in range(rnd.randint(2, 3))]
        return ("ATLEAST", rnd.randint(1, len(kids)), kids) if t == "ATLEAST" else (t, kids)
    tot = {m: {"cases": 0, "worlds": 0, "decided_q1": 0, "decided_q2": 0, "sum_remaining_q1": 0, "sum_remaining_q2": 0} for m in methods}
    n_cases = 0
    for _ in range(500):
        root = gen(3)
        st = {x: rnd.choice(["T", "F", "U", "U", "U"]) for x in sorted(mds.leaf_names(root))}
        lg = mds.Logic(root, leaves, st)
        if lg.resolved()[0] != "U" or len(lg.unknowns()) < 2:
            continue
        n_cases += 1
        res = evaluate(lg, methods, n_cases)
        for m in methods:
            if res[m]:
                for k in ("worlds", "decided_q1", "decided_q2", "sum_remaining_q1", "sum_remaining_q2"):
                    tot[m][k] += res[m][k]
                tot[m]["cases"] += 1
    real = {}
    for label in ("제2형 당뇨병", "폐색전증", "철결핍"):
        pack = mds.pack_by_label(label)
        root, lvs = mds.build_tree(pack, "criteria")
        for name, st in (("전부 미확인", {}), ("첫 조건만 충족", {sorted(mds.leaf_names(root), key=lambda n: _first_pos(root, n))[0]: "T"})):
            lg = mds.Logic(root, lvs, st)
            if lg.resolved()[0] != "U":
                continue
            real[f"{label}/{name}"] = evaluate(lg, methods, 7)
    out = {"random_formulas": {"n_cases": n_cases, "totals": tot}, "real_criteria_logic": real,
           "note": "세계 수(확률 가중 없음). 같은 후보(미확인 조건)·같은 예산(1·2 질문). 실제 임상 유용성 아님 — 논리적 해결 범위 비교."}
    (A / "outputs" / "synth_compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    md = [f"# 합성 비교 — 질문 선택 방법(논리 수준, 세계 수 기준, 무작위 논리식 {n_cases}개 + 실제 기준 논리 구조)", "",
          "| 방법 | 사례 | 세계 | 질문1 후 결정 세계 | 질문2 후 결정 세계 | 질문1 후 남은 최소 확인 합 | 질문2 후 합 |", "|---|---|---|---|---|---|---|"]
    for m in methods:
        t = tot[m]
        md.append(f"| {m} | {t['cases']} | {t['worlds']} | {t['decided_q1']} ({t['decided_q1'] / max(1, t['worlds']):.1%}) | {t['decided_q2']} ({t['decided_q2'] / max(1, t['worlds']):.1%}) | {t['sum_remaining_q1']} | {t['sum_remaining_q2']} |")
    md += ["", "## 실제 기준 논리 구조(T2D·PE·철결핍)", "", "| 기준/상태 | 방법 | 질문1 | 세계 | 질문1 후 결정 | 질문2 후 결정 |", "|---|---|---|---|---|---|"]
    for k, res in real.items():
        for m in methods:
            r = res[m]
            if r:
                md.append(f"| {k} | {m} | {r['q']} | {r['worlds']} | {r['decided_q1']} | {r['decided_q2']} |")
    md += ["", out["note"]]
    (A / "docs" / "SYNTH_COMPARE.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:12]))


if __name__ == "__main__":
    main()

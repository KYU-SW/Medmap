"""트랙 L — 진단 기준 논리에서 질문 선택 방법 vs 정확 최적(지시 16·17·8절 Q1·Q3·Q7).

입력: v0.3 와 같은 무작위 논리식 생성기(시드 고정) + 실제 기준 논리(T2D·PE·철결핍, BASE-10B YAML) — v0.3 mds.Logic(3값 평가) 재사용.
세계 = 미확인 조건의 일관된 완성(균등, 확률 가중 없음 — 실제 응답 확률 아님).
확인 단위:
  COND = 조건 하나를 확인(v0.3 방식)
  OBS  = 관측 하나를 확인하면 그 관측에 걸린 조건 전부가 한 번에 밝혀짐(합성: 조건→관측 무작위 묶음, 실제 기준: 같은 검사 수치 조건 묶음)
방법(적응형: 매 응답 뒤 같은 방법을 새 상태에 다시 적용):
  RANDOM · YAML_ORDER · MDS_ONLY · MOST_CONNECTED · NEW(v0.3 qvalue 정의) — v0.3 synth_compare.ranked 재사용
  SIM1 = 1단계 가상 응답: 세계 가중 '결정 확률' 최대(동점 = 남은 최소 확인 합 최소)
  GREEDY_COVER(Q7) = 최소 결손 경로(충족·불충족) 를 가장 많이 '건드리는' 단위 — MOST_CONNECTED 의 관측 단위판
  OPT_k = k 질문 안 결정 세계 수 최대(완전 탐색 DP) · OPT_E = 결정까지 기대 질문 수 최소(완전 탐색 DP)
지표: 질문 1·2·3 후 결정 세계 비율 · 결정까지 기대 질문 수 · OPT 대비 격차. '정의한 목적함수 안의 최적'이며 임상 최적 질문 정답 아님.
"""
from __future__ import annotations

import itertools
import json
import random
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
V3 = HERE.parent / "verify_core_v03_20261206"
sys.path.insert(0, str(V3))
sys.path.insert(0, str(V3 / "tools"))
from vcore import mds  # noqa: E402
import synth_compare as SC  # noqa: E402  (v0.3 방법 정의 재사용, 수정 없음)

METHODS = ["RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW", "SIM1"]


class Prob:
    def __init__(self, root, leaves, status, groups):
        self.root, self.leaves, self.status0 = root, leaves, dict(status)
        lg = mds.Logic(root, leaves, status)
        self.U = lg.unknowns()
        ws = [dict(zip(self.U, v)) for v in itertools.product("TF", repeat=len(self.U))]
        self.worlds = [w for w in ws if lg.consistent(w)]
        # 단위: 관측 → 조건 목록(미확인 조건만)
        self.groups = {g: [x for x in xs if x in self.U] for g, xs in groups.items()}
        self.groups = {g: xs for g, xs in self.groups.items() if xs}
        self.g_of = {x: g for g, xs in self.groups.items() for x in xs}
        self._dec = {}

    def logic(self, st):
        return mds.Logic(self.root, self.leaves, {**self.status0, **dict(st)})

    def decided(self, st):
        k = tuple(sorted(st))
        if k not in self._dec:
            self._dec[k] = self.logic(st).resolved()[0] != "U"
        return self._dec[k]

    def reveal(self, st, unit, w):
        return tuple(sorted(set(st) | {(x, w[x]) for x in self.groups[unit]}))

    def units_left(self, st):
        known = {x for x, _ in st}
        return sorted(g for g, xs in self.groups.items() if any(x not in known for x in xs))

    def consistent_worlds(self, st, ws):
        return [w for w in ws if all(w[x] == v for x, v in st)]


def rank_units(P, st, method, rnd):
    """조건 단위 방법의 순위를 관측 단위로 옮김(가장 먼저 오는 조건의 관측). SIM1 은 관측 단위에서 직접 계산."""
    left = P.units_left(st)
    if not left:
        return []
    if method == "SIM1":
        ws = P.consistent_worlds(st, P.worlds)
        sc = {}
        for g in left:
            dec, rem = 0, 0
            for w in ws:
                s2 = P.reveal(st, g, w)
                if P.decided(s2):
                    dec += 1
                else:
                    r = SC.rem_of(P.logic(s2))[1]
                    rem += r or 0
            sc[g] = (-dec, rem, g)
        return sorted(left, key=lambda g: sc[g])
    lg = P.logic(st)
    r = SC.ranked(lg, method, rnd)
    out = []
    for x in r:
        g = P.g_of.get(x)
        if g in left and g not in out:
            out.append(g)
    out += [g for g in left if g not in out]
    return out


def run_policy(P, method, budget=None, seed=0):
    """모든 세계에서 적응형 실행 → (k 질문 후 결정 세계 수 리스트, 결정까지 질문 수 합)."""
    dec_at = [0] * 4
    tot_q = 0
    for wi, w in enumerate(P.worlds):
        st = tuple()
        rnd = random.Random(seed * 100003 + wi)
        q = 0
        while not P.decided(st):
            r = rank_units(P, st, method, rnd)
            if not r:
                break
            st = P.reveal(st, r[0], w)
            q += 1
            if q > 50:
                break
        tot_q += q
        for k in range(1, 4):
            dec_at[k] += int(q <= k and P.decided(st))
    return dec_at[1:], tot_q


def opt(P):
    """완전 탐색 DP: OPT_k(k=1..3) 결정 세계 수 최대 · OPT_E 결정까지 총 질문 수 최소(세계 합)."""
    @lru_cache(maxsize=None)
    def best_k(st, k):
        ws = P.consistent_worlds(st, P.worlds)
        if P.decided(st):
            return len(ws)
        if k == 0:
            return 0
        best = 0
        for g in P.units_left(st):
            parts = {}
            for w in ws:
                parts.setdefault(P.reveal(st, g, w), 0)
            v = sum(best_k(s2, k - 1) for s2 in parts)
            best = max(best, v)
        return best

    @lru_cache(maxsize=None)
    def best_e(st):
        ws = P.consistent_worlds(st, P.worlds)
        if P.decided(st) or not ws:
            return 0
        left = P.units_left(st)
        if not left:
            return 0
        best = None
        for g in left:
            parts = {}
            for w in ws:
                s2 = P.reveal(st, g, w)
                parts[s2] = parts.get(s2, 0) + 1
            v = len(ws) + sum(best_e(s2) for s2 in parts)
            best = v if best is None else min(best, v)
        return best
    return [best_k(tuple(), k) for k in (1, 2, 3)], best_e(tuple())


def gen_cases(n_try=500, seed=20261206, obs_groups=False):
    rnd = random.Random(seed)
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
    out = []
    for _ in range(n_try):
        root = gen(3)
        st = {x: rnd.choice(["T", "F", "U", "U", "U"]) for x in sorted(mds.leaf_names(root))}
        lg = mds.Logic(root, leaves, st)
        if lg.resolved()[0] != "U" or len(lg.unknowns()) < 2:
            continue
        U = lg.unknowns()
        if obs_groups:   # 조건 → 관측 무작위 묶음(관측 하나가 조건 1~3개를 함께 밝힘)
            g, i, rr = {}, 0, random.Random(len(out) + 7)
            xs = list(U)
            rr.shuffle(xs)
            while xs:
                k = rr.randint(1, 3)
                g[f"O{i}"] = xs[:k]
                xs = xs[k:]
                i += 1
        else:
            g = {x: [x] for x in U}
        out.append(Prob(root, leaves, st, g))
    return out


def real_cases():
    res = []
    for label in ("제2형 당뇨병", "폐색전증", "철결핍"):
        pack = mds.pack_by_label(label)
        root, lvs = mds.build_tree(pack, "criteria")
        names = sorted(mds.leaf_names(root), key=lambda n: SC._first_pos(root, n))
        # 관측 단위: 같은 검사(수치 조건의 값 키)·같은 개념이면 한 관측
        lg0 = mds.Logic(root, lvs, {})
        grp = {}
        for x in names:
            k = mds.Logic.num_key(lvs[x]) if hasattr(mds.Logic, "num_key") else None
            k = k or x
            grp.setdefault(str(k), []).append(x)
        for nm, st in (("전부 미확인", {}), ("첫 조건만 충족", {names[0]: "T"})):
            lg = mds.Logic(root, lvs, st)
            if lg.resolved()[0] != "U":
                continue
            for unit, groups in (("COND", {x: [x] for x in names}), ("OBS", grp)):
                res.append((f"{label}/{nm}/{unit}", Prob(root, lvs, st, groups)))
    return res


def evaluate(cases, label):
    tot = {m: {"dec": [0, 0, 0], "q": 0} for m in METHODS + ["OPT"]}
    worlds = 0
    gaps = {m: 0 for m in METHODS}
    for ci, P in enumerate(cases):
        worlds += len(P.worlds)
        ok, oe = opt(P)
        for k in range(3):
            tot["OPT"]["dec"][k] += ok[k]
        tot["OPT"]["q"] += oe
        for m in METHODS:
            d, q = run_policy(P, m, seed=ci)
            for k in range(3):
                tot[m]["dec"][k] += d[k]
            tot[m]["q"] += q
            gaps[m] += int(q > oe)
    return {"label": label, "cases": len(cases), "worlds": worlds,
            "methods": {m: {"decided_q1": v["dec"][0], "decided_q2": v["dec"][1], "decided_q3": v["dec"][2], "sum_questions_to_decide": v["q"],
                            "mean_q_per_world": v["q"] / max(1, worlds), "cases_worse_than_opt_E": gaps.get(m)} for m, v in tot.items()}}


def main():
    out = {}
    out["synthetic_COND"] = evaluate(gen_cases(obs_groups=False), "무작위 논리식 — 조건 단위 확인")
    out["synthetic_OBS"] = evaluate(gen_cases(obs_groups=True), "무작위 논리식 — 관측 단위 확인(관측 1개 = 조건 1~3개)")
    rc = {}
    for name, P in real_cases():
        rc[name] = evaluate([P], name)
    out["real_criteria"] = rc
    (HERE / "outputs" / "logic_exact.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    md = ["# 트랙 L — 진단 기준 논리: 질문 선택 방법 vs 완전 탐색 최적 (세계 수 균등, 확률 가중 없음)", ""]
    for key in ("synthetic_COND", "synthetic_OBS"):
        r = out[key]
        md += [f"## {r['label']} — 사례 {r['cases']} · 세계 {r['worlds']}", "",
               "| 방법 | 질문1 후 결정 | 질문2 후 | 질문3 후 | 결정까지 평균 질문 | 최적보다 질문 많은 사례 |", "|---|---|---|---|---|---|"]
        for m, v in r["methods"].items():
            W = r["worlds"]
            md.append(f"| {m} | {v['decided_q1'] / W:.1%} | {v['decided_q2'] / W:.1%} | {v['decided_q3'] / W:.1%} | {v['mean_q_per_world']:.3f} | {v['cases_worse_than_opt_E'] if v['cases_worse_than_opt_E'] is not None else '-'} |")
        md.append("")
    md += ["## 실제 기준 논리(BASE-10B YAML)", "", "| 기준/상태/단위 | 세계 | 방법 | 질문1 | 질문2 | 결정까지 평균 질문 |", "|---|---|---|---|---|---|"]
    for name, r in rc.items():
        W = r["worlds"]
        for m, v in r["methods"].items():
            md.append(f"| {name} | {W} | {m} | {v['decided_q1'] / W:.1%} | {v['decided_q2'] / W:.1%} | {v['mean_q_per_world']:.3f} |")
    md += ["", "OPT = 정의한 목적(결정 세계 수 / 기대 질문 수) 안의 완전 탐색 최적. 임상 최적 질문 정답 아님. 세계 균등 가중은 실제 응답 확률 아님."]
    (HERE / "docs" / "LOGIC_EXACT.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()

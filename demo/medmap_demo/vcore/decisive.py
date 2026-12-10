"""결정성 보장 최소 확인 집합 · 적응형 최소 질문 트리(88회차 신규 알고리즘).

문제: 의사가 판단을 세웠을 때 "무엇을 더 확인해야 판정이 확정되는가?" 기존 출력(충족 경로·최소 결손)은 '충족시키려면 무엇이 참이어야 하나'만
말한다. 실제로 필요한 것은 결과가 어떻게 나오든(양성이든 음성이든) 진단 기준 판정이 하나로 정해지게 만드는 가장 작은 확인 묶음이다.

정의(지식 묶음의 3값 논리식 위, 확률·비용 가중치 없음):
- 확인 항목(item) = 실제로 묻거나 검사하는 단위. 조건(leaf)이 읽는 관측 코드(code/concept)가 같으면 같은 항목이다.
  한 항목을 확인하면 그 항목을 읽는 모든 조건(여러 질환에 걸쳐도)의 값이 함께 정해진다.
- 결정성: 항목 집합 S 가 결정적 ⇔ S 에 속한 조건들의 모든 일관된 값 배정에 대해, 남은 미확인 조건이 무엇이든 논리식 값이 하나(충족 또는 불충족)로 같다.
  일관성 = 같은 수치 값에 걸린 조건끼리 범위가 모순되지 않음(sufficient87 진리표의 C). 판정 = 진리표의 E.
- 정적 최소 집합(min_static_set): 여러 질환(현재 판단 + 감별 질환)을 한꺼번에 결정하는 가장 작은 S. 크기 0 부터 늘려 가며 정확 탐색.
  질환들이 같은 항목을 공유하면 따로 구해 합친 것보다 작아진다(질환 간 공유).
- 적응형 최소 트리(adaptive_depth): 답을 보고 다음 확인을 고를 때, 최악의 경우 필요한 확인 수의 정확한 최솟값(메모이제이션 재귀).
  항상 정적 최소 집합 크기 이하이다.
조건 중 다른 질환 판정에 기대는 것(state:)은 직접 확인할 수 없으므로 항목이 아니다(그 질환만으로는 결정 불가로 남을 수 있음).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np

from . import mds
from . import sufficient87 as S87

MAX_ITEMS = 16          # 정적 탐색 상한(2^16 조합) — 지식 묶음 10질환에서 질환당 미확인 항목은 이보다 훨씬 적다


def item_of(meta: dict) -> str | None:
    """조건 → 확인 항목 키. 다른 질환 판정(state:)은 확인 항목이 아니다."""
    if meta.get("kind") == "STATE" or str(meta.get("name", "")).startswith("state:"):
        return None
    return meta.get("code") or meta.get("concept") or meta.get("name")


@dataclass
class Target:
    """질환 1개의 진단 기준 논리식 + 현재 조건 상태(T/F/U)."""
    disease: str
    logic: mds.Logic
    leaves: dict
    U: list = field(default_factory=list)
    C: np.ndarray | None = None
    E: np.ndarray | None = None
    leaf_item: dict = field(default_factory=dict)

    def __post_init__(self):
        _key, U, _col, C, E, bad = S87._table(self.logic)
        if bad:
            raise ValueError(f"{self.disease}: 진리표 밖 조건 {bad}")
        self.U, self.C, self.E = list(U), C, E
        self.leaf_item = {u: item_of(self.leaves[u]) for u in self.U}
        rows = np.arange(1 << len(self.U), dtype=np.int64)
        self._bit = {u: ((rows >> b) & 1).astype(bool) for b, u in enumerate(self.U)}   # 88회차 속도: 조건별 진리표 열을 한 번만 만든다
        self._sel = {}

    def _select(self, assign: dict) -> np.ndarray:
        """assign 과 맞는 일관 행(캐시) — state_under·_weight 공통."""
        key = tuple(sorted(assign.items()))
        s = self._sel.get(key)
        if s is None:
            s = self.C.copy()
            for u, v in assign.items():
                s &= self._bit[u] if v else ~self._bit[u]
            self._sel[key] = s
        return s

    def items(self) -> set:
        return {i for i in self.leaf_item.values() if i is not None}

    def mask(self, items: set) -> int:
        m = 0
        for b, u in enumerate(self.U):
            if self.leaf_item[u] in items:
                m |= 1 << b
        return m

    def determined_by(self, items: set) -> bool:
        """정적: items 를 확인하면(결과가 무엇이든) 판정이 정해지는가."""
        n = len(self.U)
        if n == 0:
            return True
        rows = np.arange(1 << n, dtype=np.int64)[self.C]
        if rows.size == 0:
            return True
        e = self.E[self.C]
        key = rows & self.mask(items)
        tot = np.bincount(key, minlength=1)
        tru = np.bincount(key, weights=e.astype(np.int64), minlength=1)
        nz = tot > 0
        return bool(np.all((tru[nz] == 0) | (tru[nz] == tot[nz])))

    def state_under(self, assign: dict):
        """적응형: 확인된 조건 값(assign: leaf→bool)에서 판정. 반환 'MET'/'NOT_MET'/'UNDETERMINED'/'INCONSISTENT'."""
        sel = self._select(assign)
        if not sel.any():
            return "INCONSISTENT"
        e = self.E[sel]
        return "MET" if e.all() else ("NOT_MET" if not e.any() else "UNDETERMINED")


def targets_for(pack: dict, status: dict, which: str = "criteria") -> Target:
    root, leaves = mds.build_tree(pack, which)
    st = {n: status.get(n, "U") for n in leaves}
    st = {n: ("U" if v == "C" else v) for n, v in st.items()}
    return Target(pack.get("disease") or pack.get("label_ko") or "?", mds.Logic(root, leaves, st), leaves)


def _askable(targets) -> list:
    return sorted(set().union(*[t.items() for t in targets])) if targets else []


def min_static_set(targets: list) -> dict:
    """모든 질환을 함께 결정하는 가장 작은 확인 항목 집합(정확). 결정 불가(확인 가능한 항목만으로 안 됨)면 decidable=False."""
    items = _askable(targets)
    if not all(t.determined_by(set(items)) for t in targets):
        return {"decidable": False, "items": items, "size": None, "n_minimal": 0}
    if len(items) > MAX_ITEMS:
        raise ValueError(f"확인 항목 {len(items)}개 — 상한 {MAX_ITEMS} 초과")
    for k in range(len(items) + 1):
        hits = [set(c) for c in itertools.combinations(items, k) if all(t.determined_by(set(c)) for t in targets)]
        if hits:
            return {"decidable": True, "items": sorted(hits[0]), "size": k, "n_minimal": len(hits), "all_minimal": [sorted(h) for h in hits[:20]]}
    raise AssertionError("도달 불가")


def _outcomes(targets, item):
    """항목 하나를 확인했을 때 가능한 결과 = 그 항목을 읽는 모든 조건의 값 조합(각 질환에서 일관된 것만)."""
    ls = [(ti, u) for ti, t in enumerate(targets) for u in t.U if t.leaf_item[u] == item]
    for vals in itertools.product((True, False), repeat=len(ls)):
        yield tuple(zip(ls, vals))


def adaptive_depth(targets: list, budget: int | None = None) -> dict:
    """적응형 최소 질문 트리: 최악의 경우 필요한 확인 수의 최솟값과 첫 확인 항목."""
    items = _askable(targets)
    memo = {}

    def states(assigns):
        return [t.state_under(a) for t, a in zip(targets, assigns)]

    def solve(known: frozenset, assigns: tuple, depth_left: int):
        sts = states(assigns)
        if any(s == "INCONSISTENT" for s in sts):
            return 0, None                       # 일어날 수 없는 결과 — 비용 없음
        if all(s in ("MET", "NOT_MET") for s in sts):
            return 0, None
        key = (known, tuple(tuple(sorted(a.items())) for a in assigns))
        if key in memo:
            return memo[key]
        best, first = float("inf"), None
        for it in items:
            if it in known or depth_left <= 0:
                continue
            worst = 0
            for out in _outcomes(targets, it):
                na = [dict(a) for a in assigns]
                for (ti, u), v in out:
                    na[ti][u] = v
                d, _ = solve(known | {it}, tuple(na), depth_left - 1)
                worst = max(worst, 1 + d)
                if worst >= best:
                    break
            if worst < best:
                best, first = worst, it
        memo[key] = (best, first)
        return memo[key]

    stat = min_static_set(targets)
    if not stat["decidable"]:
        return {"decidable": False, "worst_case": None, "first": None}
    d, first = solve(frozenset(), tuple({} for _ in targets), budget if budget is not None else stat["size"])
    return {"decidable": True, "worst_case": int(d), "first": first, "static_size": stat["size"]}


# ---------- 비교 기준(같은 입력) ----------
def baseline_ask_all(targets) -> int:
    """기준 1: 미확인 조건을 모두 확인."""
    return len(_askable(targets))


def baseline_independent_union(targets) -> int | None:
    """기준 2: 질환마다 따로 최소 집합을 구해 합침(질환 간 공유를 고려하지 않음 — 각 질환 첫 최소 집합)."""
    u = set()
    for t in targets:
        r = min_static_set([t])
        if not r["decidable"]:
            return None
        u |= set(r["items"])
    return len(u)


def baseline_greedy(targets) -> int | None:
    """기준 3: 욕심쟁이 — 결정되는 질환 수가 가장 많이 늘어나는(동률이면 그 항목이 걸린 조건 수가 많은) 항목을 차례로 추가."""
    items = _askable(targets)
    if not all(t.determined_by(set(items)) for t in targets):
        return None
    S = set()
    while not all(t.determined_by(S) for t in targets):
        def score(it):
            return (sum(t.determined_by(S | {it}) for t in targets), sum(list(t.leaf_item.values()).count(it) for t in targets), it)
        S.add(max((i for i in items if i not in S), key=score))
    return len(S)


def verify_guarantee(targets, items) -> bool:
    """독립 검증(진리표를 쓰지 않는 기준 구현 mds.Logic._sufficient_reference): items 의 모든 결과 조합에서 각 질환이 충족 또는 불충족으로 확정되는가."""
    for t in targets:
        ls = [u for u in t.U if t.leaf_item[u] in set(items)]
        for vals in itertools.product("TF", repeat=len(ls)):
            p = dict(zip(ls, vals))
            if not t.logic.consistent(p):
                continue
            if not (t.logic._sufficient_reference(p, "T") or t.logic._sufficient_reference(p, "F")):
                return False
    return True


# ---------- 평균 확인 수 최소화(88회차 2단계) ----------
# 정적 최소 집합·적응형 최악 확인 수는 아무것도 모르는 상태에서 '미확인 전부'와 같았다(기준식이 경로들의 OR 라 배제 확정에는 모든 경로를 깨야 함).
# 그래서 평균 확인 수를 최소화한다. 평균 = 각 질환의 일관된 결과 조합(진리표 일관 행)을 똑같이 센 평균 — 임상 확률이 아니라 조합 수 세기.
# 여러 질환은 서로 독립인 것으로 센다(같은 항목을 읽는 조건이 있으면 그 항목 결과가 그 조건들 값을 함께 정함).
def _weight(t: Target, assign: dict) -> int:
    return int(t._select(assign).sum())


def _expected(targets, policy, cost=None):
    """policy(known, assigns) → 다음 항목(None = 멈춤). 모든 질환이 확정될 때까지 묻는 평균 확인 수(조합 수 가중)."""
    def rec(known, assigns):
        if all(t.state_under(a) in ("MET", "NOT_MET", "INCONSISTENT") for t, a in zip(targets, assigns)):
            return 0.0
        it = policy(known, assigns)
        if it is None:
            return 0.0
        base = [_weight(t, a) for t, a in zip(targets, assigns)]
        tot, acc = 0.0, 0.0
        for out in _outcomes(targets, it):
            na = [dict(a) for a in assigns]
            for (ti, u), v in out:
                na[ti][u] = v
            w = 1.0
            for ti, (t, a) in enumerate(zip(targets, na)):
                w *= _weight(t, a) / base[ti] if base[ti] else 0.0
            if w == 0:
                continue
            tot += w
            acc += w * ((cost or {}).get(it, 1) + rec(known | {it}, tuple(na)))
        return acc / tot if tot else 0.0
    return rec(frozenset(), tuple({} for _ in targets))


def adaptive_expected(targets: list, cost: dict | None = None) -> dict:
    """평균 확인 부담이 가장 작은 적응형 순서(정확 — 메모이제이션 동적 계획). 반환: 평균, 첫 확인 항목.
    cost: 항목 → 부담(없으면 1 = 확인 횟수). 병원·진료과가 정하는 값(검사 부담·시간 등) — 이 코드는 값을 만들지 않는다."""
    items = _askable(targets)
    memo = {}

    def solve(known, assigns):
        if all(t.state_under(a) in ("MET", "NOT_MET", "INCONSISTENT") for t, a in zip(targets, assigns)):
            return 0.0, None
        key = (known, tuple(tuple(sorted(a.items())) for a in assigns))
        if key in memo:
            return memo[key]
        base = [_weight(t, a) for t, a in zip(targets, assigns)]
        best, first = float("inf"), None
        for it in items:
            if it in known:
                continue
            tot, acc = 0.0, 0.0
            for out in _outcomes(targets, it):
                na = [dict(a) for a in assigns]
                for (ti, u), v in out:
                    na[ti][u] = v
                w = 1.0
                for ti, (t, a) in enumerate(zip(targets, na)):
                    w *= _weight(t, a) / base[ti] if base[ti] else 0.0
                if w == 0:
                    continue
                tot += w
                acc += w * ((cost or {}).get(it, 1) + solve(known | {it}, tuple(na))[0])
            e = acc / tot if tot else float("inf")
            if e < best - 1e-12:
                best, first = e, it
        memo[key] = (best, first)
        return memo[key]

    e, first = solve(frozenset(), tuple({} for _ in targets))
    return {"expected": round(e, 4), "first": first}


def file_order(targets: list) -> list:
    """지식 파일에 조건이 처음 나오는 순서(질환 순서대로) — 비교 기준의 '정해진 순서'."""
    seen = []
    for t in targets:
        for n in _leaf_order(t.logic.root):
            it = t.leaf_item.get(n)
            if it and it not in seen:
                seen.append(it)
    return seen


def _leaf_order(node):
    t = node[0]
    if t == "LEAF":
        return [node[1]]
    if t == "NOT":
        return _leaf_order(node[1])
    kids = node[2] if t == "ATLEAST" else node[1]
    return [x for k in kids for x in _leaf_order(k)]


def expected_fixed_order(targets: list, cost: dict | None = None) -> float:
    """기준: 지식 파일 순서대로 묻되 모든 질환이 확정되면 멈춤(현실적인 순차 확인)."""
    order = file_order(targets)
    return round(_expected(targets, lambda known, assigns: next((i for i in order if i not in known), None), cost), 4)

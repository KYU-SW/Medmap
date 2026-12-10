"""87회차: Logic.sufficient 의 정확 동치 구현(넘파이 진리표). 요청 경로 속도용 — 의미는 _sufficient_reference 와 같다.

reference: p 의 모든 일관된 완성(남은 미확인 조건 전부 T/F)에서 eval == want 이고, 일관된 완성이 하나 이상 있으면 True.
여기서는 Logic 객체마다 미확인 조건 전체(n개)의 2^n 진리표를 한 번 만든다:
  C[r] = 행 r 배정이 일관적인가(같은 수치 값 조건들의 범위 모순 없음),  E[r] = 행 r 에서 논리식 값(모든 미확인이 배정되므로 2값).
질의 sufficient(p) = (p 와 맞는 행 ∧ C) 가 하나 이상이고 그 행 전부 E == want.
reference 와 다르게 처리할 수밖에 없는 경우(미확인 수 상한·p 에 미확인 밖 조건 등)는 reference 로 넘긴다(동치 유지).
"""
from __future__ import annotations

import itertools
import weakref

import numpy as np

from . import mds

MAX_N = 20          # 2^20 행(1M) 까지 진리표
_CACHE = weakref.WeakKeyDictionary()


def _table(lg):
    ent = lg.__dict__.get("_s87")   # 상태는 생성 후 바뀌지 않음(mds.Logic) — 객체당 한 번
    if ent is not None:
        return ent
    U = lg.unknowns()
    key = (tuple(U), tuple(sorted((k, v) for k, v in lg.status.items())))
    n = len(U)
    rows = np.arange(1 << n, dtype=np.int64)
    col = {u: ((rows >> i) & 1).astype(bool) for i, u in enumerate(U)}   # True = 'T'
    full_known = {k: v for k, v in lg.status.items() if v in ("T", "F")}
    ones = np.ones(1 << n, dtype=bool)

    def val(name):
        if name in col:
            return col[name]
        v = full_known.get(name)
        if v == "T":
            return ones
        if v == "F":
            return ~ones
        return None   # 미확인도 아니고 알려지지도 않음 — 아래에서 reference 로 넘김

    # 일관성: 같은 수치 키 그룹의 조건들(배정·알려진 값 포함) 범위가 함께 만족 가능한가
    C = ones.copy()
    for _k, names in lg.groups.items():
        present = [x for x in names if x in col or x in full_known]
        if len(present) < 2:
            continue
        free = [x for x in present if x in col]
        fixed = [(lg.leaves[x]["op"], lg.leaves[x]["value"], full_known[x] == "T") for x in present if x not in col]
        ok_mask = ~ones
        for combo in itertools.product((True, False), repeat=len(free)):
            cons = fixed + [(lg.leaves[x]["op"], lg.leaves[x]["value"], t) for x, t in zip(free, combo)]
            if mds.numeric_feasible(cons):
                sel = ones.copy()
                for x, t in zip(free, combo):
                    sel &= col[x] if t else ~col[x]
                ok_mask |= sel
        C &= ok_mask

    bad = []

    def ev(node):
        t = node[0]
        if t == "LEAF":
            v = val(node[1])
            if v is None:
                bad.append(node[1])
                return ones
            return v
        if t == "NOT":
            return ~ev(node[1])
        if t == "AND":
            out = ones.copy()
            for k in node[1]:
                out &= ev(k)
            return out
        if t == "OR":
            out = ~ones
            for k in node[1]:
                out |= ev(k)
            return out
        if t == "ATLEAST":
            cnt = np.zeros(1 << n, dtype=np.int32)
            for c in node[2]:
                cnt += ev(c)
            return cnt >= node[1]
        raise ValueError(t)

    E = ev(lg.root)
    ent = (key, U, col, C, E, bool(bad))
    lg._s87 = ent
    return ent


def sufficient(lg, p, want):
    U = lg.__dict__.get("_unk") or lg.unknowns()
    rest = [n for n in U if n not in p]
    if len(rest) > lg.SEM_MAX:            # reference 와 같은 근사 분기(의미 그대로)
        lg.semantic_exact = False
        return lg.eval(assign=p) == want
    if len(U) > MAX_N or any(k not in U for k in p) or any(v not in ("T", "F") for v in p.values()):
        return lg._sufficient_reference(p, want)
    _key, U2, col, C, E, bad = _table(lg)
    if bad:
        return lg._sufficient_reference(p, want)
    m = C.copy()
    for k, v in p.items():
        m &= col[k] if v == "T" else ~col[k]
    if not m.any():
        return False
    w = E if want == "T" else ~E
    if want not in ("T", "F"):
        return lg._sufficient_reference(p, want)
    return bool((w[m]).all())

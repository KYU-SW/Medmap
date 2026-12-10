"""89회차: 판정 취약성 — 진단 기준 판정(충족·불충족)이 바뀌려면 기록된 사실(있음·없음으로 확인된 조건)이 최소 몇 개 틀려야 하는가.

정확 계산: 확인된 조건 중 k 개(1, 2, …)의 참·거짓을 뒤집은 상태를 전부 만들어(수치 범위가 모순되는 상태는 제외 — mds.Logic.consistent)
3값 판정(mds.Logic.resolved — 모르는 조건은 모르는 채로)을 다시 계산하고, 판정이 처음 달라지는 가장 작은 k 와 그 조합을 돌려준다.
'판정이 달라짐' = 충족 → 불충족 또는 판정 불가, 불충족 → 충족 또는 판정 불가.
확률·가중치 없음. 어떤 사실이 틀릴 가능성이 높은지는 다루지 않는다(그건 의사 판단) — '이 판정이 몇 개 사실에 기대고 있는가'만.
"""
from __future__ import annotations

from itertools import combinations

from . import mds

MAX_K = 3
MAX_OBSERVED = 16


def fragility(root, leaves: dict, status: dict, max_k: int = MAX_K) -> dict:
    lg0 = mds.Logic(root, leaves, status)
    cur = lg0.resolved()[0]
    names = sorted(mds.leaf_names(root))
    obs = [n for n in names if status.get(n) in ("T", "F")]
    out = {"state": {"T": "MET", "F": "NOT_MET", "U": "UNDETERMINED"}[cur], "n_observed": len(obs), "min_flips": None, "flip_sets": [], "exact": True}
    if cur == "U" or not obs:
        return out
    if len(obs) > MAX_OBSERVED:
        out["exact"] = False
        return out
    for k in range(1, min(max_k, len(obs)) + 1):
        hits = []
        for comb in combinations(obs, k):
            st = dict(status)
            for n in comb:
                st[n] = "F" if status[n] == "T" else "T"
            lg = mds.Logic(root, leaves, st)
            if not lg.consistent({}):
                continue
            new = lg.resolved()[0]
            if new != cur:
                hits.append({"flip": list(comb), "to": {"T": "MET", "F": "NOT_MET", "U": "UNDETERMINED"}[new]})
        if hits:
            out["min_flips"] = k
            out["flip_sets"] = hits
            return out
    out["min_flips_gt"] = min(max_k, len(obs))   # 최대 k 까지 뒤집어도 안 바뀜
    return out

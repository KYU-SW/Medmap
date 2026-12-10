"""EXP-DO-01B 공개용 수치 선별 — 봉인 사례(cases)에서 공개 후보 칸을 사례 집합으로 다시 만들고,
1차(1~9 가림) + 2차(행 단위 보완 가림) + 3차(교차 포함 관계 역산 점검, 01A cross_suppress 와 같은 방식 + 군 전체·행 합집합 포함)를 적용한다.
판정 코드가 아니다(FREEZE 대상 아님). 봉인 파일을 읽기만 하고, 출력은 공개 가능한 칸만 표준출력 JSON 으로 낸다(파일 미생성).
사용: ~/ai_env/bin/python -B make_public_results.py <봉인 reapply_sealed.json>
"""
from __future__ import annotations

import bisect
import itertools
import json
import sys

MASK = "MASKED"
METHODS = ("M0", "M1", "M3", "M4")
GROUPS = ("PE_POS", "PE_NEG", "PE_NEG_EXAC")


def groups(e):
    return [e["label"]] + (["PE_NEG_EXAC"] if e["label"] == "PE_NEG" and e["exac_subgroup"] else [])


def build_cells(cases):
    """공개 후보 칸: (행 id, 열) → 사례 집합 bitset. 행 = 분할(같은 행 칸들의 합 = 군 n)."""
    def bits(pred):
        b = 0
        for i, e in enumerate(cases):
            if pred(e):
                b |= 1 << i
        return b
    cells = {}
    for g in GROUPS:
        cells[(("n", g), "n")] = bits(lambda e, g=g: g in groups(e))
        for m in METHODS:
            decs = sorted({e["timepoints"]["T1"][m] for e in cases})
            for d in decs:
                cells[(("dec", "T1", m, g), d)] = bits(lambda e, g=g, m=m, d=d: g in groups(e) and e["timepoints"]["T1"][m] == d)
        hemo = lambda e: e["timepoints"]["T1"]["concept_states"].get("CC_HEMOPTYSIS") == "CONFIRMED_POSITIVE"  # noqa: E731
        cells[(("hemo", g), "hit")] = bits(lambda e, g=g: g in groups(e) and hemo(e))
        cells[(("hemo", g), "no_hit")] = bits(lambda e, g=g: g in groups(e) and not hemo(e))
    return cells


def find_leaks(cells, public):
    rows = {}
    for (row, col), b in cells.items():
        if public[(row, col)]:
            rows.setdefault(row, []).append(b)
    sets = {}
    for row, bs in rows.items():
        for r in range(1, len(bs) + 1):
            for comb in itertools.combinations(bs, r):
                u = 0
                for x in comb:
                    u |= x
                sets.setdefault(u, row)
    items = sorted(((bin(u).count("1"), u, row) for u, row in sets.items()), key=lambda x: x[0])
    counts = [x[0] for x in items]
    leaks = []
    for cx, ux, rx in items:
        lo, hi = bisect.bisect_left(counts, cx - 9), bisect.bisect_left(counts, cx)
        for cy, uy, ry in items[lo:hi]:
            if uy & ~ux == 0 and 0 < cx - cy < 10:
                leaks.append((rx, ry, cx - cy))
    return leaks


def main(path):
    d = json.load(open(path, encoding="utf-8"))
    cases = d["cases"]
    cells = build_cells(cases)
    cnt = {k: bin(b).count("1") for k, b in cells.items()}
    public = {k: not (0 < v < 10) for k, v in cnt.items()}
    rows = {}
    for (row, col) in cells:
        rows.setdefault(row, []).append(col)
    for row, cols in rows.items():                                  # 2차: 행에 가린 칸이 하나라도 있으면 행 전체 가림
        if any(not public[(row, c)] for c in cols):
            for c in cols:
                public[(row, c)] = False
    masked_rows = []
    for _ in range(200):                                            # 3차: 교차 포함 관계 역산
        leaks = find_leaks(cells, public)
        if not leaks:
            break
        rx, ry, _d = leaks[0]
        target = next(r for r in (ry, rx) if r[0] != "n")
        for c in rows[target]:
            public[(target, c)] = False
        masked_rows.append("|".join(map(str, target)))
    out = {"|".join(map(str, row)) + "|" + col: (cnt[(row, col)] if public[(row, col)] else MASK) for (row, col) in cells}
    small = [k for k, v in out.items() if isinstance(v, int) and 0 < v < 10]
    print(json.dumps({"cells": out, "cross_masked_rows": masked_rows, "small_exposed": small,
                      "residual_leaks": len(find_leaks(cells, public))}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])

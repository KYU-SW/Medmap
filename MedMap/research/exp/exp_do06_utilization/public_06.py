"""run06 봉인 결과 → 공개 후보 집계. 1~9 칸 묶음 전체 가림 + 같은 시점·항목 묶음 연결 가림 + T0/T1 차분 1~9 가림 + 조건(R1·R3) 간 차분 1~9 가림.
묶음 = 합이 환자 수(178)·시점 수가 되는 범주 집합. 사용: --sealed <run06_sealed.json> --out <파일>"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

MIN = 10
SECTIONS = ("avail", "levels", "F3a_base_vs_K1shared", "F3b_K1shared_vs_K1", "F3c_new_module_status", "F0_shared", "F5_B3_FLAT", "F6", "F7",
            "fallback", "l5_removal", "pe_copd_status", "review_actions")


def gkey(sec, k):
    p = k.split(":")
    if sec in ("avail", "levels"):
        return ":".join(p[:2])                                  # 시점:항목
    if sec in ("F3c_new_module_status", "pe_copd_status"):
        return ":".join(p[:2])                                  # 시점:모듈
    if sec == "l5_removal":
        return p[0]
    if sec == "review_actions":
        return p[0]                                             # 시점
    return sec


def link(sec, g):
    return f"item|{g}" if sec in ("avail", "levels") else None


def mask(res: dict) -> dict:
    conds = [c for c in res if c.startswith("R")]
    G = {}
    for c in conds:
        for sec in SECTIONS:
            g = defaultdict(dict)
            for k, v in (res[c].get(sec) or {}).items():
                g[gkey(sec, k)][k] = v
            for gk, cells in g.items():
                G[(c, sec, gk)] = cells
    bad = {k for k, cells in G.items() if any(0 < v < MIN for v in cells.values())}

    def diff_bad(a, b):
        ca, cb = G.get(a, {}), G.get(b, {})
        return any(0 < abs(ca.get(x, 0) - cb.get(x, 0)) < MIN for x in set(ca) | set(cb))
    changed = True
    while changed:
        changed = False
        for (c, sec, gk) in list(G):
            k = (c, sec, gk)
            if k in bad:
                continue
            peers = []
            if link(sec, gk):
                peers += [(c, s2, gk) for s2 in ("avail", "levels")]
            if sec in ("avail", "levels") and gk.startswith(("T0:", "T1:")):
                other = ("T1:" if gk.startswith("T0:") else "T0:") + gk[3:]
                t = {x.replace(gk, other, 1): y for x, y in G[k].items()}
                if any(0 < abs(v - G.get((c, sec, other), {}).get(x, 0)) < MIN for x, v in t.items()):
                    bad |= {k, (c, sec, other)}
                    changed = True
                    continue
            peers += [(c2, sec, gk) for c2 in conds if c2 != c]
            if any(p in bad for p in peers if p in G and p[0] == c) or any(p in G and p[0] != c and diff_bad(k, p) for p in peers):
                bad |= {k} | {p for p in peers if p in G and p[0] != c and diff_bad(k, p)}
                changed = True
    out = {"n_cases": res.get("n_cases"), "unit_alias": res.get("unit_alias"), "min_cell": MIN, "groups": {}}
    for (c, sec, gk), cells in G.items():
        out["groups"][f"{c}|{sec}|{gk}"] = {"MASKED_GROUP": sorted(cells)} if (c, sec, gk) in bad else cells
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sealed", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    o = Path(a.out)
    if o.exists():
        raise SystemExit("출력 파일이 이미 있음")
    o.write_text(json.dumps(mask(json.loads(Path(a.sealed).read_text(encoding="utf-8"))), ensure_ascii=False, indent=1), encoding="utf-8")
    print("PUBLIC_CANDIDATE_WRITTEN")

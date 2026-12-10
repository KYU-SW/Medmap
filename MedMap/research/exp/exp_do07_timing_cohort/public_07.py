"""run07 봉인 결과 → 공개 후보. 묶음 = (절, 시점, 항목) 의 범주 집합. 1~9 칸 묶음 가림 + 같은 절·항목의 다른 시점과 차이 1~9 → 둘 다 가림
+ R2/R3 같은 묶음 차이 1~9 → 둘 다 가림(반복 적용)."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

MIN = 10
PAIR = {}
for _x in ("status", "avail", "review"):
    PAIR.setdefault(f"R2_{_x}", []).extend([f"R3_{_x}", f"R3b_{_x}"])
    PAIR.setdefault(f"R3_{_x}", []).extend([f"R2_{_x}", f"R3b_{_x}"])
    PAIR.setdefault(f"R3b_{_x}", []).extend([f"R2_{_x}", f"R3_{_x}"])


def split(sec, k):
    p = k.split(":")
    if len(p) >= 3:
        return p[0], ":".join(p[1:-1])        # 시점, 항목
    if len(p) == 2:
        return p[0], ""
    return "", ""


def mask(res):
    G = defaultdict(dict)
    for sec, d in res.items():
        if not isinstance(d, dict):
            continue
        for k, v in d.items():
            tp, item = split(sec, k)
            G[(sec, tp, item)][k] = v
    bad = {g for g, c in G.items() if any(isinstance(v, int) and 0 < v < MIN for v in c.values())}

    def strip(k):
        return k.split(":", 1)[1] if ":" in k else k
    changed = True
    while changed:
        changed = False
        for g, cells in G.items():
            if g in bad:
                continue
            sec, tp, item = g
            peers = [(sec, t2, item) for (s2, t2, i2) in G if s2 == sec and i2 == item and t2 != tp]
            if sec in PAIR:
                peers += [(p2, tp, item) for p2 in PAIR[sec]]
            for p in peers:
                if p not in G:
                    continue
                a = {strip(k): v for k, v in cells.items()}
                b = {strip(k): v for k, v in G[p].items()}
                if p in bad or any(0 < abs(a.get(x, 0) - b.get(x, 0)) < MIN for x in set(a) | set(b)):
                    if p in bad and not any(0 < abs(a.get(x, 0) - b.get(x, 0)) < MIN for x in set(a) | set(b)):
                        continue
                    bad |= {g, p}
                    changed = True
                    break
    out = {"n_cases": res.get("n_cases"), "min_cell": MIN, "groups": {}}
    for g, cells in G.items():
        out["groups"]["|".join(g)] = {"MASKED_GROUP": sorted(cells)} if g in bad else cells
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sealed", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if Path(a.out).exists():
        raise SystemExit("출력 파일이 이미 있음")
    Path(a.out).write_text(json.dumps(mask(json.loads(Path(a.sealed).read_text(encoding="utf-8"))), ensure_ascii=False, indent=1), encoding="utf-8")
    print("PUBLIC_CANDIDATE_WRITTEN")

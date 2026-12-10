"""봉인 결과(sealed_v5.json) → 공개 후보 집계(사용자 실행용). 환자 수준 정보 없음, 1~9 칸 가림, 가린 칸이 있는 묶음은 묶음 전체 가림(차분 역산 방지).
입력: --sealed <봉인 폴더/sealed_v5.json> (또는 합성 dry-run JSON 시험용). 출력: --out <파일> (봉인 폴더 밖). 시간·메모리는 수치 그대로(환자 수준 아님).
이 출력도 사용자가 먼저 확인한 뒤에만 외부 검토 자료로 쓴다. 이전 공개물과의 차분 역산 점검은 사용자 확인 항목(이 스크립트는 같은 실행 안 묶음만 점검)."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

GROUP_KEYS = ("avail", "avail_secondary", "levels", "F0", "F1", "F2", "F3", "F5_B2_B3", "F5_B3_FLAT", "F6", "F7", "F9", "l5", "merge", "ctx", "fallback")
MIN_CELL = 10


def group_of(section, key):
    parts = key.split(":")
    if section in ("avail", "avail_secondary", "levels"):
        return ":".join(parts[:2])                       # 시점:항목 묶음
    if section in ("l5", "ctx", "F2"):
        return parts[0]
    return section


def mask(res: dict) -> dict:
    out = {"stopped": res.get("stopped"), "time": res.get("time"), "memory": res.get("memory"), "min_cell": MIN_CELL, "groups": {}}
    for sec in GROUP_KEYS:
        g = defaultdict(dict)
        for k, v in (res.get(sec) or {}).items():
            g[group_of(sec, k)][k] = v
        for gk, cells in g.items():
            small = any(0 < v < MIN_CELL for v in cells.values())
            out["groups"][f"{sec}|{gk}"] = {"MASKED_GROUP": sorted(cells)} if small else cells
    # 묶음 간 역산 방지(2026-11-28 실데이터 1차 출력에서 23경로 발견): 같은 '시점:항목'의 avail·avail_secondary·levels, 그리고 l5 항목 ↔ T1:항목을 함께 가림
    def link(k):
        sec, gk = k.split("|", 1)
        if sec in ("avail", "avail_secondary", "levels"):
            return gk
        if sec == "l5":
            return f"T1:{gk}"
        return None
    G = out["groups"]
    # 시점 간 차분 방지: 같은 절·항목·상태의 T0 과 T1 값 차이가 1~9 이면 두 시점 묶음 모두 가림
    for k, v in list(G.items()):
        sec, gk = k.split("|", 1)
        if sec in ("avail", "avail_secondary", "levels") and gk.startswith("T0:"):
            k1 = f"{sec}|T1:{gk[3:]}"
            v1 = G.get(k1)
            if "MASKED_GROUP" in v or not v1 or "MASKED_GROUP" in v1:
                continue
            for c, x in v.items():
                y = v1.get("T1:" + c[3:], 0)
                if 0 < abs(x - y) < MIN_CELL:
                    G[k], G[k1] = {"MASKED_GROUP": sorted(v)}, {"MASKED_GROUP": sorted(v1)}
                    break
    changed = True
    while changed:
        changed = False
        bad = {link(k) for k, v in G.items() if "MASKED_GROUP" in v and link(k)}
        for k, v in list(G.items()):
            if link(k) in bad and "MASKED_GROUP" not in v:
                G[k] = {"MASKED_GROUP": sorted(v)}
                changed = True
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

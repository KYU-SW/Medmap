"""87회차 실제 자료 채점(docs/PREREG_REAL87.md 정의). 사용: python real87/score_real87.py <jsonl glob 패턴> [<비교 glob 패턴 — 같은 체류 대응 차이>]
출력: 집계 숫자만(json). 환자 단위 행은 출력하지 않음."""
import glob, json, random, sys
from collections import defaultdict

CONCERN_STAGE = {"INSUFFICIENT", "CONTRADICTED", "SUFFICIENT_WITH_CONFLICT"}


def load(pat):
    rs = {}
    for f in sorted(glob.glob(pat)):
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                rs[r["stay_id"]] = r
    return rs


def label(r, key="final_dz"):
    """정답: 입원 안 함 → None · 퇴원 진단 행 0(n_dx_rows 0/없음) → None(87회차 심사: 죽은 조건 수정) · 같은 질환 있음 → CONFIRMED · 없음 → NOT_AT_DISCHARGE."""
    if not r.get("admitted") or not r.get("n_dx_rows"):
        return None
    fd = r.get(key) or []
    return "CONFIRMED" if r["ed_dz"] in fd else "NOT_AT_DISCHARGE"


def concern(r):
    return (r.get("stage") in CONCERN_STAGE) or bool(r.get("refuting")) or r.get("criteria_state") == "NOT_MET"


def boot_diff(rows, key, n=2000, seed=87):
    """환자 단위 부트스트랩: P(key|NOT) − P(key|CONF) 95% 구간."""
    by = defaultdict(list)
    for r in rows:
        by[r["subject_id"]].append(r)
    subs = list(by)
    rng = random.Random(seed)
    ds = []
    for _ in range(n):
        s = [r for x in (rng.choice(subs) for _ in subs) for r in by[x]]
        a = [key(r) for r in s if label(r) == "NOT_AT_DISCHARGE"]
        b = [key(r) for r in s if label(r) == "CONFIRMED"]
        if a and b:
            ds.append(sum(a) / len(a) - sum(b) / len(b))
    ds.sort()
    return [round(ds[int(0.025 * len(ds))], 3), round(ds[int(0.975 * len(ds)) - 1], 3)] if ds else None


def summary(rs):
    out = {}
    groups = defaultdict(list)
    for r in rs.values():
        groups[r["ed_dz"]].append(r)
    groups["ALL"] = list(rs.values())
    for dz, rows in groups.items():
        ok = [r for r in rows if not r.get("error")]
        lab = [r for r in ok if label(r)]
        conf = [r for r in lab if label(r) == "CONFIRMED"]
        nots = [r for r in lab if label(r) == "NOT_AT_DISCHARGE"]
        rate = lambda xs, f: round(sum(f(x) for x in xs) / len(xs), 3) if xs else None
        alt_need = [r for r in nots if set(r.get("final_dz") or []) - {r["ed_dz"]}]
        alt_hit = [r for r in alt_need if (set(r.get("final_dz") or []) - {r["ed_dz"]}) & set((r.get("alts") or []) + (r.get("comorb") or []))]
        ms = sorted(r["ms"] for r in ok if r.get("ms") is not None)
        out[dz] = {"stays": len(rows), "errors": len(rows) - len(ok), "no_label(not admitted)": len(ok) - len(lab), "confirmed": len(conf), "not_at_discharge": len(nots),
                   "concern_rate_not_at_discharge": rate(nots, concern), "concern_rate_confirmed": rate(conf, concern),
                   "concern_diff_95ci": boot_diff(lab, concern) if conf and nots else None,
                   "criteria_MET_confirmed": rate(conf, lambda r: r.get("criteria_state") == "MET"), "criteria_MET_not": rate(nots, lambda r: r.get("criteria_state") == "MET"),
                   "criteria_UNDETERMINED_all": rate(ok, lambda r: r.get("criteria_state") == "UNDETERMINED"),
                   "stage_dist": dict(sorted({s: sum(1 for r in ok if r.get("stage") == s) for s in {r.get("stage") for r in ok}}.items(), key=lambda kv: str(kv[0]))),
                   "alt_hit": f"{len(alt_hit)}/{len(alt_need)}", "ms_median": ms[len(ms) // 2] if ms else None, "ms_p95": ms[int(0.95 * (len(ms) - 1))] if ms else None,
                   "claim_errors": sum(r.get("claim_errors", 0) for r in ok), "contract_violations": sum(r.get("contract_violations", 0) for r in ok)}
    return out


def paired_boot(a, b, n=2000, seed=87):
    """같은 체류 FULL−비교 차이: Δ경고율(NOT 군)·Δ경고율(CONFIRMED 군) 환자 단위 부트스트랩 95% 구간."""
    rows = [(r, b[s]) for s, r in a.items() if s in b and not r.get("error") and not b[s].get("error") and label(r)]
    by = defaultdict(list)
    for r, q in rows:
        by[r["subject_id"]].append((r, q))
    subs = list(by)
    rng = random.Random(seed)
    out = {}
    for grp in ("NOT_AT_DISCHARGE", "CONFIRMED"):
        ds = []
        for _ in range(n):
            s = [x for k in (rng.choice(subs) for _ in subs) for x in by[k] if label(x[0]) == grp]
            if s:
                ds.append(sum(concern(r) for r, _ in s) / len(s) - sum(concern(q) for _, q in s) / len(s))
        ds.sort()
        pts = [x for x in rows if label(x[0]) == grp]
        point = (sum(concern(r) for r, _ in pts) - sum(concern(q) for _, q in pts)) / len(pts) if pts else None
        out[grp] = {"n": len(pts), "delta_concern": round(point, 3) if point is not None else None,
                    "ci95": [round(ds[int(0.025 * len(ds))], 3), round(ds[int(0.975 * len(ds)) - 1], 3)] if ds else None}
    return out


def paired(a, b):
    """같은 체류 FULL vs 비교: 경고 판정이 바뀐 수(군별)."""
    out = defaultdict(lambda: {"n": 0, "concern_full_only": 0, "concern_cmp_only": 0, "both": 0})
    for sid, r in a.items():
        q = b.get(sid)
        if not q or r.get("error") or q.get("error") or not label(r):
            continue
        k = f"{r['ed_dz']}|{label(r)}"
        o = out[k]
        o["n"] += 1
        c1, c2 = concern(r), concern(q)
        o["concern_full_only"] += c1 and not c2
        o["concern_cmp_only"] += c2 and not c1
        o["both"] += c1 and c2
    return dict(out)


if __name__ == "__main__":
    A = load(sys.argv[1])
    res = {"summary": summary(A)}
    if len(sys.argv) > 2:
        B = load(sys.argv[2])
        res["compare_summary"] = summary(B)
        res["paired"] = paired(A, B)
        res["paired_bootstrap_all"] = paired_boot(A, B)
    print(json.dumps(res, ensure_ascii=False, indent=1))

"""EXP-DO-08 공개 집계(PREREG_08 §16). 봉인 집계 JSON → 가림 공개본 + 기계 점검. 환자 단위 부분(_patient_level_sealed)은 읽지도 복사하지도 않는다.

가림 규칙
  R1 모든 정수 1~9 → "<10".
  R2 혼동표 dict(tp·fp·fn·tn 중 하나라도 1~9)의 비율 지표 전부 가림. 예산 dict 는 발견 기대·여분(pos−발견)·경고 음성이 1~9 범위면 비율 가림.
  R3 n·pos 가 있는 모집단 dict 에서 pos < 10 또는 n−pos < 10 이면 그 dict 의 지표 전체를 INSUFFICIENT_SAMPLE 로.
  R4 개수 표(flow·lab availability·failures·time patterns·clinical_scores·cdss_equality): 같은 묶음(키 마지막 성분 제외)에 1~9 칸이 있으면 묶음 전체 가림,
     키 성분 하나만 다른 두 칸의 차가 1~9 면 둘 다 가림(반복).
  R5 other_analyses·subgroups 의 n·pos: 계열 안 모든 쌍의 차가 1~9 면 해당 항목 가림.
점검(check): 공개본에 1~9 정수 0개, R4·R5 차분 0개여야 PASS. PASS 가 아니면 파일을 쓰지 않는다.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

MIN = 10
MASK = "<10"
RATIO_KEYS = ("sens", "spec", "ppv", "npv", "acc", "bal_acc", "detection_rate", "missed_rate", "abstain_rate", "auroc", "auprc", "auprc_lift",
              "det_0.10_common_cut", "on_decided")
COUNT_TABLES = ("flow", "failures", "time_detection_patterns", "clinical_scores", "cdss_equality", "cohort_flow_loader")   # 2026-11-29 1차 공개본 역산 발견 후 cohort_flow_loader 추가


def small(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 < v < MIN


def small_f(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < round(v, 6) < MIN


def mask_tree(o):
    if isinstance(o, dict):
        o = {k: mask_tree(v) for k, v in o.items() if k != "_patient_level_sealed"}
        if {"n", "pos"} <= set(o) and isinstance(o["n"], int) and isinstance(o["pos"], int) and (o["pos"] < MIN or o["n"] - o["pos"] < MIN):
            return {"n": MASK if small(o["n"]) else o["n"], "pos": MASK if small(o["pos"]) else o["pos"], "status": "INSUFFICIENT_SAMPLE"}
        if any(small(o.get(k)) for k in ("tp", "fp", "fn", "tn")):
            for k in RATIO_KEYS:
                if k in o:
                    o[k] = MASK
        if "exp_detected" in o:
            pos = None if o.get("detection_rate") in (None, 0) else o["exp_detected"] / o["detection_rate"]
            if small_f(o["exp_detected"]) or (pos is not None and small_f(pos - o["exp_detected"])) or small_f(o.get("exp_alert_neg", 0)):
                for k in ("exp_detected", "detection_rate", "ppv", "missed_rate", "exp_alert_neg", "var_detected"):
                    if k in o:
                        o[k] = MASK
        if "obs_pos" in o and (small(o["obs_pos"]) or small(o.get("n", 0) - o["obs_pos"] if isinstance(o.get("n"), int) else 0)):
            o["obs_pos"] = MASK
            o["mean_pred"] = MASK
        return {k: (MASK if small(v) else v) for k, v in o.items()}
    if isinstance(o, list):
        return [mask_tree(v) for v in o]
    return o


def mask_count_table(d: dict) -> dict:
    d = dict(d)
    changed = True
    while changed:
        changed = False
        fam = collections.defaultdict(list)
        for k in d:
            fam[k.rsplit(":", 1)[0]].append(k)
        for f, ks in fam.items():
            if any(small(d[k]) for k in ks) and any(isinstance(d[k], int) for k in ks):
                for k in ks:
                    d[k] = MASK
                changed = True
        ints = {k: v for k, v in d.items() if isinstance(v, int) and not isinstance(v, bool)}
        parts = {k: k.split(":") for k in ints}
        for a in ints:
            for b in ints:
                if a < b and len(parts[a]) == len(parts[b]) and sum(x != y for x, y in zip(parts[a], parts[b])) == 1 and small(abs(ints[a] - ints[b])):
                    if d[a] != MASK or d[b] != MASK:
                        d[a] = d[b] = MASK
                        changed = True
    return d


def mask_family_diffs(items: dict) -> dict:
    """items: {이름: {'n':…, 'pos':…, …}} — 계열 안 n·pos 차분 1~9 가림."""
    for fld in ("n", "pos"):
        changed = True
        while changed:
            changed = False
            vals = {k: v.get(fld) for k, v in items.items() if isinstance(v, dict) and isinstance(v.get(fld), int)}
            for a in vals:
                for b in vals:
                    if a < b and small(abs(vals[a] - vals[b])):
                        items[a][fld] = items[b][fld] = MASK
                        changed = True
                        break
                if changed:
                    break
    return items


def collapse_flow_labels(f: dict) -> dict:
    """변경 1(2026-11-29, 1차 공개본 역산 발견 후): 시점 행(T_*:참조:주문:라벨)은 라벨을 합쳐 공개. 라벨 구분은 primary_set 행만."""
    out = collections.Counter()
    for k, v in f.items():
        parts = k.split(":")
        if parts[0].startswith("T_") and len(parts) == 4 and "departed" not in k:
            out[":".join(parts[:3])] += v
        else:
            out[k] += v
    return dict(out)


def complementary(d: dict) -> dict:
    """합계를 공유할 수 있는 모든 묶음(키 성분 일부를 뺀 나머지가 같은 칸들)에서 가린 칸이 정확히 1개면 가장 작은 공개 정수 칸을 추가로 가린다(반복)."""
    from itertools import combinations
    d = dict(d)
    keys = [k for k in d if isinstance(d[k], (int, str))]
    parts = {k: k.split(":") for k in keys}
    changed = True
    while changed:
        changed = False
        for L in sorted({len(p) for p in parts.values()}):
            ks = [k for k in keys if len(parts[k]) == L]
            for r in range(1, L):
                for drop in combinations(range(L), r):
                    fam = collections.defaultdict(list)
                    for k in ks:
                        fam[tuple(x for i, x in enumerate(parts[k]) if i not in drop)].append(k)
                    for g in fam.values():
                        if len(g) < 2:
                            continue
                        masked = [k for k in g if d[k] == MASK]
                        vis = [k for k in g if isinstance(d[k], int) and not isinstance(d[k], bool) and d[k] > 0]
                        if len(masked) == 1 and vis:
                            d[min(vis, key=lambda k: d[k])] = MASK
                            changed = True
    return d


def count_table(d: dict) -> dict:
    return complementary(mask_count_table(d))


def build(sealed: dict) -> dict:
    pub = {}
    for k, v in sealed.items():
        if k == "_patient_level_sealed":
            continue
        if k == "flow":
            pub[k] = count_table(collapse_flow_labels(v))
        elif k == "failures":
            fz = {g: (count_table(c) if isinstance(c, dict) else (MASK if small(c) else c)) for g, c in v.items()}
            for a, b in (("F5_M2miss_M3hit", "F6_M2hit_M3miss"), ("F7_G1_M2miss", "F8_G0_M2miss")):   # 차·합이 다른 공개 지표로 계산되는 쌍
                if isinstance(fz.get(a), dict) and isinstance(fz.get(b), dict) and MASK in (fz[a].get("n"), fz[b].get("n")):
                    fz[a] = {kk: MASK for kk in fz[a]}
                    fz[b] = {kk: MASK for kk in fz[b]}
            pub[k] = fz
        elif k in COUNT_TABLES:
            pub[k] = count_table(v)
        elif k == "lab_availability_primary_set":
            pub[k] = {t: count_table(c) for t, c in v.items()}
        elif k == "subgroups":
            sg = {g: mask_tree({**row, "lab_state": count_table(row.get("lab_state", {}))}) for g, row in v.items()}
            pub[k] = mask_family_diffs(sg)
        elif k == "other_analyses":
            pub[k] = mask_family_diffs({n: mask_tree(r) for n, r in v.items()})
        else:
            pub[k] = mask_tree(v)
    return pub


def check(pub) -> list:
    bad = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "_patient_level_sealed":
                    bad.append(f"{path}/{k}:PATIENT_LEVEL")
                walk(v, f"{path}/{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        elif small(o):
            bad.append(f"{path}:SMALL_INT")
    walk(pub, "")
    for k in COUNT_TABLES:
        tabs = [pub.get(k, {})] if k != "failures" else [c for c in pub.get(k, {}).values() if isinstance(c, dict)]
        for t in tabs:
            ints = {a: v for a, v in t.items() if isinstance(v, int) and not isinstance(v, bool)}
            for a in ints:
                for b in ints:
                    if a < b and len(a.split(":")) == len(b.split(":")) and sum(x != y for x, y in zip(a.split(":"), b.split(":"))) == 1 and small(abs(ints[a] - ints[b])):
                        bad.append(f"{k}:{a}~{b}:DIFF")
    tabs = [(k, pub.get(k, {})) for k in COUNT_TABLES if k != "failures"] + [(f"failures:{g}", c) for g, c in pub.get("failures", {}).items() if isinstance(c, dict)] \
        + [(f"lab:{t}", c) for t, c in pub.get("lab_availability_primary_set", {}).items()]
    for name, t in tabs:
        if isinstance(t, dict) and complementary(t) != t:
            bad.append(f"{name}:SINGLE_MASKED_IN_FAMILY")
    fl = pub.get("flow", {})
    if any(k.startswith("T_") and len(k.split(":")) == 4 and "departed" not in k for k in fl):
        bad.append("flow:LABEL_SPLIT_TIMEPOINT_ROWS")
    for k in ("other_analyses", "subgroups"):
        for fld in ("n", "pos"):
            vals = {a: v.get(fld) for a, v in pub.get(k, {}).items() if isinstance(v, dict) and isinstance(v.get(fld), int)}
            for a in vals:
                for b in vals:
                    if a < b and small(abs(vals[a] - vals[b])):
                        bad.append(f"{k}:{a}~{b}:{fld}:DIFF")
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sealed", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    sealed = json.loads(Path(a.sealed).read_text(encoding="utf-8"))
    pub = build(sealed)
    bad = check(pub)
    if bad:
        print(f"PUBLIC_CHECK_FAIL n={len(bad)}")                   # 사유 경로만 개수로 — 값은 출력하지 않음
        return 2
    Path(a.out).write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PUBLIC_CHECK_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

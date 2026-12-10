"""E5·E6(DEV2-A: 방법 비교·R1 기저치 선택·동작점 고정) / E7(DEV2-B: 고정값 그대로 확인·성공 조건). ai_env python.
  e567_eval_b12e.py select   → outputs/e6_operating_points.json (A 만 사용)
  e567_eval_b12e.py check    → outputs/e7_devB_check.json (B, e6 파일 고정값만 — 재선택 금지)
규칙(PREREG_B12E + AMEND1): 동작점 100입원당 ≤25 중 가장 가까운 단계, 동점이면 θ 큰 쪽; 모두 25 초과면 경고 최소 단계. R1 정의 선택 = A 동작점 (a) 민감도 최대, 0.01 미만 차는 (i)<(iii)<(ii)<(iv)."""
from __future__ import annotations

import json
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected"
THETAS = (1.5, 2.0, 3.0)
DEFS = ("i_recent", "iii_min", "ii_median", "iv_engine")
TARGET = 25.0
SEED = 20261204


def ts(s):
    return datetime.fromisoformat(s)


def features(part):
    pred = {json.loads(l)["hadm_id"]: json.loads(l) for l in (LP / f"pred_{part}.jsonl").read_text(encoding="utf-8").splitlines()}
    meta = pl.read_parquet(LP / "ref_meta.parquet").filter(pl.col("part") == part)
    kd = {r["hadm_id"]: r for r in pl.read_parquet(LP / f"ref_kdigo_{part}.parquet").iter_rows(named=True)}
    rows = []
    reqs = {json.loads(l)["hadm_id"]: json.loads(l) for l in (LP / f"req_{part}.jsonl").read_text(encoding="utf-8").splitlines()}
    for m in meta.iter_rows(named=True):
        h = m["hadm_id"]
        p, x = pred[h], reqs[h]
        T, adm, es = ts(x["req"]["as_of"]), ts(x["aux"]["admit"]), ts(x["req"]["encounter_start"])
        scr = sorted((ts(l["collected_at"]), l["value"]) for l in x["req"]["labs"] if l["test"] == "SCR" and str(l.get("unit") or "").lower() == "mg/dl")
        pre = [v for t, v in scr if adm - timedelta(days=365) <= t <= adm - timedelta(days=7)]
        pre_t = [(t, v) for t, v in scr if adm - timedelta(days=365) <= t <= adm - timedelta(days=7)]
        stay = [(t, v) for t, v in scr if t >= min(es, adm - timedelta(hours=24))]
        cur = max((v for _, v in stay), default=None)
        base = {"i_recent": max(pre_t)[1] if pre_t else None, "ii_median": statistics.median(pre) if pre else None, "iii_min": min(pre) if pre else None}
        ratio = {k: (cur / b if cur and b else None) for k, b in base.items()}
        ratio["iv_engine"] = p.get("older_ratio")
        abs48 = any(timedelta(0) < t - s <= timedelta(hours=48) and v - u >= 0.3 - 1e-9 for t, v in stay for s, u in scr)
        flat_r = 0.0
        for t, v in stay:
            prev7 = [u for s, u in scr if timedelta(0) < t - s <= timedelta(days=7)]
            if prev7:
                flat_r = max(flat_r, v / min(prev7))
        k = kd[h]
        rows.append({"h": h, "s": m["subject_id"], "y": bool(k["kdigo_a"]), "y_b": bool(k["kdigo_b"]), "y_icd": bool(m["icd_aki"]), "y_uo": bool(k["uo_a"]), "uo_ev": bool(k["uo_evaluable"]),
                     "ckd": m["known_ckd"], "hf": m["known_hf"], "dial": m["dialysis_flag"], "dial12c": m["dialysis_dx_prior"],
                     "m10a": bool(p.get("m10a")), "m10b": bool(p.get("m10b")), "b11e": bool(p.get("b11e")), "b11f": bool(p.get("b11f")),
                     "abs48": abs48, "flat_r": flat_r, "ratio": ratio, "blocked": bool(p.get("blocked"))})
    return rows


def method(r, name, d=None, th=None, lvl=None):
    R1 = (lambda: (r["ratio"].get(d) or 0) >= th)
    if name == "FLAT":
        return r["abs48"] or r["flat_r"] >= th
    if name == "M10A":
        return r["m10a"]
    if name == "M10B":
        return r["m10a"] if lvl == "confirm" else (r["m10a"] or r["m10b"])
    if name == "R1":
        return r["m10b"] or R1()
    if name == "R2x":
        return r["m10b"] and not r["dial12c"]
    if name == "R1R2x":
        return (r["m10b"] or R1()) and not r["dial12c"]
    if name == "R2show":
        return r["m10b"]
    if name == "B11F":
        return r["b11f"]
    if name == "M12E":
        return r["b11f"] or R1()
    raise ValueError(name)


def met(rows, f, y="y"):
    pos = sum(r[y] for r in rows)
    al = [r for r in rows if f(r)]
    tp = sum(r[y] for r in al)
    return {"n": len(rows), "pos": pos, "tp": tp, "fp": len(al) - tp, "sens": tp / pos if pos else None, "ppv": tp / len(al) if al else None,
            "alerts_per_100": 100 * len(al) / len(rows) if rows else None}


def boot(rows, f1, f2, y="y", n=2000):
    by = defaultdict(list)
    for r in rows:
        by[r["s"]].append(r)
    subs = sorted(by)
    rnd = random.Random(SEED)
    v = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in by[s]]
        a, b = met(smp, f1, y)["sens"], met(smp, f2, y)["sens"]
        if a is not None and b is not None:
            v.append(a - b)
    v.sort()
    return [round(v[int(0.025 * len(v))], 4), round(v[int(0.975 * len(v)) - 1], 4)] if v else None


def pick(rows, options):
    """options: list of (label, fn, theta). 반환 선택 label."""
    sc = [(lab, met(rows, fn)["alerts_per_100"], th) for lab, fn, th in options]
    ok = [x for x in sc if x[1] <= TARGET]
    if ok:
        best = max(ok, key=lambda x: (x[1], x[2] or 0))
        return best[0], sc, False
    best = min(sc, key=lambda x: (x[1], -(x[2] or 0)))
    return best[0], sc, True


def fam(name, d=None):
    if name == "M10B":
        return [(f"M10B|{l}", (lambda r, l=l: method(r, "M10B", lvl=l)), {"confirm": 2, "susp": 1}[l]) for l in ("confirm", "susp")]
    return [(f"{name}|{d}|{th}", (lambda r, th=th: method(r, name, d, th)), th) for th in THETAS]


def fn_of(label):
    parts = label.split("|")
    if parts[0] == "M10B":
        return lambda r: method(r, "M10B", lvl=parts[1])
    if parts[0] == "FLAT":
        return lambda r: method(r, "FLAT", th=float(parts[2]))
    if parts[0] in ("R1", "R1R2x", "M12E"):
        return lambda r: method(r, parts[0], parts[1], float(parts[2]))
    return lambda r: method(r, parts[0])


def table(rows, labels):
    out = {}
    for lab in labels:
        f = fn_of(lab)
        out[lab] = {"kdigo_a": met(rows, f), "icd": met(rows, f, "y_icd"), "kdigo_b": met(rows, f, "y_b"),
                    "uo_a_icu": met([r for r in rows if r["uo_ev"]], f, "y_uo"),
                    "dialysis": met([r for r in rows if r["dial"]], f), "ckd": met([r for r in rows if r["ckd"]], f), "hf": met([r for r in rows if r["hf"]], f)}
    return out


def select():
    A = features("A")
    sel, log = {}, {}
    # R1 정의 선택(R1 = M10B ∪ R1)
    best = {}
    for d in DEFS:
        lab, sc, over = pick(A, [(l, fn_of(l), th) for l, _, th in fam("R1", d)])
        best[d] = (lab, met(A, fn_of(lab))["sens"], over, sc)
    order = {d: i for i, d in enumerate(DEFS)}
    top = max(best.values(), key=lambda x: x[1])[1]
    chosen = min((d for d in DEFS if top - best[d][1] < 0.01), key=lambda d: order[d])
    log["r1_def_selection"] = {d: {"label": v[0], "sens": v[1], "over_target": v[2], "levels": v[3]} for d, v in best.items()}
    sel["r1_def"] = chosen
    for name in ("FLAT", "M10B", "R1", "R1R2x", "M12E"):
        opts = fam("FLAT", "x") if name == "FLAT" else fam(name, chosen) if name != "M10B" else fam("M10B")
        lab, sc, over = pick(A, [(l, fn_of(l), th) for l, _, th in opts])
        sel[name] = lab
        log[name] = {"levels": sc, "over_target": over}
    fixed = ["M10A", "R2x", "R2show", "B11F"]
    res = {"rule": "AMEND1 §4·§8", "selection": sel, "selection_log": log,
           "devA_table": table(A, [sel[k] for k in ("FLAT", "M10B", "R1", "R1R2x", "M12E")] + fixed + [f"R1|{d}|1.5" for d in DEFS] + ["R1R2x|iv_engine|1.5"]),
           "devA_n": len(A), "devA_subjects": len({r["s"] for r in A})}
    p = HERE / "outputs/e6_operating_points.json"
    if p.exists():
        raise SystemExit("이미 있음 — 재선택 금지")
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(sel, ensure_ascii=False))


def check():
    e6 = json.loads((HERE / "outputs/e6_operating_points.json").read_text(encoding="utf-8"))
    sel = e6["selection"]
    B = features("B")
    labs = [sel[k] for k in ("FLAT", "M10B", "R1", "R1R2x", "M12E")] + ["M10A", "R2x", "R2show", "B11F", "R1R2x|iv_engine|1.5"]
    tab = table(B, labs)
    m12e, m10b, fl = fn_of(sel["M12E"]), fn_of(sel["M10B"]), fn_of(sel["FLAT"])
    dial = [r for r in B if r["dial"]]
    sc = {"c1_M12E_minus_M10B": {"diff": met(B, m12e)["sens"] - met(B, m10b)["sens"], "ci": boot(B, m12e, m10b)},
          "c2_M12E_minus_FLAT": {"diff": met(B, m12e)["sens"] - met(B, fl)["sens"], "ci": boot(B, m12e, fl)},
          "c3_burden_ratio": met(B, m12e)["alerts_per_100"] / met(B, m10b)["alerts_per_100"],
          "c4_dialysis": {"pos": sum(r["y"] for r in dial), "diff": (met(dial, m12e)["sens"] or 0) - (met(dial, m10b)["sens"] or 0), "ci": boot(dial, m12e, m10b) if dial else None}}
    ok1 = sc["c1_M12E_minus_M10B"]["ci"][0] > 0
    ok2 = sc["c2_M12E_minus_FLAT"]["ci"][0] > -0.02
    ok3 = sc["c3_burden_ratio"] <= 1.1
    ok4 = sc["c4_dialysis"]["pos"] >= 30 and sc["c4_dialysis"]["ci"] is not None and sc["c4_dialysis"]["ci"][0] > -0.05
    # R1·R2 분해(같은 R1 정의·θ)
    th = float(sel["M12E"].split("|")[2])
    d = sel["r1_def"]
    dec = {k: met(B, f) for k, f in {"M10B": lambda r: r["m10b"], "R1only": lambda r: method(r, "R1", d, th), "R2x_only": lambda r: method(r, "R2x"),
                                     "R1+R2x": lambda r: method(r, "R1R2x", d, th), "R2show(=M10B)": lambda r: r["m10b"], "B11F": lambda r: r["b11f"],
                                     "M12E": lambda r: method(r, "M12E", d, th)}.items()}
    res = {"devB_n": len(B), "devB_subjects": len({r["s"] for r in B}), "selection_used": sel, "table": tab, "success": sc,
           "verdict": {"c1": ok1, "c2": ok2, "c3": ok3, "c4": ok4, "all": ok1 and ok2 and ok3 and ok4}, "decomposition_same_theta": dec}
    p = HERE / "outputs/e7_devB_check.json"
    if p.exists():
        raise SystemExit("이미 있음")
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["verdict"]), json.dumps(sc, ensure_ascii=False))


if __name__ == "__main__":
    {"select": select, "check": check}[sys.argv[1]]()

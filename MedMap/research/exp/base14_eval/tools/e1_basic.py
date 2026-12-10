"""BASE-14 실험 1 — 기본 CDSS 공정 비교(DDXPlus 합성 개발 자료, 2026-12-04).

세트(BASE-11·12D 가 본 holdout B 표본 1,800행 제외 — 새로 뽑음, seed 20261204):
  S7 : holdout B 풀에서 공통 7조건 × 300 + 그 밖 900 (=3,000) — 7조건 과제(MedMap 지원 범위)
  SN : holdout B 풀에서 S7·기존 표본 제외 무작위 3,000 — 49질환 전체 범위(자연 분포)
  DEV: holdout A 개발 표본(BASE-12D devA_sample.csv, BASD 포획 holdoutA) — M14 규칙 결정 전용
모드:
  make-sets            : S7·SN 행 파일 + BASD 입력 zip
  predict --set S7|SN|DEV : MODEL_k10(전체 증거 / BASD 질문 증거) · MedMap E(12증거)·R1(대응표 v1, 전체 / BASD 질문 증거) 예측
  score --set ...      : BASD 포획과 합쳐 채점(+H1·H2·M14)
중복: BASD 학습 80% 와 행 중복 0(분할 구조). 내용 동일 프로필 표시(dup_train) — 제외 민감도 분석.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
EXT = Path.home() / "medmap_b11_external"
B12D = EXP / "base12d_ddxplus"
PRODUCT = Path.home() / "medmap"
OUTD = HERE / "outputs" / "e1"
SEED = 20261204
sys.path.insert(0, str(B12D / "tools"))
sys.path.insert(0, str(B12D))
import eval_ddxplus_b12d as E12  # noqa: E402  TARGET·EV12·C2N·MATCH 재사용

TARGET, C2N, EV12, MATCH = E12.TARGET, E12.C2N, E12.EV12, E12.MATCH
PER = 300
NOTH = 900
NN = 3000


def _pool():
    import pandas as pd
    pool = pd.read_csv(EXT / "data" / "compare_pool_holdoutB.csv")
    used = set(pd.read_csv(EXT / "data" / "compare_sample.csv").ROW)
    return pool[~pool.ROW.isin(used)].reset_index(drop=True), pool


def make_sets():
    import pandas as pd
    pool, _ = _pool()
    tr = pd.read_csv(EXT / "data" / "basd_train80.zip")
    key = ["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]
    trk = set(map(tuple, tr[key].astype(str).values))
    rnd = random.Random(SEED)
    pick = []
    for t in TARGET:
        pick += rnd.sample(sorted(pool.index[pool.PATHOLOGY == t]), PER)
    pick += rnd.sample(sorted(pool.index[~pool.PATHOLOGY.isin(list(TARGET))]), NOTH)
    rest = sorted(set(pool.index) - set(pick))
    pickn = rnd.sample(rest, NN)
    OUTD.mkdir(parents=True, exist_ok=True)
    cols = ["AGE", "DIFFERENTIAL_DIAGNOSIS", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]
    for name, idx in (("S7", pick), ("SN", pickn)):
        s = pool.loc[idx].reset_index(drop=True)
        s["dup_train"] = s[key].astype(str).apply(tuple, axis=1).isin(trk)
        s.to_csv(OUTD / f"set_{name}.csv", index=False)
        s[cols].to_csv(EXT / "data" / f"b14_{name}.zip", index=False,
                       compression={"method": "zip", "archive_name": "release_test_patients.csv"})
        print(name, len(s), "dup_train", int(s.dup_train.sum()))


def make_devn():
    import pandas as pd
    a = pd.read_csv(EXT / "data" / "basd_val_holdoutA.zip")
    used = set(pd.read_csv(B12D / "outputs" / "ddxplus" / "devA_sample.csv").IDX)
    rnd = random.Random(SEED + 7)
    idx = rnd.sample(sorted(set(a.index) - used), NN)
    s = a.loc[idx, ["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]].copy()
    s.insert(0, "IDX", idx)
    s.to_csv(OUTD / "set_DEVN.csv", index=False)
    print("DEVN", len(s))


def _rows(st):
    import pandas as pd
    if st == "DEVN":
        s = pd.read_csv(OUTD / "set_DEVN.csv")
        return [dict(ROW=int(r.IDX), CAPIDX=int(r.IDX), AGE=r.AGE, SEX=r.SEX, PATHOLOGY=r.PATHOLOGY, EVIDENCES=r.EVIDENCES,
                     INITIAL_EVIDENCE=r.INITIAL_EVIDENCE, dup_train=False) for r in s.itertuples()]
    if st == "DEV":
        s = pd.read_csv(B12D / "outputs" / "ddxplus" / "devA_sample.csv")
        return [dict(ROW=int(r.IDX), CAPIDX=int(r.IDX), AGE=r.AGE, SEX=r.SEX, PATHOLOGY=r.PATHOLOGY, EVIDENCES=r.EVIDENCES,
                     INITIAL_EVIDENCE=r.INITIAL_EVIDENCE, dup_train=False) for r in s.itertuples()]
    s = pd.read_csv(OUTD / f"set_{st}.csv")
    return [dict(ROW=int(r.ROW), CAPIDX=i, AGE=r.AGE, SEX=r.SEX, PATHOLOGY=r.PATHOLOGY, EVIDENCES=r.EVIDENCES,
                 INITIAL_EVIDENCE=r.INITIAL_EVIDENCE, dup_train=bool(r.dup_train)) for i, r in enumerate(s.itertuples())]


def _cap(st):
    import numpy as np
    f = {"DEV": EXT / "basd_capture_holdoutA.npz", "DEVN": EXT / "basd_capture_holdoutA.npz", "S7": EXT / "basd_capture_b14_S7.npz", "SN": EXT / "basd_capture_b14_SN.npz"}[st]
    return np.load(f, allow_pickle=False)


def _inquired_tokens(toks, init, inq_vec, sym_keys):
    asked = {sym_keys[i] for i in range(len(sym_keys)) if inq_vec[i]}
    asked.add(init)
    return [t for t in toks if t.split("_@_")[0] in asked]


def predict(st):
    import service_b12d as SV
    import suspicion_b12d as B
    sys.path.insert(0, str(PRODUCT))
    from medmap.diagnosis import DiagnosisEngine
    from medmap.evidence import EvidenceCatalog
    sys.path.insert(0, str(EXP / "base10a_general" / "tools"))
    import eval_ddxplus_b10a as E10
    cat = EvidenceCatalog()
    eng = DiagnosisEngine(cat, "k10")
    z = _cap(st)
    sym = [str(x) for x in z["symptom_keys"]]
    pk = [str(x) for x in z["patho_keys"]]
    rows = _rows(st)
    od = OUTD / st
    od.mkdir(parents=True, exist_ok=True)
    out = []
    t0 = time.time()
    for i, r in enumerate(rows):
        j = r["CAPIDX"]
        if pk[int(z["true"][j])] != r["PATHOLOGY"]:
            raise SystemExit(f"BASD 포획 순서 불일치 {st} {i}")
        toks = ast.literal_eval(r["EVIDENCES"])
        inq = _inquired_tokens(toks, r["INITIAL_EVIDENCE"], z["inquired"][j], sym)
        o = {"ROW": r["ROW"], "pathology": r["PATHOLOGY"], "dup_train": r["dup_train"], "n_ev": len(toks), "n_inq": len(inq)}
        for cond, tk in (("full", toks), ("inq", inq)):
            init = r["INITIAL_EVIDENCE"]
            row2 = type("R", (), {"AGE": r["AGE"], "SEX": r["SEX"], "EVIDENCES": str(tk).replace('"', "'"), "INITIAL_EVIDENCE": init})
            stt, _ = E10.to_state(row2, cat)
            try:
                o[f"MODEL_{cond}"] = [c for c, _ in eng.diagnose(stt).ranking]
            except Exception as ex:  # noqa: BLE001
                o[f"MODEL_{cond}"] = [f"ERROR:{type(ex).__name__}"]
            m = B.map_tokens(tk, keys=None)
            res = SV.run_b12d(r["AGE"], r["SEX"], m["mm"], m["b12d"])
            o[f"R1_{cond}"] = res["R1"]
            o[f"R1state_{cond}"] = res["R1_state"]
        mm12 = {EV12[t.split("_@_")[0]] for t in toks if t.split("_@_")[0] in EV12}
        o["E"] = SV.run_b11(r["AGE"], r["SEX"], mm12)["E"]
        order = (-z["final"][j]).argsort(kind="stable")
        o["BASD"] = [pk[k] for k in order]
        out.append(o)
        if i % 300 == 0:
            print(st, i, len(rows), round(time.time() - t0), flush=True)
    (od / "pred.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print("written", len(out))


# ---------------- 채점 ----------------
def g_rank(rank):
    return [[x] for x in rank]


def g_mm(cands):
    g = defaultdict(list)
    for c, t in cands:
        g[str(t)].append(C2N.get(c, c))
    return [sorted(g[t]) for t in sorted(g)]


def g_h1(cands, base):
    pos = {n: i for i, n in enumerate(base)}
    by = defaultdict(list)
    for c, t in cands:
        by[int(t)].append(C2N.get(c, c))
    out = []
    for t in sorted(by):
        out += [[n] for n in sorted([n for n in by[t] if n in pos], key=lambda n: pos[n])]
        rest = sorted(n for n in by[t] if n not in pos)
        if rest:
            out.append(rest)
    return out


def m14(base, state, variant):
    """M14 재순위화(후보 수 불변 — 기본 순위의 순열): MedMap SUPPORTED 7조건을 앞으로.
    a: SUPPORTED 전부 맨 앞(기본 순서 유지) / b: 기본 순위 상위 5 안의 SUPPORTED 만 맨 앞."""
    sup = [n for n in base if n in TARGET and state.get(TARGET[n]) == "SUPPORTED"]
    if variant == "b":
        sup = [n for n in sup if base.index(n) < 5]
    rest = [n for n in base if n not in sup]
    return [[n] for n in sup + rest]


def m14c(base, state, prob, tau):
    """M14c: SUPPORTED 7조건 중 BASD 확률 ≥ τ 인 것만 앞으로(τ 는 DEVN — 자연 분포 개발 세트 — 에서 결정)."""
    sup = [n for n in base if n in TARGET and state.get(TARGET[n]) == "SUPPORTED" and prob.get(n, 0.0) >= tau]
    rest = [n for n in base if n not in sup]
    return [[n] for n in sup + rest]


TAUS = [0.0, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]


def _attach_prob(st, rows):
    z = _cap(st)
    pk = [str(x) for x in z["patho_keys"]]
    true, final = z["true"], z["final"]          # npz 는 접근마다 다시 읽으므로 한 번만 꺼냄
    tidx = [k for k in range(len(pk)) if pk[k] in TARGET]
    for i, r in enumerate(rows):
        j = r["ROW"] if st in ("DEV", "DEVN") else i
        if pk[int(true[j])] != r["pathology"]:
            raise SystemExit("BASD 확률 연결 불일치")
        r["BASD_p"] = {pk[k]: float(final[j][k]) for k in tidx}


def choose_tau():
    rows = [json.loads(x) for x in (OUTD / "DEVN" / "pred.jsonl").read_text(encoding="utf-8").splitlines()]
    _attach_prob("DEVN", rows)
    sys.path.insert(0, str(EXP / "base11_combo" / "tools"))
    import eval_ddxplus_b11 as E11
    best = None
    tab = {}
    for t in TAUS:
        acc = sum(E11._topk_tiers(m14c(r["BASD"], r["R1state_inq"], r["BASD_p"], t), {r["pathology"]}, 1)[2] for r in rows) / len(rows)
        tab[t] = acc
        if best is None or acc > best[1] + 1e-12 or (abs(acc - best[1]) <= 1e-12 and t > best[0]):
            best = (t, acc)
    base = sum(r["BASD"][0] == r["pathology"] for r in rows) / len(rows)
    out = {"tau": best[0], "devn_top1_by_tau": tab, "devn_basd_top1": base}
    (OUTD / "M14c_tau_DEVN.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return best[0]


def _exp_rank(groups, target):
    r = 0
    for g in groups:
        if target in g:
            return r + (len(g) + 1) / 2
        r += len(g)
    return None


def metrics(rows, gf, scope_all=True):
    import numpy as np
    from math import comb  # noqa: F401
    sys.path.insert(0, str(EXP / "base11_combo" / "tools"))
    import eval_ddxplus_b11 as E11
    d = {"n": len(rows)}
    for k in (1, 3, 5):
        d[f"top{k}"] = float(np.mean([E11._topk_tiers(gf(r), {r["pathology"]}, k)[2] for r in rows]))
    rr = [_exp_rank(gf(r), r["pathology"]) for r in rows]
    d["mrr"] = float(np.mean([1 / x if x else 0.0 for x in rr]))
    d["abstain"] = float(np.mean([not gf(r) for r in rows]))
    # 질환별 상위1 정밀도·재현율(동률은 1/묶음 크기로 나눠 셈)
    tp, fp, n = defaultdict(float), defaultdict(float), defaultdict(int)
    for r in rows:
        n[r["pathology"]] += 1
        g = gf(r)
        if not g:
            continue
        for c in g[0]:
            w = 1 / len(g[0])
            if c == r["pathology"]:
                tp[c] += w
            else:
                fp[c] += w
    per = {}
    for c in sorted(set(n) | set(fp)):
        p = tp[c] / (tp[c] + fp[c]) if tp[c] + fp[c] else None
        rc = tp[c] / n[c] if n[c] else None
        f1 = 2 * p * rc / (p + rc) if p and rc else 0.0 if (p is not None and rc is not None) else None
        per[c] = {"n": n[c], "precision": p, "recall": rc, "f1": f1}
    f1s = [v["f1"] for c, v in per.items() if v["n"] and v["f1"] is not None]
    d["macro_f1_top1"] = float(np.mean(f1s)) if f1s else None
    d["per_disease"] = per
    return d


def _boot_diff(rows, ga, gb, k, B=2000, seed=SEED):
    import numpy as np
    sys.path.insert(0, str(EXP / "base11_combo" / "tools"))
    import eval_ddxplus_b11 as E11
    a = np.array([E11._topk_tiers(ga(r), {r["pathology"]}, k)[2] for r in rows])
    b = np.array([E11._topk_tiers(gb(r), {r["pathology"]}, k)[2] for r in rows])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(rows), (B, len(rows)))
    diffs = (a[idx] - b[idx]).mean(1)
    return {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(diffs, .025)), float(np.quantile(diffs, .975))]}


def methods(tau=None):
    extra = {"M14c BASD+MedMap지지 재순위·BASD확률≥τ(같은 정보)": (lambda r: m14c(r["BASD"], r["R1state_inq"], r["BASD_p"], tau))} if tau is not None else {}
    return {**extra, 
        "BASD(외부, 대화형 질문)": lambda r: g_rank(r["BASD"]),
        "MODEL_k10(자체, 전체 증거)": lambda r: g_rank(r["MODEL_full"]),
        "MODEL_k10(자체, BASD 질문 증거 = 같은 정보)": lambda r: g_rank(r["MODEL_inq"]),
        "MedMap E(BASE-11, 12증거)": lambda r: g_mm(r["E"]),
        "MedMap R1(BASE-12D, 전체 증거)": lambda r: g_mm(r["R1_full"]),
        "MedMap R1(같은 정보)": lambda r: g_mm(r["R1_inq"]),
        "H1 R1후보+BASD순서(같은 정보)": lambda r: g_h1(r["R1_inq"], r["BASD"]),
        "M14a BASD+MedMap지지 재순위(같은 정보)": lambda r: m14(r["BASD"], r["R1state_inq"], "a"),
        "M14b BASD+MedMap지지 재순위·상위5만(같은 정보)": lambda r: m14(r["BASD"], r["R1state_inq"], "b"),
        "M14a MODEL(전체)+MedMap지지 재순위": lambda r: m14(r["MODEL_full"], r["R1state_full"], "a"),
    }


def score(st):
    rows = [json.loads(x) for x in (OUTD / st / "pred.jsonl").read_text(encoding="utf-8").splitlines()]
    _attach_prob(st, rows)
    tau = json.loads((OUTD / "M14c_tau_DEVN.json").read_text())["tau"] if (OUTD / "M14c_tau_DEVN.json").exists() else None
    meth = methods(tau)
    res = {"set": st, "M14c_tau": tau, "n": len(rows), "dup_train": sum(r["dup_train"] for r in rows), "results": {}}
    tgt = [r for r in rows if r["pathology"] in TARGET]
    oth = [r for r in rows if r["pathology"] not in TARGET]
    sys.path.insert(0, str(EXP / "base11_combo" / "tools"))
    import eval_ddxplus_b11 as E11
    for m, gf in meth.items():
        d = {"all_rows": metrics(rows, gf), "target7": metrics(tgt, gf) if tgt else None,
             "target7_nodup": metrics([r for r in tgt if not r["dup_train"]], gf) if tgt else None}
        d["other_alert7_k3"] = sum(E11._topk_tiers(gf(r), set(TARGET), 3)[2] for r in oth) / len(oth) if oth else None
        d["coverage_true_in_support"] = (sum(r["pathology"] in TARGET for r in rows) / len(rows)) if m.startswith(("MedMap", "H1")) else 1.0
        res["results"][m] = d
    base = meth["BASD(외부, 대화형 질문)"]
    res["paired_vs_BASD_target7"] = {m: {k: _boot_diff(tgt, meth[m], base, k) for k in (1, 3)} for m in meth if tgt and m != "BASD(외부, 대화형 질문)"}
    (OUTD / st / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for m, d in res["results"].items():
        a, t = d["all_rows"], d["target7"] or {}
        print(f"{m:45s} all top1 {a['top1']:.3f} top3 {a['top3']:.3f} top5 {a['top5']:.3f} mrr {a['mrr']:.3f} | "
              f"T7 top1 {t.get('top1', float('nan')):.3f} top3 {t.get('top3', float('nan')):.3f} | oth_alert {d['other_alert7_k3'] if d['other_alert7_k3'] is not None else '-'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["make-sets", "make-devn", "choose-tau", "predict", "score"])
    ap.add_argument("--set", choices=["S7", "SN", "DEV", "DEVN"])
    a = ap.parse_args()
    if a.mode == "make-sets":
        make_sets()
    elif a.mode == "make-devn":
        make_devn()
    elif a.mode == "choose-tau":
        print(choose_tau())
    elif a.mode == "predict":
        predict(a.set)
    else:
        score(a.set)

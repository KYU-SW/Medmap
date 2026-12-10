"""BASE-14 실험 2 — 복합질환(기존 질환 + 새 질환) 판단, 같은 경고량 비교(DDXPlus 합성 v2, 2026-12-04).

합성 v2(BASE-12D 합성의 약점 보완 — 기존 질환 증상이 없어 '가림'이 없었음):
- 기존 질환 K ∈ {COPD, 심부전, CKD, T2D}: 병력 증거(E_123·E_106·E_113·E_69) + **K 의 평소 증상** =
  DDXPlus 생성기의 K 급성형 환자(COPD 악화 / 급성 폐부종) 1명을 무작위로 골라 그 환자의 비병력(증상) 증거를 붙임
  (MedMap 지식·규칙과 독립 — 생성기 분포). CKD·T2D 는 평소 증상 없음(대조).
- POS: K + 새 질환 N(공통 7조건, K 의 악화형 제외) 환자 증거 / NEG_OTHER: K + 7조건 밖 환자 / NEG_EXAC: K + K 악화형 환자.
- 정답 = DDXPlus 생성기 라벨(새 질환 N). 순환: 정답·평소 증상 모두 생성기 — MedMap 규칙 미사용.
세트: DEV = holdout A(BASE-12D devA 표본 제외) — 임계값·β 결정 / EVAL = holdout B 풀(BASE-11 표본·실험1 S7·SN 제외).

방법(경고 대상 = K·K 악화형 제외 7조건):
  BASD(외부, 대화형) · MODEL(자체 k10, 전체 증거) · R1(MedMap 질환별 독립 규칙) · F1(BASE-11 복합질환 계층)
  SUB(단순 규칙 대조) = MODEL(전체 − K 설명 증거[지침 지식])
  G(MedMap 개선) = MODEL 점수 × (1 + β·[R1(전체 − K 설명 증거)이 N 을 SUPPORTED]) — K 설명 근거를 뺀 나머지로 새 질환 근거 확인
  G-noattr(제거 실험) = MODEL × (1 + β·[R1(전체) SUPPORTED])
같은 경고량: 점수형 방법은 DEV NEG(OTHER+EXAC) 경고율이 목표값(R1 의 DEV 경고율 · 0.10 · 0.20)이 되는 임계값을 DEV 에서 정하고 EVAL 에 그대로 적용.
"""
from __future__ import annotations

import argparse
import ast
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
EXT = Path.home() / "medmap_b11_external"
B12D = EXP / "base12d_ddxplus"
PRODUCT = Path.home() / "medmap"
OUTD = HERE / "outputs" / "e2"
sys.path.insert(0, str(B12D / "tools"))
sys.path.insert(0, str(B12D))
import eval_ddxplus_b12d as E12  # noqa: E402

TARGET = E12.TARGET
SEED = 20261204
KNOWN_HX = {"MM:COPD": "E_123", "MM:HEART_FAILURE": "E_106", "MM:CKD": "E_113", "MM:T2D": "E_69"}
KNOWN_ACUTE = {"MM:COPD": "Acute COPD exacerbation / infection", "MM:HEART_FAILURE": "Acute pulmonary edema"}
# 지침 지식: K 가 평소 설명하는 증상(GOLD 2026 만성 증상 — 호흡곤란·기침·가래·쌕쌕거림 / ESC·KSHF 심부전 — 호흡곤란·기좌호흡·부종·피로 / KDIGO CKD — 피로)
EXPLAINED = {"MM:COPD": {"E_201", "E_64", "E_66", "E_77", "E_214", "E_112", "E_203"},
             "MM:HEART_FAILURE": {"E_64", "E_66", "E_217", "E_151", "E_152", "E_89", "E_88"},
             "MM:CKD": {"E_89", "E_88"}, "MM:T2D": set()}
N_POS = {"DEV": 20, "EVAL": 40}
N_NEG = {"DEV": 100, "EVAL": 150}
N_EXAC = {"DEV": 50, "EVAL": 100}


def _antecedent():
    d = json.loads((EXT / "data" / "release_evidences.json").read_text())
    return {k for k, v in d.items() if v.get("is_antecedent")}


def generate():
    import pandas as pd
    ante = _antecedent()
    A = pd.read_csv(EXT / "data" / "basd_val_holdoutA.zip")
    devA = set(pd.read_csv(B12D / "outputs" / "ddxplus" / "devA_sample.csv").IDX)
    A = A[~A.index.isin(devA)]
    Bp = pd.read_csv(EXT / "data" / "compare_pool_holdoutB.csv").set_index("ROW", drop=False)
    used = set(pd.read_csv(EXT / "data" / "compare_sample.csv").ROW)
    for s in ("S7", "SN"):
        used |= set(pd.read_csv(HERE / "outputs" / "e1" / f"set_{s}.csv").ROW)
    Bp = Bp[~Bp.index.isin(used)]
    OUTD.mkdir(parents=True, exist_ok=True)
    for name, pool in (("DEV", A), ("EVAL", Bp)):
        rnd = random.Random(SEED + (0 if name == "DEV" else 1))
        taken = set()

        def draw(mask, n):
            idx = [i for i in sorted(pool.index[mask]) if i not in taken]
            p = rnd.sample(idx, n)
            taken.update(p)
            return p

        def baseline(k):
            if k not in KNOWN_ACUTE:
                return []
            i = draw(pool.PATHOLOGY == KNOWN_ACUTE[k], 1)[0]
            return [t for t in ast.literal_eval(pool.loc[i].EVIDENCES) if t.split("_@_")[0] not in ante]

        rows = []
        for k in KNOWN_HX:
            for n in TARGET:
                if KNOWN_ACUTE.get(k) == n:
                    continue
                for i in draw(pool.PATHOLOGY == n, N_POS[name]):
                    rows.append(("POS", k, n, i, baseline(k)))
            for i in draw(~pool.PATHOLOGY.isin(list(TARGET)), N_NEG[name]):
                rows.append(("NEG_OTHER", k, "-", i, baseline(k)))
        for k, n in KNOWN_ACUTE.items():
            for i in draw(pool.PATHOLOGY == n, N_EXAC[name]):
                rows.append(("NEG_EXAC", k, n, i, []))
        out = []
        for kind, k, n, i, base in rows:
            r = pool.loc[i]
            toks = ast.literal_eval(r.EVIDENCES)
            have = {t.split("_@_")[0] for t in toks}          # 이미 답한 문항(코드)은 덮어쓰지 않음 — 범주·다중 문항 중복 방지
            add = [t for t in [KNOWN_HX[k]] + base if t.split("_@_")[0] not in have]
            seen, add2 = set(), []
            for t in add:
                c = t.split("_@_")[0]
                add2.append(t)
                seen.add(c)
            toks2 = toks + add2
            out.append({"kind": kind, "known": k, "truth": n, "src": int(i), "AGE": r.AGE, "SEX": r.SEX, "PATHOLOGY": r.PATHOLOGY,
                        "DIFFERENTIAL_DIAGNOSIS": r.DIFFERENTIAL_DIAGNOSIS, "INITIAL_EVIDENCE": r.INITIAL_EVIDENCE,
                        "EVIDENCES": str(toks2), "n_added_baseline": len([t for t in add2 if t != KNOWN_HX[k]])})
        df = pd.DataFrame(out)
        df.to_csv(OUTD / f"cases_{name}.csv", index=False)
        cols = ["AGE", "DIFFERENTIAL_DIAGNOSIS", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]
        df[cols].to_csv(EXT / "data" / f"b14_e2_{name}.zip", index=False, compression={"method": "zip", "archive_name": "release_test_patients.csv"})
        print(name, len(df), df.kind.value_counts().to_dict(), "baseline added mean", round(df.n_added_baseline.mean(), 2))


def predict(name):
    import numpy as np
    import pandas as pd
    import service_b12d as SV
    import suspicion_b12d as B
    sys.path.insert(0, str(PRODUCT))
    from medmap.diagnosis import DiagnosisEngine
    from medmap.evidence import EvidenceCatalog
    sys.path.insert(0, str(EXP / "base10a_general" / "tools"))
    import eval_ddxplus_b10a as E10
    cat = EvidenceCatalog()
    eng = DiagnosisEngine(cat, "k10")
    df = pd.read_csv(OUTD / f"cases_{name}.csv")
    z = np.load(EXT / f"basd_capture_b14_e2_{name}.npz", allow_pickle=False)
    pk = [str(x) for x in z["patho_keys"]]
    out = []
    t0 = time.time()

    def model_scores(r, toks):
        row2 = type("R", (), {"AGE": r.AGE, "SEX": r.SEX, "EVIDENCES": str(toks).replace('"', "'"), "INITIAL_EVIDENCE": r.INITIAL_EVIDENCE})
        st, _ = E10.to_state(row2, cat)
        return {c: float(s) for c, s in eng.diagnose(st).ranking}

    for i, r in enumerate(df.itertuples()):
        if pk[int(z["true"][i])] != r.PATHOLOGY:
            raise SystemExit(f"BASD 순서 불일치 {i}")
        toks = ast.literal_eval(r.EVIDENCES)
        resid = [t for t in toks if t.split("_@_")[0] not in EXPLAINED[r.known]]
        o = {"kind": r.kind, "known": r.known, "truth": r.truth}
        o["BASD"] = {pk[j]: float(z["final"][i][j]) for j in range(len(pk))}
        o["MODEL"] = model_scores(r, toks)
        o["SUB"] = model_scores(r, resid)
        sym = [str(x) for x in z["symptom_keys"]]
        asked = {sym[j] for j in range(len(sym)) if z["inquired"][i][j]} | {r.INITIAL_EVIDENCE}
        o["MODEL_INQ"] = model_scores(r, [t for t in toks if t.split("_@_")[0] in asked])   # BASD 가 질문해 얻은 증거만(같은 정보)
        m = B.map_tokens(toks)
        b = SV.run_b12d(r.AGE, r.SEX, m["mm"], m["b12d"], known=[r.known])
        o["R1"], o["F1"], o["R1_state"] = b["R1"], b["F1"], b["R1_state"]
        m2 = B.map_tokens(resid)
        b2 = SV.run_b12d(r.AGE, r.SEX, m2["mm"], m2["b12d"], known=[r.known])
        o["R1res_state"] = b2["R1_state"]
        out.append(o)
        if i % 300 == 0:
            print(name, i, len(df), round(time.time() - t0), flush=True)
    (OUTD / f"pred_{name}.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print("written", len(out))


# ---------------- 채점 ----------------
def eligible(known):
    return [n for n in TARGET if n != KNOWN_ACUTE.get(known)]


def score_fn(method, beta=None):
    """질환별 점수 dict(DDXPlus 이름 → 점수). 규칙형(R1·F1)은 None."""
    def f(r):
        if method in ("BASD", "MODEL", "SUB", "MODEL_INQ"):
            return {n: r[method].get(n, 0.0) for n in eligible(r["known"])}
        st = r["R1res_state"] if method == "G" else r["R1_state"]
        return {n: r["MODEL"].get(n, 0.0) * (1 + beta * (st.get(TARGET[n]) == "SUPPORTED")) for n in eligible(r["known"])}
    return f


def rule_set(method):
    def f(r):
        excl = {r["known"], "MM:COPD_EXACERBATION" if r["known"] == "MM:COPD" else None}
        return {E12.C2N.get(c, c) for c, _ in r[method] if c not in excl and c in E12.C2N} & set(eligible(r["known"]))
    return f


def evaluate_alerts(rows, flagged):
    """flagged(r) = 경고된 새 질환 이름 집합."""
    import numpy as np
    pos = [r for r in rows if r["kind"] == "POS"]
    neg = [r for r in rows if r["kind"] != "POS"]
    det = np.array([r["truth"] in flagged(r) for r in pos], float)
    oth = np.array([bool(flagged(r) - {r["truth"]}) for r in pos], float)
    fa = np.array([bool(flagged(r)) for r in neg], float)
    d = {"n_pos": len(pos), "n_neg": len(neg), "detect": det.mean(), "pos_other_alert": oth.mean(), "neg_alert": fa.mean(),
         "alerts_per_100": 100 * (sum(len(flagged(r)) for r in rows) / len(rows))}
    by = {}
    for k in KNOWN_HX:
        p = [r for r in pos if r["known"] == k]
        ng = [r for r in neg if r["known"] == k]
        by[k] = {"detect": float(np.mean([r["truth"] in flagged(r) for r in p])) if p else None,
                 "neg_alert": float(np.mean([bool(flagged(r)) for r in ng])) if ng else None, "n_pos": len(p), "n_neg": len(ng)}
    d["by_known"] = by
    return d


def boot_detect_diff(rows, fa, fb, B=2000):
    import numpy as np
    pos = [r for r in rows if r["kind"] == "POS"]
    a = np.array([r["truth"] in fa(r) for r in pos], float)
    b = np.array([r["truth"] in fb(r) for r in pos], float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(pos), (B, len(pos)))
    dd = (a[idx] - b[idx]).mean(1)
    return {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(dd, .025)), float(np.quantile(dd, .975))]}


def threshold_for(rows, sf, rate):
    import numpy as np
    neg = [r for r in rows if r["kind"] != "POS"]
    mx = np.array([max(sf(r).values()) if sf(r) else 0.0 for r in neg])
    return float(np.quantile(mx, 1 - rate)) if rate > 0 else float("inf")


def score():
    import numpy as np
    dev = [json.loads(x) for x in (OUTD / "pred_DEV.jsonl").read_text(encoding="utf-8").splitlines()]
    ev = [json.loads(x) for x in (OUTD / "pred_EVAL.jsonl").read_text(encoding="utf-8").splitlines()]
    res = {"data": "DDXPlus 합성 v2(기존 질환 평소 증상 포함) — 실제 환자 아님", "rule_methods": {}, "matched": {}}
    for m in ("R1", "F1"):
        res["rule_methods"][m] = {"DEV": evaluate_alerts(dev, rule_set(m)), "EVAL": evaluate_alerts(ev, rule_set(m))}
    # β 결정(DEV): G 의 DEV 탐지율(R1 경고율에 맞춘 임계값)이 가장 높은 β, 동률이면 작은 β
    r1_rate = res["rule_methods"]["R1"]["DEV"]["neg_alert"]
    rates = sorted({round(r1_rate, 4), 0.10, 0.20})
    betas = [0.5, 1, 2, 4, 8]
    sel = {}
    for name in ("G", "G_noattr"):
        best = None
        for b in betas:
            sf = score_fn("G" if name == "G" else "Gn", b)
            th = threshold_for(dev, sf, r1_rate)
            det = evaluate_alerts(dev, lambda r, sf=sf, th=th: {n for n, s in sf(r).items() if s >= th})["detect"]
            if best is None or det > best[1] + 1e-12:
                best = (b, det)
        sel[name] = best[0]
    res["beta_selected_on_DEV"] = sel
    meth = {"BASD": score_fn("BASD"), "MODEL": score_fn("MODEL"), "MODEL_INQ(같은 정보: BASD 질문 증거만)": score_fn("MODEL_INQ"), "SUB(단순 규칙: 설명 증거 제거 후 모델)": score_fn("SUB"),
            "G(MedMap: 모델 + 설명 밖 근거 검토)": score_fn("G", sel["G"]), "G-noattr(설명 분리 제거)": score_fn("Gn", sel["G_noattr"])}
    for rate in rates:
        key = f"neg_alert_rate={rate}"
        res["matched"][key] = {}
        flags = {}
        for m, sf in meth.items():
            th = threshold_for(dev, sf, rate)
            fl = (lambda r, sf=sf, th=th: {n for n, s in sf(r).items() if s >= th})
            flags[m] = fl
            res["matched"][key][m] = {"threshold_from_DEV": th, "DEV": evaluate_alerts(dev, fl), "EVAL": evaluate_alerts(ev, fl)}
        g = "G(MedMap: 모델 + 설명 밖 근거 검토)"
        res["matched"][key]["paired_EVAL_detect_diff"] = {f"G − {m}": boot_detect_diff(ev, flags[g], flags[m]) for m in flags if m != g}
    (OUTD / "score_e2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for m, d in res["rule_methods"].items():
        e = d["EVAL"]
        print(f"{m:40s} EVAL detect {e['detect']:.3f} neg_alert {e['neg_alert']:.3f} pos_other {e['pos_other_alert']:.3f}")
    for key, md in res["matched"].items():
        print("==", key)
        for m, d in md.items():
            if m.startswith("paired"):
                for kk, v in d.items():
                    print("   ", kk, round(v["diff"], 3), [round(x, 3) for x in v["ci95"]])
                continue
            e = d["EVAL"]
            print(f"  {m:40s} EVAL detect {e['detect']:.3f} neg_alert {e['neg_alert']:.3f} pos_other {e['pos_other_alert']:.3f} "
                  f"| COPD det {e['by_known']['MM:COPD']['detect']:.3f} HF det {e['by_known']['MM:HEART_FAILURE']['detect']:.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["generate", "predict", "score"])
    ap.add_argument("--set", choices=["DEV", "EVAL"])
    a = ap.parse_args()
    if a.mode == "generate":
        generate()
    elif a.mode == "predict":
        predict(a.set)
    else:
        score()

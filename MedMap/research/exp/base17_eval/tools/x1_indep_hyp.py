"""BASE-17 추가 실험 1 — 정답을 모르는 독립 모델이 만든 중간 판단을 MedMap 이 검토(DDXPlus 합성, 2026-12-04).

판단 생성 = BASD(공개 구현, 우리 학습 가중치, 의사 판단·정답 미사용)가 첫 증상 + 질문 1개(L1) 후 낸 감별 분포.
  SINGLE: H = BASD 1위.   MULTI: D = BASD 상위 2(감별 목록).
  유형(사후 분류, 생성에는 정답 미사용): 맞음/틀림 · 높은 확신 오류(BASD 1위 확률 ≥0.5 인데 틀림) · 불확실하지만 맞음(<0.5 인데 맞음) · 목록 누락(MULTI 정답 ∉ D).
MedMap 쪽 진단 모델 = 자체 k10(BASD 와 다른 모델) — 같은 첫 증상에서 질문 시작(BASD 가 이미 물은 1문항 답은 주지 않음: 판단만 전달).
비교: IG_ALL · IG_HALT · DISC · MEDMAP(BASE-15/16) · MEDMAP_NOHYP · SW_FIX2. 문턱 = 이 생성 방식의 DEV 맞는 판단 반박 10%(EVAL 미사용).
출력: outputs/x1/pred_*.jsonl · outputs/x1/score_x1.json
"""
from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
B16T = HERE.parent / "base16_eval" / "tools"
sys.path.insert(0, str(B16T))
import b16_sim as B  # noqa: E402
import b16_multi as BM  # noqa: E402

OUT = HERE / "outputs" / "x1"
POLS = ["IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_NOHYP", "SW_FIX2"]
MPOLS = ["IG_ALL", "IG_HALT_SET", "DISC_SET", "MEDMAP_SET"]
_S = None


def basd_l1(name):
    z = np.load(B.EXT / f"basd_capture_b16_{name}_L1.npz")
    pk = [str(x) for x in z["patho_keys"]]
    F = np.array(z["final"])
    return pk, F


def _init():
    global _S
    _S = BM.SimM(None)


def _work(a):
    name, idx = a
    import pandas as pd
    df = pd.read_csv(B.OUTD / f"set_{name}.csv")
    pk, F = basd_l1(name)
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        order = np.argsort(-F[i])
        H = pk[order[0]]
        D = [pk[order[0]], pk[order[1]]]
        if H not in _S.ci or any(d not in _S.ci for d in D):
            continue
        o = {"i": int(i), "H": H, "Hi": _S.ci[H], "pH_basd": float(F[i][order[0]]), "D": [_S.ci[d] for d in D], "ti": _S.ci[r.PATHOLOGY],
             "type": "CORRECT" if H == r.PATHOLOGY else "WRONG", "mkind": "IN" if r.PATHOLOGY in D else "OUT"}
        for pol in POLS:
            o[pol] = _S.run16(r, H, pol, B.SEED + int(i))
        Ds = [_S.ci[d] for d in D]
        for pol in MPOLS:
            o["M_" + pol] = _S.run_set(r, Ds, pol, B.SEED + int(i))
        out.append(o)
    return out


def predict(name, nproc=6):
    import pandas as pd
    OUT.mkdir(parents=True, exist_ok=True)
    n = len(pd.read_csv(B.OUTD / f"set_{name}.csv"))
    chunks = [list(range(k, n, nproc * 4)) for k in range(nproc * 4)]
    t0 = time.time()
    res = []
    with Pool(nproc, initializer=_init) as p:
        for o in p.imap_unordered(_work, [(name, c) for c in chunks]):
            res += o
    res.sort(key=lambda x: x["i"])
    (OUT / f"pred_{name}.jsonl").write_text("\n".join(json.dumps(x) for x in res) + "\n")
    print(name, len(res), round(time.time() - t0))


def boot(a, b, rng, n=2000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ii = rng.integers(0, len(a), (n, len(a)))
    d = (a[ii] - b[ii]).mean(1)
    return {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(d, .025)), float(np.quantile(d, .975))]}


def score():
    dev = [json.loads(x) for x in (OUT / "pred_DEV.jsonl").read_text().splitlines()]
    ev = [json.loads(x) for x in (OUT / "pred_EVAL16.jsonl").read_text().splitlines()]
    st = lambda r, p, q: r[p][min(q, len(r[p]) - 1)]
    rng = np.random.default_rng(5)
    wr = np.array([r["type"] == "WRONG" for r in ev])
    hc = np.array([r["type"] == "WRONG" and r["pH_basd"] >= 0.5 for r in ev])
    uc = np.array([r["type"] == "CORRECT" and r["pH_basd"] < 0.5 for r in ev])
    res = {"doc": __doc__.split("출력:")[0].strip(),
           "n": {"DEV": len(dev), "EVAL16": len(ev), "EVAL16_wrong": int(wr.sum()), "EVAL16_high_conf_wrong": int(hc.sum()), "EVAL16_uncertain_correct": int(uc.sum()),
                 "EVAL16_list_missing(MULTI OUT)": int(sum(r["mkind"] == "OUT" for r in ev))},
           "single": {}, "multi": {}, "paired": {}}
    K = {}
    for pol in POLS:
        res["single"][pol] = {}
        K[pol] = {}
        for q in (0, 1, 3, 5, 10):
            k = float(np.quantile([st(r, pol, q)["s"] for r in dev if r["type"] == "CORRECT"], 0.9))
            K[pol][q] = k
            al = np.array([st(r, pol, q)["s"] > k for r in ev])
            fix = np.array([st(r, pol, q)["alt"] == r["ti"] for r in ev])
            s = np.array([st(r, pol, q)["s"] for r in ev])
            od = np.argsort(-s, kind="stable")
            m = np.zeros(len(ev), bool)
            m[od[:int(round(len(ev) * wr.mean()))]] = True                # 같은 경고량 = 오류 비율만큼(순위 기준)
            res["single"][pol][q] = {"kappa_DEV": k, "detect_wrong": float(al[wr].mean()), "unnecessary_alert_on_correct": float(al[~wr].mean()),
                                     "alert_precision": float(wr[al].mean()) if al.any() else None, "correct_to_truth": float((al & fix)[wr].mean()),
                                     "detect_high_conf_wrong": float(al[hc].mean()) if hc.any() else None,
                                     "keep_uncertain_correct": float(1 - al[uc].mean()) if uc.any() else None,
                                     "equal_budget(=prevalence)_detect": float(m[wr].mean()), "equal_budget_correct_to_truth": float((m & fix)[wr].mean())}
    for a, b in (("MEDMAP", "IG_ALL"), ("MEDMAP", "IG_HALT"), ("MEDMAP", "DISC"), ("MEDMAP", "MEDMAP_NOHYP"), ("SW_FIX2", "MEDMAP")):
        for q in (1, 3, 5):
            res["paired"][f"{a}-{b}_q{q}"] = {"detect": boot([st(r, a, q)["s"] > K[a][q] for r in ev if r["type"] == "WRONG"], [st(r, b, q)["s"] > K[b][q] for r in ev if r["type"] == "WRONG"], rng),
                                               "correct_to_truth": boot([st(r, a, q)["s"] > K[a][q] and st(r, a, q)["alt"] == r["ti"] for r in ev if r["type"] == "WRONG"],
                                                                        [st(r, b, q)["s"] > K[b][q] and st(r, b, q)["alt"] == r["ti"] for r in ev if r["type"] == "WRONG"], rng)}
    for pol in MPOLS:
        res["multi"][pol] = {}
        for q in (0, 1, 3, 5, 10):
            k = float(np.quantile([st(r, "M_" + pol, q)["s"] for r in dev if r["mkind"] == "IN"], 0.9))
            inn = [r for r in ev if r["mkind"] == "IN"]
            out = [r for r in ev if r["mkind"] == "OUT"]
            res["multi"][pol][q] = {"detect_missing": float(np.mean([st(r, "M_" + pol, q)["s"] > k for r in out])),
                                    "no_alert_list_ok": float(np.mean([st(r, "M_" + pol, q)["s"] <= k for r in inn])),
                                    "suggest_missing_truth": float(np.mean([st(r, "M_" + pol, q)["s"] > k and st(r, "M_" + pol, q)["alt"] == r["ti"] for r in out]))}
    (OUT / "score_x1.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(res["n"])
    for pol in POLS:
        print("SINGLE", pol, {q: (round(v["detect_wrong"], 3), round(v["correct_to_truth"], 3), round(v["equal_budget(=prevalence)_detect"], 3), v["detect_high_conf_wrong"] and round(v["detect_high_conf_wrong"], 3)) for q, v in res["single"][pol].items()})
    for pol in MPOLS:
        print("MULTI", pol, {q: tuple(round(x, 3) for x in v.values()) for q, v in res["multi"][pol].items()})


if __name__ == "__main__":
    if sys.argv[1] == "predict":
        predict(sys.argv[2])
    else:
        score()

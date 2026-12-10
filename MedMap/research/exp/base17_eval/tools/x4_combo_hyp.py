"""BASE-17 추가 실험 4 — 복합질환 가설 검토(H1 현재 판단만 / H2 다른 질환으로 교체 / H3 현재 + 새 질환 동시 / H4 구별 불가). DDXPlus 합성 v2(BASE-14 e2, 합성 조합 — 실제 복합질환 정답 아님), 2026-12-04.

H3 의 답 우도 = noisy-OR 가정: P(예|K+N) = 1 − (1 − P(예|K))(1 − P(예|N)) — 모델 가정(지식·확률을 새로 만든 것 아님, 명시).
COMBO_Q 질문: H1(K 악화만) 대 H3(K + 최선 대안 N)의 기대 |log 우도비| 최대(MedMap 점수식과 같은 꼴, 대안만 H3).
판정(같은 질문 기록으로 사후 계산, 문턱 DEV):
  REPLACE  : BASE-16 규칙 s>κ → 출력 {N}
  KEEP_ADD : s>κ → 출력 {K, N}
  INDEP    : 질환별 독립 점수 — log P(N) − log P(K) 대신 P(N) 자체 > τ 이면 {K, N}
  H3_LLR   : 관측 답의 Σ log P(a|H3)/P(a|H1) > τ3 이면 {K, N}, 그리고 s_H2(교체 근거: N 단독이 K+N 보다 나은가) 보고
방법(질문): IG_ALL · MEDMAP · SW_FIX2 · COMBO_Q. 지표: 추가 질환 탐지 · 새 질환 정확 제시 · 기존 질환 유지 · 조합 완전 일치 · 다중 F1 · 기존 질환만 오경고.
출력: outputs/x4/combo_b17.json
"""
from __future__ import annotations

import ast
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import b16_multi as BM  # noqa: E402
import b16_sim as B  # noqa: E402

OUT = HERE / "outputs" / "x4"
QPOL = ["IG_ALL", "MEDMAP", "SW_FIX2", "COMBO_Q"]
QMAX = 10
_S = None
EPS = 1e-4


def _init():
    global _S
    _S = BM.SimM(None)


def h3_scores(cand, k, n):
    pk = np.clip(np.array([_S.pyes[e][k] for e in cand]), EPS, 1 - EPS)
    pn = np.clip(np.array([_S.pyes[e][n] for e in cand]), EPS, 1 - EPS)
    p3 = np.clip(1 - (1 - pk) * (1 - pn), EPS, 1 - EPS)
    s = 0.5 * ((pk + p3) * np.abs(np.log(p3 / pk)) + ((1 - pk) + (1 - p3)) * np.abs(np.log((1 - p3) / (1 - pk))))
    return dict(zip(cand, s.tolist()))


def run(r, H, pol, seed):
    S = _S
    codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
    st = S.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
    hx = BM.HX[r.known]
    if not st.is_asked(hx) and hx in S.cat.answer_space:
        st = st.with_answer(hx, S.pos())
    obs = [r.INITIAL_EVIDENCE, hx]
    h = S.ci[H]
    rnd = random.Random(seed)
    steps, answers = [], []
    for q in range(QMAX + 1):
        p = S.post(st)
        alt = max((i for i in range(len(S.cls)) if i != h), key=lambda i: p[i])
        # H3 대 H1 누적 우도비(질문 답만, 같은 N 기준 — 각 단계의 최선 대안 N)
        llr3 = 0.0
        for e, y in answers:
            pk = float(np.clip(S.pyes[e][h], EPS, 1 - EPS))
            pn = float(np.clip(S.pyes[e][alt], EPS, 1 - EPS))
            p3 = float(np.clip(1 - (1 - pk) * (1 - pn), EPS, 1 - EPS))
            llr3 += np.log(p3 / pk) if y else np.log((1 - p3) / (1 - pk))
        steps.append({"s": float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), "alt": int(alt), "pN": float(p[alt]), "llr3": float(llr3)})
        if q == QMAX:
            break
        cand = [e for e in S.binq if not st.is_asked(e)]
        if not cand:
            break
        if pol == "COMBO_Q":
            d = h3_scores(cand, h, alt)
            e = max(d, key=lambda x: (round(d[x], 12), -int(x[2:])))
        else:
            e, _ = S.pick16(pol, st, p, H, obs, rnd, q)
        yes = e in codes
        st = st.with_answer(e, S.pos() if yes else S.neg())
        answers.append((e, yes))
        if yes:
            obs.append(e)
    return steps


def _work(a):
    name, idx = a
    import pandas as pd
    df = pd.read_csv(BM.E2 / f"cases_{name}.csv")
    df = df[df.known.isin(list(BM.ACUTE)) & df.kind.isin(["POS", "NEG_EXAC"])].reset_index(drop=True)
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        H = BM.ACUTE[r.known]
        o = {"i": int(i), "kind": r.kind, "Hi": _S.ci[H], "ti": _S.ci[r.truth] if r.truth in _S.ci else -1}
        for pol in QPOL:
            o[pol] = run(r, H, pol, 7 + int(i))
        out.append(o)
    return out


def predict(name):
    import pandas as pd
    df = pd.read_csv(BM.E2 / f"cases_{name}.csv")
    n = int((df.known.isin(list(BM.ACUTE)) & df.kind.isin(["POS", "NEG_EXAC"])).sum())
    with Pool(4, initializer=_init) as p:
        rows = [x for part in p.map(_work, [(name, list(range(k, n, 16))) for k in range(16)]) for x in part]
    rows.sort(key=lambda x: x["i"])
    (OUT / f"pred_{name}.jsonl").write_text("\n".join(json.dumps(x) for x in rows) + "\n")
    return rows


def evaluate(rows, pol, q, rule, th):
    tp = fp = fn = 0
    det, sug, keep, exact, fa = [], [], [], [], []
    for r in rows:
        x = r[pol][min(q, len(r[pol]) - 1)]
        if rule == "REPLACE":
            flag, outset = x["s"] > th, ({x["alt"]} if x["s"] > th else {r["Hi"]})
        elif rule == "KEEP_ADD":
            flag = x["s"] > th
            outset = {r["Hi"], x["alt"]} if flag else {r["Hi"]}
        elif rule == "INDEP":
            flag = x["pN"] > th
            outset = {r["Hi"], x["alt"]} if flag else {r["Hi"]}
        else:
            flag = x["llr3"] > th
            outset = {r["Hi"], x["alt"]} if flag else {r["Hi"]}
        truth = {r["Hi"], r["ti"]} if r["kind"] == "POS" else {r["Hi"]}
        tp += len(outset & truth)
        fp += len(outset - truth)
        fn += len(truth - outset)
        if r["kind"] == "POS":
            det.append(flag)
            sug.append(flag and x["alt"] == r["ti"])
        else:
            fa.append(flag)
        keep.append(r["Hi"] in outset)
        exact.append(outset == truth)
    pr, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return {"detect_additional": float(np.mean(det)), "suggest_new_exact": float(np.mean(sug)), "keep_existing": float(np.mean(keep)),
            "combination_exact": float(np.mean(exact)), "multi_F1": 2 * pr * rc / max(pr + rc, 1e-9), "false_alert_existing_only": float(np.mean(fa))}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev, ev = predict("DEV"), predict("EVAL")
    res = {"doc": __doc__.split("출력:")[0].strip(), "n": {"DEV": len(dev), "EVAL": len(ev)}, "results": {}}
    for pol in QPOL:
        res["results"][pol] = {}
        for q in (1, 3, 5, 10):
            res["results"][pol][q] = {}
            for rule, key in (("REPLACE", "s"), ("KEEP_ADD", "s"), ("INDEP", "pN"), ("H3_LLR", "llr3")):
                neg = [r[pol][min(q, len(r[pol]) - 1)][key] for r in dev if r["kind"] == "NEG_EXAC"]
                th = float(np.quantile(neg, 0.9))                       # DEV 기존 질환만 사례 오경고 10%
                res["results"][pol][q][rule] = {"th_DEV": th, **evaluate(ev, pol, q, rule, th)}
    (OUT / "combo_b17.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for pol in QPOL:
        for q in (3, 5):
            print(pol, q, {rule: (round(v["detect_additional"], 3), round(v["suggest_new_exact"], 3), round(v["combination_exact"], 3), round(v["multi_F1"], 3), round(v["false_alert_existing_only"], 3)) for rule, v in res["results"][pol][q].items()})


if __name__ == "__main__":
    main()

"""BASE-18 트랙 7 — 입력 오류 대응: 강한 반박 경고 전 '핵심 근거 확인 질문'(DDXPlus 합성, BASE-17 x5 오류 주입 재사용, 2026-12-04).

판단 구조: 경고 조건(s > κ_q, DEV 문턱 그대로)이 되면 바로 경고하지 않고, 그 경고에 가장 크게 기여한 관측 근거 c 개(|log P(답|대안)/P(답|H)| 상위)를
'불확실한 입력'으로 보고 한 번씩 다시 확인한다 — 확인 답 = 환자 기록의 실제 값(없는 답 생성 아님, 재질문·재추출 모사). 다시 계산한 s 가 여전히 > κ 이면 경고.
비교: 확인 없음(BASE-17) · 확인 1개 · 확인 2개. 오류 유형: CLEAN · NOISE2(없는 양성 2개) · FLIP10 · POS2NEG · DROP30.
지표(질문 3·5): 잘못된 판단 탐지 · 맞는 판단 반박 · 추가 확인 질문 수/사례 · 낮은 오류 비율(1·5%) 정밀도.
출력: outputs/x8/confirm_b18.json
"""
from __future__ import annotations

import ast
import json
import random
import sys
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base17_eval" / "tools"))
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import b16_sim as B  # noqa: E402
import f1_doctor_review as F1  # noqa: E402

OUT = HERE / "outputs" / "x8"
NOISE = ["CLEAN", "NOISE2", "FLIP10", "POS2NEG", "DROP30"]
POLS = ["MEDMAP", "SW_FIX2", "IG_ALL"]
N = 1000
_S = None
_K = None


def _init():
    global _S, _K
    _S = B.Sim16(json.loads((B.OUTD / "kappa_MEDMAP_DEV.json").read_text()))
    _K = json.loads((B.OUTD / "score_b16.json").read_text())["kappa"]


def s_of(p, h):
    alt = max((i for i in range(len(p)) if i != h), key=lambda i: p[i])
    return float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), alt


def run(r, H, pol, noise, seed):
    S = _S
    rnd = random.Random(seed)
    codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
    st = S.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
    obs = [r.INITIAL_EVIDENCE]
    if noise == "NOISE2":
        extra = [e for e in S.binq if e not in codes and not st.is_asked(e)]
        for e in rnd.sample(extra, 2):
            st = st.with_answer(e, S.pos())
            obs.append(e)
    h = S.ci[H]
    res = {}
    for q in range(6):
        p = S.post(st)
        if q in (3, 5):
            s0, alt = s_of(p, h)
            k = _K[pol][str(q)]
            out = {"s0": s0}
            for c in (1, 2):
                st2, n_conf, s = st, 0, s0
                if s0 > k:
                    rec = [(e, st.answers[e]) for e in st.answers if e in S.pyes and e != r.INITIAL_EVIDENCE]
                    contrib = []
                    for e, a in rec:
                        ph, pa = np.clip(S.pyes[e][h], 1e-4, 1 - 1e-4), np.clip(S.pyes[e][alt], 1e-4, 1 - 1e-4)
                        yes = a.is_positive
                        contrib.append((abs(np.log((pa if yes else 1 - pa) / (ph if yes else 1 - ph))), e))
                    for _, e in sorted(contrib, reverse=True)[:c]:
                        truth = e in codes
                        n_conf += 1
                        st2 = replace(st2, answers={**st2.answers, e: S.pos() if truth else S.neg()})
                    s, _ = s_of(S.post(st2), h)
                out[f"c{c}"] = {"s": s, "n_conf": n_conf}
            res[q] = out
        if q == 5:
            break
        e, _ = S.pick16(pol, st, p, H, obs, rnd, q)
        if e is None:
            break
        yes = e in codes
        rec = yes
        if noise == "FLIP10" and rnd.random() < 0.10:
            rec = not yes
        if noise == "POS2NEG" and yes and rnd.random() < 0.20:
            rec = False
        if noise == "DROP30" and yes and rnd.random() < 0.30:
            continue
        st = st.with_answer(e, S.pos() if rec else S.neg())
        if rec:
            obs.append(e)
    return res


def _work(idx):
    import pandas as pd
    df = pd.read_csv(B.OUTD / "set_EVAL16.csv")
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        typ, H = F1.hyp_for(r)
        if H not in _S.ci:
            continue
        o = {"i": int(i), "type": typ}
        for pol in POLS:
            for nz in NOISE:
                o[f"{pol}|{nz}"] = run(r, H, pol, nz, 1000 + int(i))
        out.append(o)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    import pandas as pd
    _init()
    n = len(pd.read_csv(B.OUTD / "set_EVAL16.csv"))
    idx = sorted(random.Random(23).sample(range(n), N))                 # BASE-17 x5 와 같은 표본
    with Pool(3, initializer=_init) as p:
        rows = [x for part in p.map(_work, [idx[k::12] for k in range(12)]) for x in part]
    wr = np.array([r["type"] == "WRONG" for r in rows])
    res = {"doc": __doc__.split("출력:")[0].strip(), "n": len(rows), "results": {}}
    for pol in POLS:
        for nz in NOISE:
            d = {}
            for q in (3, 5):
                k = _K[pol][str(q)]
                for mode in ("none", "c1", "c2"):
                    s = np.array([r[f"{pol}|{nz}"][q]["s0"] if mode == "none" else r[f"{pol}|{nz}"][q][mode]["s"] for r in rows])
                    al = s > k
                    det, fa = float(al[wr].mean()), float(al[~wr].mean())
                    nc = float(np.mean([0 if mode == "none" else r[f"{pol}|{nz}"][q][mode]["n_conf"] for r in rows]))
                    prec = {pi: (pi * det / (pi * det + (1 - pi) * fa) if (pi * det + (1 - pi) * fa) > 0 else None) for pi in (0.01, 0.05)}
                    d[f"q{q}_{mode}"] = {"detect_wrong": det, "unnecessary_alert_on_correct": fa, "confirm_questions_per_case": nc, "precision_at_prevalence": prec}
            res["results"][f"{pol}|{nz}"] = d
    (OUT / "confirm_b18.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for k, d in res["results"].items():
        print(k, {m: (round(v["detect_wrong"], 3), round(v["unnecessary_alert_on_correct"], 3), round(v["confirm_questions_per_case"], 2)) for m, v in d.items() if m.startswith("q3")})


if __name__ == "__main__":
    main()

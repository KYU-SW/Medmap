"""BASE-17 추가 실험 5 — 입력 정보 오류·불완전성에 대한 추론 엔진 안정성(DDXPlus 합성 EVAL16 표본, 음성인식 성능 검증 아님, 2026-12-04).

같은 환자·같은 모의 판단(BASE-16)·같은 문턱(BASE-16 DEV κ, 재조정 없음). 오류 유형(사전 고정, 시드 고정):
  CLEAN   : 원본
  DROP30  : 양성 답의 30% 가 기록 안 됨(질문은 다시 할 수 있음 → 반복 질문 수 측정)
  FLIP10  : 답의 10% 가 반대로 기록(양성↔음성)
  POS2NEG : 양성 답의 20% 가 음성으로 기록(미확인·미추출을 음성 처리)
  NOISE2  : 시작 시 환자에게 없는 양성 소견 2개 추가(관련 없는 정보)
  CORRECT : 첫 질문 답을 반대로 기록했다가 질문 3 직후 바로잡음(수정 정보 반영 후 복구 여부)
  REPEAT  : 같은 답이 두 번 들어옴(상태가 같아야 함)
방법: MEDMAP · SW_FIX2 · IG_ALL · DISC. 지표: 질문 1·3·5 탐지·반박·정답 제시, CLEAN 대비 감소, 반복 질문 수, CORRECT 의 질문 5 복구율.
출력: outputs/x5/robust_b17.json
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
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import b16_sim as B  # noqa: E402
import f1_doctor_review as F1  # noqa: E402

OUT = HERE / "outputs" / "x5"
POLS = ["MEDMAP", "SW_FIX2", "IG_ALL", "DISC"]
NOISE = ["CLEAN", "DROP30", "FLIP10", "POS2NEG", "NOISE2", "CORRECT", "REPEAT"]
QMAX = 5
N = 1000
_S = None


def _init():
    global _S
    _S = B.Sim16(json.loads((B.OUTD / "kappa_MEDMAP_DEV.json").read_text()))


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
    steps, asked_log, first_wrong = [], [], None
    for q in range(QMAX + 1):
        if noise == "CORRECT" and q == 3 and first_wrong is not None:
            e0, true_yes = first_wrong
            st = replace(st, answers={**st.answers, e0: S.pos() if true_yes else S.neg()})
            if true_yes and e0 not in obs:
                obs.append(e0)
            if not true_yes and e0 in obs:
                obs.remove(e0)
        p = S.post(st)
        alt = max((i for i in range(len(S.cls)) if i != h), key=lambda i: p[i])
        steps.append({"s": float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), "alt": int(alt)})
        if q == QMAX:
            break
        e, _ = S.pick16(pol, st, p, H, obs, rnd, q)
        if e is None:
            break
        asked_log.append(e)
        yes = e in codes
        rec = yes
        if noise == "FLIP10" and rnd.random() < 0.10:
            rec = not yes
        if noise == "POS2NEG" and yes and rnd.random() < 0.20:
            rec = False
        if noise == "CORRECT" and q == 0:
            rec = not yes
            first_wrong = (e, yes)
        if noise == "DROP30" and yes and rnd.random() < 0.30:
            continue                                     # 기록 안 됨(다시 물을 수 있음)
        st = st.with_answer(e, S.pos() if rec else S.neg())
        if noise == "REPEAT":
            st = replace(st, answers={**st.answers, e: S.pos() if rec else S.neg()})
        if rec:
            obs.append(e)
    return steps, len(asked_log) - len(set(asked_log))


def _work(idx):
    import pandas as pd
    df = pd.read_csv(B.OUTD / "set_EVAL16.csv")
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        typ, H = F1.hyp_for(r)
        if H not in _S.ci:
            continue
        o = {"i": int(i), "type": typ, "ti": _S.ci[r.PATHOLOGY]}
        for pol in POLS:
            for nz in NOISE:
                st, rep = run(r, H, pol, nz, 1000 + int(i))
                o[f"{pol}|{nz}"] = {"s": [x["s"] for x in st], "alt": [x["alt"] for x in st], "rep": rep}
        out.append(o)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    import pandas as pd
    n = len(pd.read_csv(B.OUTD / "set_EVAL16.csv"))
    idx = sorted(random.Random(23).sample(range(n), N))
    with Pool(4, initializer=_init) as p:
        rows = [x for part in p.map(_work, [idx[k::16] for k in range(16)]) for x in part]
    kap = json.loads((B.OUTD / "score_b16.json").read_text())["kappa"]
    wr = np.array([r["type"] == "WRONG" for r in rows])
    res = {"doc": __doc__.split("출력:")[0].strip(), "n": len(rows), "n_wrong": int(wr.sum()), "policies": {}}
    for pol in POLS:
        res["policies"][pol] = {}
        for nz in NOISE:
            d = {}
            for q in (1, 3, 5):
                k = kap[pol][str(q)]
                s = np.array([r[f"{pol}|{nz}"]["s"][min(q, len(r[f"{pol}|{nz}"]["s"]) - 1)] for r in rows])
                a = np.array([r[f"{pol}|{nz}"]["alt"][min(q, len(r[f"{pol}|{nz}"]["alt"]) - 1)] for r in rows])
                ti = np.array([r["ti"] for r in rows])
                al = s > k
                d[q] = {"detect_wrong": float(al[wr].mean()), "unnecessary_alert_on_correct": float(al[~wr].mean()), "correct_to_truth": float((al & (a == ti))[wr].mean())}
            d["repeat_questions_per_case"] = float(np.mean([r[f"{pol}|{nz}"]["rep"] for r in rows]))
            res["policies"][pol][nz] = d
        for nz in NOISE[1:]:
            for q in (3, 5):
                c, x = res["policies"][pol]["CLEAN"][q], res["policies"][pol][nz][q]
                res["policies"][pol][nz][f"delta_vs_clean_q{q}"] = {m: x[m] - c[m] for m in c}
    (OUT / "robust_b17.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for pol in POLS:
        for nz in NOISE:
            v = res["policies"][pol][nz]
            print(pol, nz, {q: (round(v[q]["detect_wrong"], 3), round(v[q]["unnecessary_alert_on_correct"], 3), round(v[q]["correct_to_truth"], 3)) for q in (1, 3, 5)}, "rep", round(v["repeat_questions_per_case"], 2))


if __name__ == "__main__":
    main()

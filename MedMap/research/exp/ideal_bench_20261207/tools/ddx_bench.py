"""이상적 입력 벤치 — DDXPlus 트랙 A(판단 검증)·B(질문 선택)·D(대안) (2026-12-07, 82회차).

기여: 핵심 기술 1(판단 검증 정확성) · 3(질문 효율).
이상적 입력 = DDXPlus 구조화 증거(생성기 정답, 입력 정확성 A등급 — 단 합성). 모든 질문에 실제(생성기) 답이 있음.
모의 의사 판단 = BASE-15 hyp_for(키 해시 50% WRONG = 생성기 감별 목록 최상위 오답) — 실제 의사 아님.
같은 조건: 같은 k10 진단 엔진·같은 우도표(pyes)·같은 예/아니오 후보 208·같은 답 규칙(EVIDENCES 에 있으면 예)·같은 초기 정보(나이·성별·첫 증상).
점수 s = log P(엔진 최선 대안) − log P(H). 판정 문턱은 DEV_I 에서만(방법·질문 수별 CORRECT 의 10% 반박).

방법(모두 질문 후보·답 동일, 알고리즘만 다름):
 B0 RANDOM · B5 IG_ALL(전체 정보이득) · IG_HALT(H+상위 대안 3 정보이득) · DISC(H vs 1위 대안 |Δpyes|)
 B6 MEDMAP(BASE-15/16 핵심 점수 = 의사 가설 중심 기대 |log 우도비|) · MEDMAP_NOHYP(의사 판단 제거 대조)
 N1 HBIN_LR  : H 참/거짓 이진 변수의 정보이득(우도표 베이즈) — GPT Q4 '의료진 판단 중심 정보'의 확률판
 C1 SIM_HBIN : 가상 응답을 실제 판정 엔진(k10)에 넣어 H 이진 엔트로피 감소 기대값(Claude 제안 — 점수표≠판정 엔진 불일치 해소)
 C1b SIM_MARGIN: 같은 시뮬레이션, 기대 |Δs|
 Q3 LOOK2    : SIM_HBIN 2단계 적응 탐색(1단계 상위 K1, 2단계 응답별 상위 K2 — 가지치기 근사; 작은 집합 완전 탐색은 ddx_exact.py)
 L* LEARN_*  : 소규모 학습 순위(ddx_learn.py 가 학습, 여기서는 모델 파일 로드)
 ORACLE1     : 실제 답·정답 방향을 보는 탐욕 상한(참고용, 부정행위 — 비교 순위에 넣지 않음)
P(응답) 은 우도표 P(예)=Σ p_i pyes_i 만 사용(다른 확률 생성 없음).
"""
from __future__ import annotations

import ast
import json
import math
import os
import pickle
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base15_eval" / "tools"))
import f1_doctor_review as F1  # noqa: E402  BASE-15 원본(수정 없음)

QMAX = 5
SEED = 20261207
K1, K2 = 8, 8
EPS = 1e-12
OUTD = HERE / "outputs" / "ddx"


def hb(x):
    x = min(max(x, 1e-12), 1 - 1e-12)
    return -(x * math.log2(x) + (1 - x) * math.log2(1 - x))


class Bench(F1.Sim):
    def __init__(self, learn_models=None):
        super().__init__()
        self.models = learn_models or {}
        self.PY = np.stack([self.pyes[e] for e in self.binq])      # (208, 49)
        self.bi = {e: i for i, e in enumerate(self.binq)}

    # ---- 공통 ----
    def s_of(self, p, h):
        alt = max((i for i in range(len(p)) if i != h), key=lambda i: p[i])
        return float(math.log(max(p[alt], EPS)) - math.log(max(p[h], EPS))), alt

    def ans(self, st, e, yes):
        return st.with_answer(e, self.pos() if yes else self.neg())

    def py_yes(self, p, e):
        return float(np.clip((p * self.pyes[e]).sum(), 1e-9, 1 - 1e-9))

    # ---- 점수들 ----
    def hbin_lr(self, p, cand, h):
        out = {}
        ph = p[h]
        h0 = hb(ph)
        for e in cand:
            py = self.pyes[e]
            a = float((p * py).sum())
            v = h0
            for pa, l in ((a, py), (1 - a, 1 - py)):
                if pa <= 0:
                    continue
                v -= pa * hb(ph * l[h] / pa)
            out[e] = v
        return out

    def sim(self, st, p, cand, h):
        """가상 응답(예/아니오)을 판정 엔진에 넣음. 원본 상태 불변(PatientState 는 불변 객체)."""
        s0, _ = self.s_of(p, h)
        h0 = hb(p[h])
        res = {}
        for e in cand:
            a = self.py_yes(p, e)
            vals = []
            for yes, pa in ((True, a), (False, 1 - a)):
                q = self.post(self.ans(st, e, yes))
                s1, _ = self.s_of(q, h)
                vals.append((pa, q, s1))
            res[e] = {"hbin": h0 - sum(pa * hb(q[h]) for pa, q, _ in vals), "margin": sum(pa * abs(s1 - s0) for pa, _, s1 in vals),
                      "post": vals}
        return res

    def medmap(self, cand, p, h, obs):
        return self.medmap_scores_(cand, p, h, obs)

    def medmap_scores_(self, cand, p, h, observed_pos):
        order = np.argsort(-p)
        alts = [i for i in order if i != h][:3]
        tgt = set()
        unexpl = [e for e in observed_pos if e in self.pyes and self.pyes[e][h] < 0.05]
        for e in unexpl:
            tgt |= {i for i in range(len(self.cls)) if i != h and self.pyes[e][i] >= 0.3}
        tgt = sorted(tgt, key=lambda i: -p[i])[:5] or alts
        w = np.array([p[i] for i in tgt])
        w = w / w.sum() if w.sum() > 0 else np.ones(len(tgt)) / len(tgt)
        eps = 1e-4
        idx = [self.bi[e] for e in cand]
        ph = np.clip(self.PY[idx, h], eps, 1 - eps)
        s = np.zeros(len(cand))
        for wi, i in zip(w, tgt):
            pa = np.clip(self.PY[idx, i], eps, 1 - eps)
            s += wi * 0.5 * ((ph + pa) * np.abs(np.log(ph / pa)) + ((1 - ph) + (1 - pa)) * np.abs(np.log((1 - ph) / (1 - pa))))
        return dict(zip(cand, s.tolist()))

    def features(self, st, p, cand, h, obs, q, simres=None):
        """학습 모델 특징(정답·실제 답 미사용). 순서 고정 = FEATS."""
        s0, a1 = self.s_of(p, h)
        order = [i for i in np.argsort(-p) if i != h][:3]
        w = np.array([p[i] for i in order])
        w = w / w.sum()
        ig_all = self.ig(p, cand)
        ig_h = self.ig(p, cand, restrict=[h] + order)
        hl = self.hbin_lr(p, cand, h)
        mm = self.medmap(cand, p, h, obs)
        sr = simres if simres is not None else self.sim(st, p, cand, h)
        X = []
        for e in cand:
            py = self.pyes[e]
            X.append([py[h], py[a1], float((w * py[order]).sum()), self.py_yes(p, e), ig_all[e], ig_h[e], hl[e], mm[e],
                      abs(py[h] - py[a1]), sr[e]["hbin"], sr[e]["margin"], p[h], s0, q])
        return np.array(X, dtype=np.float64), sr

    def features_nosim(self, p, cand, h, obs, q):
        """features 와 같은 순서에서 sim_hbin·sim_margin(9·10열) 제외 — 엔진 가상 응답 호출 없음."""
        s0, a1 = self.s_of(p, h)
        order = [i for i in np.argsort(-p) if i != h][:3]
        w = np.array([p[i] for i in order])
        w = w / w.sum()
        ig_all = self.ig(p, cand)
        ig_h = self.ig(p, cand, restrict=[h] + order)
        hl = self.hbin_lr(p, cand, h)
        mm = self.medmap(cand, p, h, obs)
        X = []
        for e in cand:
            py = self.pyes[e]
            X.append([py[h], py[a1], float((w * py[order]).sum()), self.py_yes(p, e), ig_all[e], ig_h[e], hl[e], mm[e],
                      abs(py[h] - py[a1]), p[h], s0, q])
        return np.array(X, dtype=np.float64)

    # ---- 선택 ----
    def pick(self, pol, st, p, H, obs, rnd, q, truth_dir=None, codes=None):
        cand = [e for e in self.binq if not st.is_asked(e)]
        if not cand:
            return None, {}
        h = self.ci[H]
        tie = lambda d: max(d, key=lambda e: (round(d[e], 12), -int(e[2:])))
        order = [i for i in np.argsort(-p) if i != h][:3]
        if pol == "RANDOM":
            return rnd.choice(cand), {}
        if pol == "IG_ALL":
            return tie(self.ig(p, cand)), {}
        if pol == "IG_HALT":
            return tie(self.ig(p, cand, restrict=[h] + order)), {}
        if pol == "DISC":
            return tie({e: abs(self.pyes[e][h] - self.pyes[e][order[0]]) for e in cand}), {}
        if pol == "MEDMAP":
            return tie(self.medmap(cand, p, h, obs)), {}
        if pol == "MEDMAP_NOHYP":
            h2 = int(np.argmax(p))
            return tie(self.medmap(cand, p, h2, obs)), {}
        if pol == "HBIN_LR":
            return tie(self.hbin_lr(p, cand, h)), {}
        if pol in ("HBIN2_IG", "SIMH2_IG"):   # 조합(DEV 결과 근거, 고정 전환): 처음 2문항 = H 이진 정보이득, 이후 = 전체 정보이득(대안 구별)
            if q < 2:
                return self.pick("HBIN_LR" if pol == "HBIN2_IG" else "SIM_HBIN", st, p, H, obs, rnd, q)
            return self.pick("IG_ALL", st, p, H, obs, rnd, q)
        if pol in ("SIM_HBIN", "SIM_MARGIN"):
            sr = self.sim(st, p, cand, h)
            k = "hbin" if pol == "SIM_HBIN" else "margin"
            return tie({e: sr[e][k] for e in cand}), {}
        if pol == "LOOK2":
            sr = self.sim(st, p, cand, h)
            top = sorted(cand, key=lambda e: (-round(sr[e]["hbin"], 12), int(e[2:])))[:K1]
            best = {}
            for e in top:
                exp_h = 0.0
                for (pa, q1, _s), yes in zip(sr[e]["post"], (True, False)):
                    st1 = self.ans(st, e, yes)
                    c2 = [x for x in cand if x != e]
                    hl = self.hbin_lr(q1, c2, h)
                    c2 = sorted(c2, key=lambda x: (-round(hl[x], 12), int(x[2:])))[:K2]
                    sr2 = self.sim(st1, q1, c2, h)
                    hmin = hb(q1[h]) - max(sr2[x]["hbin"] for x in c2) if c2 else hb(q1[h])
                    exp_h += pa * hmin
                best[e] = hb(p[h]) - exp_h
            return tie(best), {}
        if pol.endswith("_NOSIM"):   # 82회차: 가상 응답(SIM) 특징 없이 — 판정 엔진 호출 없음
            X = self.features_nosim(p, cand, h, obs, q)
            m = self.models[pol]
            sc = m["predict"](X)
            return tie(dict(zip(cand, [float(v) for v in sc]))), {}
        if pol.startswith("LEARN_"):
            X, _ = self.features(st, p, cand, h, obs, q)
            m = self.models[pol]
            sc = m["predict"](X)
            return tie(dict(zip(cand, [float(v) for v in sc]))), {}
        if pol == "ORACLE1":   # 참고 상한: 실제 답·정답 방향 사용(부정행위)
            s0, _ = self.s_of(p, h)
            d = {}
            for e in cand:
                s1, _ = self.s_of(self.post(self.ans(st, e, e in codes)), h)
                d[e] = truth_dir * (s1 - s0)
            return tie(d), {}
        raise ValueError(pol)

    def run_case(self, r, H, pol, seed, kind):
        toks = ast.literal_eval(r.EVIDENCES)
        codes = {t.split("_@_")[0] for t in toks}
        st = self.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
        rnd = random.Random(seed)
        obs = [r.INITIAL_EVIDENCE]
        tdir = 1.0 if kind == "WRONG" else -1.0
        out = {"s": [], "top1": [], "truth_rank": [], "alt": [], "qs": [], "ans": []}
        for q in range(QMAX + 1):
            p = self.post(st)
            h = self.ci[H]
            s, alt = self.s_of(p, h)
            out["s"].append(round(s, 6))
            out["alt"].append(self.cls[alt])
            out["top1"].append(self.cls[int(np.argmax(p))])
            out["truth_rank"].append(int((p > p[self.ci[r.PATHOLOGY]]).sum()) + 1)
            if q == QMAX:
                break
            e, _ = self.pick(pol, st, p, H, obs, rnd, q, truth_dir=tdir, codes=codes)
            if e is None:
                break
            yes = e in codes
            st = self.ans(st, e, yes)
            out["qs"].append(e)
            out["ans"].append(int(yes))
            if yes:
                obs.append(e)
        return out


# ---- 병렬 실행 ----
_B = None


def _init(model_path):
    global _B
    models = {}
    if model_path and Path(model_path).exists():
        models = load_models(model_path)
    _B = Bench(models)


def load_models(path):
    raw = pickle.loads(Path(path).read_bytes())
    out = {}
    for name, obj in raw.items():
        out[name] = {"predict": obj.predict}
    return out


HYP_MODE = os.environ.get("HYP_MODE", "TOP")   # E3 강건성: SECOND = WRONG 가설을 감별 목록 두 번째 오답으로


def hyp_variant(r):
    kind, H = F1.hyp_for(r)
    if HYP_MODE == "SECOND" and kind == "WRONG":
        dd = ast.literal_eval(r.DIFFERENTIAL_DIAGNOSIS)
        alts = [d for d, p in sorted(dd, key=lambda x: -x[1]) if d != r.PATHOLOGY]
        if len(alts) >= 2:
            H = alts[1]
    return kind, H


def _job(args):
    i, row, pol, split = args
    r = pd.Series(row)
    kind, H = hyp_variant(r)
    if H not in _B.ci:
        return {"i": i, "skip": "H_not_in_model"}
    t = time.time()
    o = _B.run_case(r, H, pol, SEED + i, kind)
    o.update({"i": i, "kind": kind, "H": H, "truth": r.PATHOLOGY, "sec": round(time.time() - t, 3)})
    return o


def run(split, pols, n=None, procs=6, model_path=None, tag=""):
    OUTD.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(HERE / "outputs" / "splits" / f"{split}.csv")
    if n:
        df = df.head(n)
    rows = df.to_dict("records")
    for pol in pols:
        f = OUTD / f"pred_{split}{tag}_{pol}.jsonl"
        done = OUTD / f"pred_{split}{tag}_{pol}.done"
        if done.exists():
            print("skip(done)", f.name, flush=True)
            continue
        t = time.time()
        with Pool(procs, initializer=_init, initargs=(model_path,)) as pool:
            res = pool.map(_job, [(i, rows[i], pol, split) for i in range(len(rows))], chunksize=4)
        with f.open("w") as fh:
            for o in res:
                fh.write(json.dumps(o, ensure_ascii=False) + "\n")
        done.write_text(json.dumps({"n": len(res), "sec": round(time.time() - t, 1)}))
        print(pol, split, len(res), f"{time.time() - t:.1f}s", flush=True)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--pols", required=True)
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--models", default=None)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    run(a.split, a.pols.split(","), a.n, a.procs, a.models, a.tag)

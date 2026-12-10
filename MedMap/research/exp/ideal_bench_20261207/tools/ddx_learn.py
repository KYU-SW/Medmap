"""소규모 학습 질문 순위 모델(지시 10·11절, 학습 목적 C·D·F) — DDXPlus 합성.

정답(학습 신호): 후보 질문을 실제로 물었을 때(생성기 답) 판정 엔진 점수 s 가 '정답 방향'으로 움직인 양
   y = (s_after − s_before) × (+1 if 모의 판단 WRONG else −1)
   - 생성기 정답 질환(독립 정답)과 실제 답을 사용 — 기존 점수식(MEDMAP·IG)의 출력을 정답으로 쓰지 않음.
   - 단, s 는 k10 판정 엔진 출력이므로 '엔진 판정을 정답 쪽으로 빨리 옮기는 질문'을 배우는 것. 임상 질문 중요도 학습 아님.
특징: ddx_bench.Bench.features(정답·실제 답 미사용) — 우도표 값·IG·HBIN·MEDMAP·DISC·엔진 가상응답(SIM) 값·p_H·s·단계.
상태 생성: 사례마다 행동 방식(MEDMAP·IG_HALT·RANDOM·SIM_HBIN 중 해시 배정)으로 질문 0~4 단계 진행, 각 단계 모든 후보 기록.
분할: TRAIN_L 4,000(학습) · VAL_L 1,000(모델 선택). DEV_I·EVAL_I 는 학습에 안 씀.
모델: L1 선형(Ridge) · L2 결정나무 · L4 LightGBM 회귀 · L6 LightGBM 순위(lambdarank, 환자·단계 묶음) · L5 작은 MLP.
"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ddx_bench as DB  # noqa: E402

HERE = DB.HERE
OUTD = HERE / "outputs" / "learn"
FEATS = ["pyes_h", "pyes_alt1", "pyes_alt3w", "p_yes", "ig_all", "ig_halt", "hbin_lr", "medmap", "disc", "sim_hbin", "sim_margin", "p_h", "s_now", "q"]
BEHAV = ["MEDMAP", "IG_HALT", "RANDOM", "SIM_HBIN"]
STEPS = 5
_B = None


def _init():
    global _B
    _B = DB.Bench()


def _gen(args):
    i, row = args
    r = pd.Series(row)
    kind, H = DB.F1.hyp_for(r)
    if H not in _B.ci:
        return None
    import ast
    import random
    codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
    beh = BEHAV[int(hashlib.sha256(f"BEH|{i}|{r.EVIDENCES}".encode()).hexdigest()[:8], 16) % len(BEHAV)]
    tdir = 1.0 if kind == "WRONG" else -1.0
    st = _B.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
    obs = [r.INITIAL_EVIDENCE]
    rnd = random.Random(DB.SEED + i)
    Xs, ys, ya, gs = [], [], [], []
    h = _B.ci[H]
    for q in range(STEPS):
        p = _B.post(st)
        cand = [e for e in _B.binq if not st.is_asked(e)]
        X, sr = _B.features(st, p, cand, h, obs, q)
        s0, _ = _B.s_of(p, h)
        for e in cand:
            (pa_y, _qy, sy), (pa_n, _qn, sn) = sr[e]["post"]
            s1 = sy if e in codes else sn
            ys.append(tdir * (s1 - s0))
            ya.append(abs(s1 - s0))
        Xs.append(X.astype(np.float32))
        gs.append(len(cand))
        e, _ = _B.pick(beh, st, p, H, obs, rnd, q)
        yes = e in codes
        st = _B.ans(st, e, yes)
        if yes:
            obs.append(e)
    return {"i": i, "kind": kind, "beh": beh, "X": np.vstack(Xs), "y": np.array(ys, np.float32), "yabs": np.array(ya, np.float32), "groups": gs}


def gen(split, procs=8):
    OUTD.mkdir(parents=True, exist_ok=True)
    f = OUTD / f"data_{split}.npz"
    if f.exists():
        return
    df = pd.read_csv(HERE / "outputs" / "splits" / f"{split}.csv")
    rows = df.to_dict("records")
    t = time.time()
    with Pool(procs, initializer=_init) as pool:
        res = [r for r in pool.map(_gen, list(enumerate(rows)), chunksize=8) if r]
    X = np.vstack([r["X"] for r in res])
    y = np.concatenate([r["y"] for r in res])
    ya = np.concatenate([r["yabs"] for r in res])
    g = np.array([x for r in res for x in r["groups"]])
    case = np.concatenate([[r["i"]] * len(r["y"]) for r in res])
    np.savez_compressed(f, X=X, y=y, yabs=ya, groups=g, case=case)
    print(split, X.shape, f"{time.time() - t:.0f}s", flush=True)


def eval_rank(pred, y, groups):
    """묶음(사례·단계)별: 상위 1 선택의 실제 y 평균 · 최선 y 대비 비율 · 상위1이 y 상위 5% 안 비율."""
    o = 0
    top, best, hit = [], [], []
    for g in groups:
        pp, yy = pred[o:o + g], y[o:o + g]
        k = int(np.argmax(pp))
        top.append(yy[k])
        best.append(yy.max())
        hit.append(yy[k] >= np.quantile(yy, 0.95))
        o += g
    return {"mean_y_top1": float(np.mean(top)), "mean_y_best": float(np.mean(best)), "hit_top5pct": float(np.mean(hit))}


def train():
    import lightgbm as lgb
    from sklearn.linear_model import Ridge
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeRegressor
    tr = np.load(OUTD / "data_TRAIN_L.npz")
    va = np.load(OUTD / "data_VAL_L.npz")
    Xt, yt, gt = tr["X"], tr["y"], tr["groups"]
    Xv, yv, gv = va["X"], va["y"], va["groups"]
    rep = {"n_train_rows": int(len(yt)), "n_val_rows": int(len(yv)), "n_train_groups": int(len(gt)), "feats": FEATS}
    models, cost = {}, {}
    t = time.time()
    models["LEARN_LIN"] = make_pipeline(StandardScaler(), Ridge(alpha=1.0)).fit(Xt, yt)
    cost["LEARN_LIN"] = time.time() - t
    t = time.time()
    models["LEARN_TREE"] = DecisionTreeRegressor(max_depth=6, min_samples_leaf=200, random_state=0).fit(Xt, yt)
    cost["LEARN_TREE"] = time.time() - t
    t = time.time()
    models["LEARN_GBM"] = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=200, subsample=0.8,
                                            subsample_freq=1, colsample_bytree=0.8, n_jobs=4, random_state=0, verbose=-1).fit(
        Xt, yt, eval_set=[(Xv, yv)], callbacks=[lgb.early_stopping(30, verbose=False)])
    cost["LEARN_GBM"] = time.time() - t
    # 순위 학습: 묶음 안 y 를 0~4 등급(묶음 내 분위)으로
    def rel(y, groups):
        out = np.zeros(len(y), np.int32)
        o = 0
        for g in groups:
            yy = y[o:o + g]
            qs = np.quantile(yy, [0.5, 0.8, 0.95, 0.99])
            out[o:o + g] = np.searchsorted(qs, yy, side="right")
            o += g
        return out
    t = time.time()
    models["LEARN_RANK"] = lgb.LGBMRanker(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=100, n_jobs=4, random_state=0,
                                          verbose=-1).fit(Xt, rel(yt, gt), group=gt, eval_set=[(Xv, rel(yv, gv))], eval_group=[gv],
                                                          eval_at=[1, 3], callbacks=[lgb.early_stopping(30, verbose=False)])
    cost["LEARN_RANK"] = time.time() - t
    t = time.time()
    sub = np.random.RandomState(0).choice(len(yt), min(600000, len(yt)), replace=False)
    models["LEARN_MLP"] = make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(64, 32), max_iter=40, early_stopping=True,
                                                                       random_state=0)).fit(Xt[sub], yt[sub])
    cost["LEARN_MLP"] = time.time() - t
    # 비교 기준: 학습 없는 특징 하나만으로 순위(같은 VAL 묶음)
    base = {f"FEAT_{FEATS[j]}": Xv[:, j] for j in (4, 5, 6, 7, 8, 9, 10)}
    rep["val"] = {k: eval_rank(m.predict(Xv), yv, gv) for k, m in models.items()}
    rep["val"].update({k: eval_rank(v, yv, gv) for k, v in base.items()})
    rep["val"]["ORACLE_label"] = eval_rank(yv, yv, gv)
    rep["train_sec"] = {k: round(v, 1) for k, v in cost.items()}
    # 모방 확인: 학습 점수와 기존 점수의 묶음 내 순위 상관(스피어만, 1,000 묶음 표본)
    from scipy.stats import spearmanr
    imit = {}
    for k, m in models.items():
        pv = m.predict(Xv)
        rs = {}
        for j, name in ((7, "medmap"), (9, "sim_hbin"), (5, "ig_halt")):
            vals, o = [], 0
            for g in gv[:1000]:
                vals.append(spearmanr(pv[o:o + g], Xv[o:o + g, j]).correlation)
                o += g
            rs[name] = float(np.nanmean(vals))
        imit[k] = rs
    rep["imitation_spearman_val"] = imit
    if hasattr(models["LEARN_GBM"], "feature_importances_"):
        rep["gbm_importance_gain"] = dict(zip(FEATS, [int(x) for x in models["LEARN_GBM"].booster_.feature_importance("gain")]))
    (OUTD / "models.pkl").write_bytes(pickle.dumps(models))
    (OUTD / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep["val"], indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8)
    else:
        train()

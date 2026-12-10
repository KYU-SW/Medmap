"""지시 16절: LEARN_RANK·LEARN_GBM 에서 가상 응답 특징(sim_hbin·sim_margin) 제거 모델 — 같은 학습 자료(TRAIN_L)·같은 설정. 출력 outputs/learn/models_nosim.pkl."""
import json, pickle, time, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ddx_learn as DL
import lightgbm as lgb
D = DL.OUTD
tr, va = np.load(D / "data_TRAIN_L.npz"), np.load(D / "data_VAL_L.npz")
keep = [i for i in range(14) if i not in (9, 10)]
Xt, yt, gt, Xv, yv, gv = tr["X"][:, keep], tr["y"], tr["groups"], va["X"][:, keep], va["y"], va["groups"]
def rel(y, groups):
    out = np.zeros(len(y), np.int32); o = 0
    for g in groups:
        yy = y[o:o + g]; qs = np.quantile(yy, [0.5, 0.8, 0.95, 0.99]); out[o:o + g] = np.searchsorted(qs, yy, side="right"); o += g
    return out
t = time.time()
m = {"LEARN_RANK_NOSIM": lgb.LGBMRanker(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=100, n_jobs=4, random_state=0, verbose=-1).fit(
        Xt, rel(yt, gt), group=gt, eval_set=[(Xv, rel(yv, gv))], eval_group=[gv], eval_at=[1, 3], callbacks=[lgb.early_stopping(30, verbose=False)])}
c1 = time.time() - t; t = time.time()
m["LEARN_GBM_NOSIM"] = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=200, subsample=0.8, subsample_freq=1,
        colsample_bytree=0.8, n_jobs=4, random_state=0, verbose=-1).fit(Xt, yt, eval_set=[(Xv, yv)], callbacks=[lgb.early_stopping(30, verbose=False)])
c2 = time.time() - t
rep = {k: DL.eval_rank(v.predict(Xv), yv, gv) for k, v in m.items()}
rep["train_sec"] = {"LEARN_RANK_NOSIM": round(c1, 1), "LEARN_GBM_NOSIM": round(c2, 1)}
(D / "models_nosim.pkl").write_bytes(pickle.dumps(m)); (D / "train_report_nosim.json").write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))

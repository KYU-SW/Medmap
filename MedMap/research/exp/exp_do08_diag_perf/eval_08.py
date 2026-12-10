"""EXP-DO-08 평가(PREREG_08 §7~§15). 데이터 접근 없음 — 행렬·라벨만 받는다. 합성 시험(tests/test_08.py)으로 검증.

원칙: 전처리·학습·임계값은 학습 fold 안(내부 3-fold OOF 점수)에서만. 검증 fold 라벨·분포는 학습에 쓰지 않는다.
동점(이산 점수)의 경고 예산 발견은 무작위 순위 기대값 + 초기하 분산 — 정답으로 동점 순서를 정하지 않는다.
"""
from __future__ import annotations

import math

import numpy as np

SEED = 20261129
BUDGETS = (0.05, 0.10, 0.20, 0.30, 0.50)
TARGET_SENS = (0.80, 0.90, 0.95)
LGBM_PARAMS = dict(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                   reg_lambda=1.0, n_jobs=4, random_state=SEED, verbose=-1)
LR_PARAMS = dict(C=1.0, solver="lbfgs", max_iter=5000)
MIN_CELL = 10


# ── 분할 ──
def make_folds(y, strata, k=5, seed=SEED):
    from sklearn.model_selection import StratifiedKFold
    y = np.asarray(y)
    strata = np.asarray(strata)
    for kk in (k, 3):
        f = np.full(len(y), -1)
        for i, (_tr, te) in enumerate(StratifiedKFold(n_splits=kk, shuffle=True, random_state=seed).split(np.zeros(len(y)), strata)):
            f[te] = i
        if all(y[f == i].sum() >= MIN_CELL for i in range(kk)):
            return f, kk
    return f, kk


# ── 모델 ──
def _model(name):
    if name == "LR":
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(**LR_PARAMS))
    if name == "LGBM":
        import lightgbm as lgb
        return lgb.LGBMClassifier(**LGBM_PARAMS)
    raise ValueError(name)


def fit_predict(name, Xtr, ytr, Xte):
    m = _model(name)
    m.fit(Xtr, ytr)
    return m.predict_proba(Xte)[:, 1]


def inner_oof(name, X, y, seed=SEED):
    """학습 fold 안 3-fold OOF 점수(임계값 선정 전용)."""
    from sklearn.model_selection import StratifiedKFold
    o = np.zeros(len(y))
    for tr, te in StratifiedKFold(n_splits=3, shuffle=True, random_state=seed).split(X, y):
        o[te] = fit_predict(name, X[tr], y[tr], X[te])
    return o


def thresholds_from(scores, y, prevalence):
    """학습 fold 점수·라벨 → 고정 임계값 사전: 기본(양성률 이상) / 예산 p((1−p) 분위수) / 목표 민감도(달성하는 최고 임계값)."""
    s = np.asarray(scores, float)
    y = np.asarray(y)
    th = {"default": None if prevalence is None else float(prevalence)}
    for p in BUDGETS:
        th[f"budget_{p:.2f}"] = float(np.quantile(s, 1 - p, method="higher"))
    pos = np.sort(s[y == 1])[::-1]
    for t in TARGET_SENS:
        if len(pos) == 0:
            th[f"sens_{t:.2f}"] = None
            continue
        k = math.ceil(t * len(pos))
        th[f"sens_{t:.2f}"] = float(pos[k - 1])                  # 점수 ≥ 이 값이면 학습 fold 민감도 ≥ t
    return th


def cv_model(name, X, y, folds):
    """반환 (oof 확률, fold 별 임계값 사전 목록). 확률은 학습 fold 모델로만."""
    X = np.asarray(X, float)
    y = np.asarray(y)
    oof = np.full(len(y), np.nan)
    ths = []
    for i in sorted(set(folds)):
        tr, te = folds != i, folds == i
        oof[te] = fit_predict(name, X[tr], y[tr], X[te])
        io = inner_oof(name, X[tr], y[tr])
        ths.append(thresholds_from(io, y[tr], y[tr].mean()))
    return oof, ths


def cv_fixed(score, y, folds):
    """학습 없는 점수(CDSS·B0 제외): 점수는 그대로, 임계값만 학습 fold 점수·라벨로."""
    s = np.asarray(score, float)
    y = np.asarray(y)
    ths = []
    for i in sorted(set(folds)):
        tr = folds != i
        ths.append(thresholds_from(s[tr], y[tr], None))
    return s, ths


def cv_prevalence(y, folds):
    y = np.asarray(y)
    s = np.zeros(len(y))
    for i in sorted(set(folds)):
        s[folds == i] = y[folds != i].mean()
    return s


def apply_thresholds(score, folds, ths, key):
    a = np.zeros(len(score), bool)
    ok = True
    for i, th in zip(sorted(set(folds)), ths):
        t = th.get(key)
        if t is None:
            ok = False
            continue
        m = folds == i
        a[m] = score[m] >= t
    return a, ok


# ── 지표 ──
def binary_metrics(y, alert, abstain=None) -> dict:
    y = np.asarray(y).astype(int)
    a = np.asarray(alert).astype(bool)
    tp, fp = int((a & (y == 1)).sum()), int((a & (y == 0)).sum())
    fn, tn = int((~a & (y == 1)).sum()), int((~a & (y == 0)).sum())
    d = lambda n, m: (n / m) if m else None
    sens, spec = d(tp, tp + fn), d(tn, tn + fp)
    out = {"n": len(y), "pos": int(y.sum()), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "sens": sens, "spec": spec, "ppv": d(tp, tp + fp), "npv": d(tn, tn + fn),
           "acc": d(tp + tn, len(y)), "bal_acc": None if sens is None or spec is None else (sens + spec) / 2, "alerts": tp + fp}
    if abstain is not None:
        ab = np.asarray(abstain).astype(bool)
        out["abstain_n"] = int(ab.sum())
        out["abstain_rate"] = d(int(ab.sum()), len(y))
        keep = ~ab
        if keep.sum():
            sub = binary_metrics(y[keep], a[keep])
            out["on_decided"] = {k: sub[k] for k in ("n", "pos", "tp", "fp", "fn", "tn", "sens", "spec", "ppv", "npv")}
    return out


def auroc(y, s):
    from sklearn.metrics import roc_auc_score
    y = np.asarray(y)
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else None


def auprc(y, s):
    from sklearn.metrics import average_precision_score
    y = np.asarray(y)
    return float(average_precision_score(y, s)) if y.sum() > 0 else None


def budget_expected(y, s, p) -> dict:
    """풀링 상위 K = ⌈pN⌉. 경계 동점 묶음은 무작위 순위 기대값. 반환 발견 기대·분산·경계 묶음 크기."""
    y = np.asarray(y).astype(int)
    s = np.asarray(s, float)
    n = len(y)
    K = math.ceil(p * n)
    exp_tp, var, left = 0.0, 0.0, K
    tie_n = 0
    for v in np.unique(s)[::-1]:
        m = s == v
        g, gp = int(m.sum()), int(y[m].sum())
        if left <= 0:
            break
        if g <= left:
            exp_tp += gp
            left -= g
        else:
            exp_tp += gp * left / g
            if g > 1:
                var += left * (gp / g) * (1 - gp / g) * (g - left) / (g - 1)
            tie_n = g
            left = 0
    P = int(y.sum())
    return {"K": K, "exp_detected": exp_tp, "detection_rate": (exp_tp / P) if P else None, "ppv": exp_tp / K if K else None, "var_detected": var,
            "boundary_tie_group": tie_n, "missed_rate": (1 - exp_tp / P) if P else None, "exp_alert_neg": K - exp_tp}


def topk_individual(s, p, tiebreak):
    """실패 사례 정의용 개별 경고(상위 K). 동점은 라벨 무관 고정 시드 순서(tiebreak) — 집계 전용."""
    n = len(s)
    K = math.ceil(p * n)
    order = np.lexsort((tiebreak, -np.asarray(s, float)))
    a = np.zeros(n, bool)
    a[order[:K]] = True
    return a


def calibration(y, p) -> dict:
    y = np.asarray(y, float)
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    lg = np.log(p / (1 - p))
    out = {"brier": float(np.mean((p - y) ** 2))}
    w = np.array([0.0, 1.0])
    X = np.column_stack([np.ones_like(lg), lg])
    for _ in range(100):                                            # 로지스틱 재보정(Newton): y ~ a + b·logit(p)
        z = X @ w
        mu = 1 / (1 + np.exp(-z))
        H = X.T @ (X * (mu * (1 - mu))[:, None]) + 1e-9 * np.eye(2)
        step = np.linalg.solve(H, X.T @ (y - mu))
        w = w + step
        if np.abs(step).max() < 1e-10:
            break
    out["cal_slope"] = float(w[1])
    w0 = 0.0
    for _ in range(100):                                            # 절편(기울기 1 고정, offset)
        mu = 1 / (1 + np.exp(-(lg + w0)))
        st = np.sum(y - mu) / max(np.sum(mu * (1 - mu)), 1e-12)
        w0 += st
        if abs(st) < 1e-10:
            break
    out["cal_intercept"] = float(w0)
    q = np.quantile(p, np.linspace(0, 1, 11))
    b = np.clip(np.searchsorted(q, p, side="right") - 1, 0, 9)
    out["deciles"] = [{"n": int((b == i).sum()), "mean_pred": float(p[b == i].mean()) if (b == i).any() else None,
                       "obs_pos": int(y[b == i].sum())} for i in range(10)]
    return out


def summary(y, s, folds=None, ths=None, abstain=None, prob=False, alert=None) -> dict:
    out = {"auroc": auroc(y, s), "auprc": auprc(y, s), "prevalence": float(np.mean(y)) if len(y) else None,
           "budgets": {f"{p:.2f}": budget_expected(y, s, p) for p in BUDGETS}}
    if out["auprc"] is not None and out["prevalence"]:
        out["auprc_lift"] = out["auprc"] / out["prevalence"]
    if alert is not None:
        out["default"] = binary_metrics(y, alert, abstain)
    if folds is not None and ths is not None:
        if alert is None:
            a, _ok = apply_thresholds(np.asarray(s, float), folds, ths, "default")
            out["default"] = binary_metrics(y, a, abstain)
        out["fixed_budget"] = {}
        for p in BUDGETS:
            a, ok = apply_thresholds(np.asarray(s, float), folds, ths, f"budget_{p:.2f}")
            out["fixed_budget"][f"{p:.2f}"] = {**binary_metrics(y, a), "applicable": ok}
        out["target_sens"] = {}
        for t in TARGET_SENS:
            a, ok = apply_thresholds(np.asarray(s, float), folds, ths, f"sens_{t:.2f}")
            m = binary_metrics(y, a)
            out["target_sens"][f"{t:.2f}"] = {**m, "applicable": ok, "achieved": (m["sens"] is not None and m["sens"] >= t)}
    if prob:
        out["calibration"] = calibration(y, s)
    return out


# ── 불확실성 ──
def _stat(name, y, s):
    if name == "auroc":
        return auroc(y, s)
    if name == "auprc":
        return auprc(y, s)
    if name.startswith("det_"):
        return budget_expected(y, s, float(name[4:]))["detection_rate"]
    raise ValueError(name)


def paired_bootstrap(y, scores: dict, pairs, stats=("det_0.10", "auroc", "auprc"), B=2000, seed=SEED) -> dict:
    """환자 단위 paired bootstrap(환자당 1행). 반환 {pair: {stat: {diff, lo, hi, p_two_sided, n_valid}}}."""
    y = np.asarray(y).astype(int)
    rng = np.random.default_rng(seed)
    n = len(y)
    idx = [rng.integers(0, n, n) for _ in range(B)]
    out = {}
    for a, b in pairs:
        sa, sb = np.asarray(scores[a], float), np.asarray(scores[b], float)
        res = {}
        for st in stats:
            obs_a, obs_b = _stat(st, y, sa), _stat(st, y, sb)
            if obs_a is None or obs_b is None:
                res[st] = {"diff": None}
                continue
            ds = []
            for ii in idx:
                yy = y[ii]
                if yy.sum() == 0 or yy.sum() == n:
                    continue
                va, vb = _stat(st, yy, sa[ii]), _stat(st, yy, sb[ii])
                if va is not None and vb is not None:
                    ds.append(va - vb)
            ds = np.asarray(ds)
            p = float(min(1.0, 2 * min((ds <= 0).mean(), (ds >= 0).mean()))) if len(ds) else None
            res[st] = {"a": obs_a, "b": obs_b, "diff": obs_a - obs_b, "lo": float(np.quantile(ds, 0.025)) if len(ds) else None,
                       "hi": float(np.quantile(ds, 0.975)) if len(ds) else None, "p_two_sided": p, "n_valid": int(len(ds))}
        out[f"{a}_vs_{b}"] = res
    return out


def ci_single(y, s, stat, B=2000, seed=SEED):
    y = np.asarray(y).astype(int)
    s = np.asarray(s, float)
    rng = np.random.default_rng(seed)
    n = len(y)
    v = []
    for _ in range(B):
        ii = rng.integers(0, n, n)
        if 0 < y[ii].sum() < n:
            x = _stat(stat, y[ii], s[ii])
            if x is not None:
                v.append(x)
    return (float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))) if v else (None, None)


def holm(pvals: dict, alpha=0.05) -> dict:
    items = sorted(((k, p) for k, p in pvals.items() if p is not None), key=lambda kv: kv[1])
    m = len(items)
    out, stop = {}, False
    for j, (k, p) in enumerate(items):
        ok = (not stop) and p <= alpha / (m - j)
        stop = stop or not ok
        out[k] = ok
    for k, p in pvals.items():
        out.setdefault(k, None)
    return out


def verdict(d: dict, n_pos: int, holm_ok=None) -> str:
    if d is None or d.get("diff") is None:
        return "NOT_APPLICABLE"
    if n_pos < MIN_CELL:
        return "INSUFFICIENT_SAMPLE"
    lo, hi = d.get("lo"), d.get("hi")
    if lo is None:
        return "NOT_APPLICABLE"
    sig = (lo > 0 or hi < 0) and (holm_ok is not False)
    if sig and lo > 0:
        return "IMPROVED"
    if sig and hi < 0:
        return "WORSENED"
    return "NO_DIFFERENCE_CONFIRMED"

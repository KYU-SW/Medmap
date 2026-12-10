"""3단계: 전문가 평가 비교용 평가 도구(설계 단계 — 실제 예측 성능 계산에는 아직 쓰지 않는다).

- 출력 규약: 방법의 출력은 -2..+2 정수 또는 None(판단 보류). 보류는 0(변화 없음)이 아니다.
- 지표: 다섯 단계 정확 일치, 방향(증가·감소·변화 없음) 일치, 평균 절대 오차, 이차 가중 카파, 보류율,
        판단한 행 안에서의 정확도, 전체 행 중 정확하게 판단한 비율(보류 = 오답 취급).
- 신뢰구간: 환자 단위 군집 부트스트랩.
- 분할: 환자 식별자 해시 기반 k겹(같은 환자·같은 내원의 행은 같은 겹).
- 누수 점검: 입력 열 허용 목록, 미래 단계 근거 차단.
"""
from __future__ import annotations

import hashlib

import numpy as np

SCORES = (-2, -1, 0, 1, 2)
ALLOWED_INPUT = {"One_Sentence_Extracted"} | {f"differential_{i}" for i in range(1, 6)} | {f"evidence_{i}" for i in range(1, 6)}
FORBIDDEN_INPUT = {"dxupdate", "rationale", "dxtrajectory", "primaryeddiagnosisname", "eddisposition", "Discharge_Summary_Text", "Progress_Note_Text", "HP_Note_Text",
                   "Consult_Text", "Imaging_Text", "Echo_Text", "ECG_Text", "ED_Provider_Notes_Text", "diagnosisname", "value", "displaystring"}


def sign(x):
    return (x > 0) - (x < 0)


def weighted_kappa(gold, pred) -> float | None:
    """이차 가중 카파(순서형 5단계). 한쪽이 한 값뿐이면 None."""
    g, p = np.asarray(gold), np.asarray(pred)
    if len(g) == 0:
        return None
    k = len(SCORES)
    O = np.zeros((k, k))
    for a, b in zip(g, p):
        O[a + 2, b + 2] += 1
    W = np.array([[(i - j) ** 2 / (k - 1) ** 2 for j in range(k)] for i in range(k)])
    E = np.outer(O.sum(1), O.sum(0)) / O.sum()
    den = (W * E).sum()
    return None if den == 0 else float(1 - (W * O).sum() / den)


def metrics(gold, pred) -> dict:
    """gold: 정수 목록. pred: 정수 또는 None(보류) 목록."""
    assert len(gold) == len(pred)
    n = len(gold)
    if any(p is not None and p not in SCORES for p in pred):
        raise ValueError("출력은 -2..+2 정수 또는 None(보류)만 허용")
    idx = [i for i, p in enumerate(pred) if p is not None]
    g, p = [gold[i] for i in idx], [pred[i] for i in idx]
    m = len(idx)
    exact = sum(a == b for a, b in zip(g, p))
    direc = sum(sign(a) == sign(b) for a, b in zip(g, p))
    return {"n": n, "answered": m, "abstained": n - m, "abstention_rate": (n - m) / n if n else None,
            "exact_among_answered": exact / m if m else None, "direction_among_answered": direc / m if m else None,
            "exact_of_all(보류=오답)": exact / n if n else None, "direction_of_all(보류=오답)": direc / n if n else None,
            "mae_among_answered": float(np.mean([abs(a - b) for a, b in zip(g, p)])) if m else None,
            "weighted_kappa_among_answered": weighted_kappa(g, p) if m else None}


def cluster_bootstrap(gold, pred, patients, key: str, n_boot=2000, seed=20261112):
    """환자 단위 군집 부트스트랩 95% 구간. 보류 행은 key 정의대로 처리."""
    pats = sorted(set(patients))
    by = {p: [i for i, q in enumerate(patients) if q == p] for p in pats}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = [i for p in rng.choice(len(pats), len(pats)) for i in by[pats[p]]]
        v = metrics([gold[i] for i in idx], [pred[i] for i in idx])[key]
        if v is not None:
            vals.append(v)
    valid = len(vals) / n_boot
    if valid < 0.95:                                                       # 지표가 정의되지 않는 반복이 5% 를 넘으면 구간을 보고하지 않음(좁아지는 쪽 편향 방지)
        return {"ci95": None, "n_valid": len(vals), "valid_fraction": valid}
    return {"ci95": [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))], "n_valid": len(vals), "valid_fraction": valid}


def paired_cluster_bootstrap(gold, pred_a, pred_b, patients, key: str, n_boot=2000, seed=20261112):
    """방법 A − 방법 B 의 차이. 같은 환자 재표본으로 두 방법을 함께 계산(paired). 차이의 95% 구간 하한 > 0 이어야 '개선'."""
    assert len(gold) == len(pred_a) == len(pred_b) == len(patients), "두 방법은 같은 행 집합·같은 순서여야 함"
    pats = sorted(set(patients))
    by = {p: [i for i, q in enumerate(patients) if q == p] for p in pats}
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        idx = [i for p in rng.choice(len(pats), len(pats)) for i in by[pats[p]]]
        g = [gold[i] for i in idx]
        a, b = metrics(g, [pred_a[i] for i in idx])[key], metrics(g, [pred_b[i] for i in idx])[key]
        if a is not None and b is not None:
            diffs.append(a - b)
    valid = len(diffs) / n_boot
    point = None
    pa, pb = metrics(gold, pred_a)[key], metrics(gold, pred_b)[key]
    if pa is not None and pb is not None:
        point = pa - pb
    if valid < 0.95:
        return {"diff": point, "ci95": None, "n_valid": len(diffs), "valid_fraction": valid}
    return {"diff": point, "ci95": [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))], "n_valid": len(diffs), "valid_fraction": valid}


def patient_fold(patient_id: str, k=5, salt="EXP-MAI-005") -> int:
    return int(hashlib.sha256(f"{salt}|{patient_id}".encode()).hexdigest(), 16) % k


def fold_overlap(patients, encounters, k=5) -> dict:
    """같은 환자·같은 내원이 여러 겹에 걸치는지 확인(0 이어야 함)."""
    f = [patient_fold(p, k) for p in patients]
    pf, ef = {}, {}
    for p, e, x in zip(patients, encounters, f):
        pf.setdefault(p, set()).add(x)
        ef.setdefault(e, set()).add(x)
    return {"patients_in_multiple_folds": sum(len(v) > 1 for v in pf.values()), "encounters_in_multiple_folds": sum(len(v) > 1 for v in ef.values()),
            "rows_per_fold": [f.count(i) for i in range(k)]}


def audit_inputs(columns) -> dict:
    cols = set(columns)
    bad = sorted(cols & FORBIDDEN_INPUT)
    unknown = sorted(cols - ALLOWED_INPUT - FORBIDDEN_INPUT)
    return {"ok": not bad and not unknown, "forbidden_used": bad, "not_in_allow_list": unknown}


def step_inputs(row: dict, step: int) -> dict:
    """평가 단계 step 의 입력: 요약 + 그 단계의 후보 + 그 단계까지의 근거. 이후 단계 근거는 넣지 않는다."""
    return {"summary": row.get("One_Sentence_Extracted"), "candidate": row.get(f"differential_{step}"),
            "evidence_so_far": [row.get(f"evidence_{i}") for i in range(1, step + 1)]}


def baseline_always_zero(n: int) -> list:
    return [0] * n


def baseline_train_mode(train_gold: list, n: int) -> list:
    """학습 겹의 최빈 점수만 사용(시험 겹 정답 미사용). 동률이면 절댓값이 작은 쪽, 그래도 동률(예: -1 과 +1)이면 음수 쪽(결정적이지만 비대칭 — 보고 시 명시)."""
    c = {s: train_gold.count(s) for s in SCORES}
    best = max(c.values())
    return [min((s for s in SCORES if c[s] == best), key=abs)] * n

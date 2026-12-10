"""EXP-MAI-008 순서형 출력 구조: 누적 이진 로지스틱 회귀 4개(경계 A~D).

- 특징: 같은 겹에서 학습된 BASE(D) 파이프라인의 TF-IDF 변환기('feat' 단계)를 그대로 사용 → 특징 공간이 BASE 와 동일.
- 경계 k(−2, −1, 0, +1): '정답 > k' 이진 로지스틱 회귀. 설정 = BASE 와 같은 LogisticRegression(C=1.0, lbfgs, max_iter=5000).
  공통 계수 비례오즈 모형 아님(경계마다 계수 따로).
- 단조성 보정(사전 고정): 누적 확률 q = (P(y>−2), P(y>−1), P(y>0), P(y>+1)) 가 비증가가 되도록
  같은 가중치 PAVA(인접 위반 평균) — 결정론적·좌우 대칭. 시험 정답 미사용.
- 점수 확률: P(−2)=1−q1, P(−1)=q1−q2, P(0)=q2−q3, P(+1)=q3−q4, P(+2)=q4.
- 최종 점수(두 모델 공통 규칙): 확률 최대 점수, 동점이면 SC 순서에서 앞(더 음수) — np.argmax 첫 위치.
"""
from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression

SC = (-2, -1, 0, 1, 2)
CUTS = (-2, -1, 0, 1)


def pava_nonincreasing(q: np.ndarray) -> np.ndarray:
    """행마다 비증가 수열로 L2 투영(같은 가중치 PAVA). q: (n, m)."""
    q = np.asarray(q, float)
    out = np.empty_like(q)
    for r in range(q.shape[0]):
        blocks = []                                       # [합, 개수]
        for v in q[r]:
            blocks.append([v, 1])
            while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] < blocks[-1][0] / blocks[-1][1]:
                s, c = blocks.pop()
                blocks[-1][0] += s
                blocks[-1][1] += c
        vals = []
        for s, c in blocks:
            vals += [s / c] * c
        out[r] = vals
    return np.clip(out, 0.0, 1.0)


def cum_to_probs(q: np.ndarray) -> np.ndarray:
    """비증가 누적 확률(n,4) → 다섯 점수 확률(n,5)."""
    q = np.asarray(q, float)
    n = q.shape[0]
    ext = np.hstack([np.ones((n, 1)), q, np.zeros((n, 1))])
    p = ext[:, :-1] - ext[:, 1:]
    return np.clip(p, 0.0, None)                          # PAVA 후에는 음수 없음(부동소수 −0 방지용)


def argmax_score(P: np.ndarray) -> np.ndarray:
    """두 모델 공통 예측 규칙: 확률 최대, 동점이면 더 음수 점수(np.argmax 첫 위치)."""
    return np.array([SC[i] for i in np.argmax(P, axis=1)])


def n_ties(P: np.ndarray, tol: float = 0.0) -> int:
    m = P.max(axis=1, keepdims=True)
    return int(((m - P) <= tol).sum(axis=1).__gt__(1).sum())


class CumulativeBinaryOrdinal:
    """BASE 와 같은 TF-IDF 변환기(이미 학습 겹에서 적합된 것) 위의 경계별 이진 로지스틱 4개."""

    def __init__(self, feat, lr_params: dict):
        self.feat = feat                                  # 학습 겹에서 적합된 ColumnTransformer(BASE 의 'feat' 단계, 재적합하지 않음)
        self.lr_params = dict(lr_params)
        self.clfs: dict[int, LogisticRegression] = {}

    def fit(self, X, y):
        y = np.asarray(y)
        Z = self.feat.transform(X)
        for k in CUTS:
            t = (y > k).astype(int)
            if len(set(t)) < 2:
                raise ValueError(f"경계 {k}: 학습 겹에 한쪽 클래스만 있음")
            self.clfs[k] = LogisticRegression(**self.lr_params).fit(Z, t)
            assert list(self.clfs[k].classes_) == [0, 1]
        return self

    def cum_raw(self, X) -> np.ndarray:
        Z = self.feat.transform(X)
        return np.column_stack([self.clfs[k].predict_proba(Z)[:, 1] for k in CUTS])

    def predict_proba(self, X) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """반환: (점수 확률 n×5, 보정 전 누적 n×4, 보정 후 누적 n×4)."""
        raw = self.cum_raw(X)
        q = pava_nonincreasing(raw)
        return cum_to_probs(q), raw, q

    def predict(self, X) -> np.ndarray:
        return argmax_score(self.predict_proba(X)[0])

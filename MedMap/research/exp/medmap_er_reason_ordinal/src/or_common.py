"""medmap_er_reason_ordinal 공통 (EXP-MAI-008). 기존 EXP-MAI-005~007 코드는 읽기 전용 import 만 한다(수정 없음).

- 기준 모델(BASE) = EXP-MAI-006 의 D 를 bl1_models.make_model(["candidate", "evidence"]) 그대로 재학습.
- 데이터 적재·평가 행 연결·환자 겹 = bl1_models.load / with_folds(salt EXP-MAI-005) 그대로.
- 공개 산출물 = 집계(가림). 행 단위·모델 파일·가리지 않은 결과는 OR_SEALED(권한 700).
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np

OR = Path(__file__).resolve().parents[1]
EXP = OR.parent
for d in (EXP / "medmap_er_reason_baselines" / "src", EXP / "medmap_er_reason_pilot" / "src", EXP / "medmap_er_reason_error_audit" / "src"):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import bl1_models as BL  # noqa: E402
from bl_common import EV  # noqa: E402
from er_common import SEALED, dump, mask_dist, mask_small, norm, small  # noqa: E402,F401

OUT = OR / "outputs"
OR_SEALED = SEALED.parent / "medmap_er_reason_ordinal_sealed"
BL_SEALED_RUN = SEALED.parent / "medmap_er_reason_baselines_sealed" / "s1_20261112_01"   # EXP-MAI-006 봉인 예측(읽기 전용)
PRE_RUN = "20261112_01"                                                                     # EXP-MAI-006 사전 감사 RUN_ID
BL_PUBLIC = EXP / "medmap_er_reason_baselines" / "outputs" / "s1_20261112_01" / "s1_models_public_v2.json"   # 006 공개 집계(A·B MAE 인용, 읽기 전용)
N_ROWS = 782                                                                                # 연결된 평가 행(사전 감사와 일치 assert)
SC = (-2, -1, 0, 1, 2)
SEED, NBOOT, NREP = 20261112, 2000, 10
REP_SALT = "EXP-MAI-006-rep{}"                                                              # EXP-MAI-006 분할 반복과 같은 salt


def sign(v) -> int:
    return int(v > 0) - int(v < 0)


def err_type(y: int, p: int) -> str:
    """EXP-MAI-007 과 같은 상호 배타 오류 분류(우선순위: 정답 → 방향 반대 → 변화 없음 혼동 → 강도)."""
    if y == p:
        return "정답"
    if sign(y) * sign(p) == -1:
        return "방향 반대"
    if y == 0 or p == 0:
        return "변화 없음 혼동"
    return "강도"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def small_or(k, n, nd=2):
    """분자 또는 보수가 1~9 면 비율 가림. 0.01 단위."""
    if n == 0:
        return None
    return "<10건" if small(k, n) else round(k / n, nd)


class PairedBoot:
    """환자 단위 짝지은 군집 부트스트랩. 재표본 순서는 er3_eval.paired_cluster_bootstrap 과 동일
    (default_rng(seed) 에서 매 반복 rng.choice(환자 수, 환자 수)) → 같은 재표본을 모든 지표·두 모델이 공유.
    모든 지표는 '행 합 / 행 합' 비율로 계산한다. 분모가 0 인 반복이 5% 를 넘으면 구간 미보고."""

    def __init__(self, patients, n_boot=NBOOT, seed=SEED):
        pats = sorted(set(patients))
        idx = {p: i for i, p in enumerate(pats)}
        self.g = np.array([idx[p] for p in patients])
        rng = np.random.default_rng(seed)
        self.W = np.stack([np.bincount(rng.choice(len(pats), len(pats)), minlength=len(pats)) for _ in range(n_boot)]).astype(float)

    def _sum(self, v):
        return self.W @ np.bincount(self.g, weights=np.asarray(v, float), minlength=self.W.shape[1])

    def ratio(self, num, den):
        a, b = self._sum(num), self._sum(den)
        ok = b > 0
        if ok.mean() < 0.95:
            return {"ci95": None, "n_valid": int(ok.sum())}
        r = a[ok] / b[ok]
        return {"ci95": [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))], "n_valid": int(ok.sum())}

    def diff(self, num1, den1, num2, den2):
        """(num1/den1) − (num2/den2) 의 구간과 점 추정."""
        a1, b1, a2, b2 = self._sum(num1), self._sum(den1), self._sum(num2), self._sum(den2)
        ok = (b1 > 0) & (b2 > 0)
        s1, s2 = float(np.sum(den1)), float(np.sum(den2))
        point = float(np.sum(num1)) / s1 - float(np.sum(num2)) / s2 if s1 > 0 and s2 > 0 else None
        if ok.mean() < 0.95:
            return {"diff": point, "ci95": None, "n_valid": int(ok.sum())}
        r = a1[ok] / b1[ok] - a2[ok] / b2[ok]
        return {"diff": point, "ci95": [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))], "n_valid": int(ok.sum())}

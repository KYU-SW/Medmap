"""medmap_er_reason_error_audit 공통. 기존 코드는 읽기 전용 import 만. (EXP-MAI-007, 1차 심사 반영본)

텍스트 특징 정의는 환자 자료 집계 전에 고정한다(EXP-MAI-007). 작성자는 EXP-MAI-006 결과를 이미 봤으므로 '사전 설계'가 아니라 '결과 집계 전 고정'이다.
기존 MedMap 문장 분석기(hybrid2_p2.parser)의 정규식은 그대로 재사용하고, 그 밖의 특징은 아래 목록으로만 탐지한다.
문장 전체에서 '표현이 들어 있는가'만 본다(언급 범위·의학적 의미 분류 아님, 사람 검토 없음 — 오탐·누락 가능).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

EA = Path(__file__).resolve().parents[1]
EXP = EA.parent
for d in (EXP / "medmap_er_reason_baselines" / "src", EXP / "medmap_er_reason_pilot" / "src", EXP / "hybrid_reassessment_v2", EXP / "hybrid_reassessment_v4",
          EXP / "hybrid_reassessment_v5_1"):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

from er_common import SEALED, dump, mask_dist, mask_small, norm, small  # noqa: E402,F401
from hybrid2_p2 import parser as PS  # noqa: E402

OUT = EA / "outputs"
EA_SEALED = SEALED.parent / "medmap_er_reason_error_audit_sealed"
BL_SEALED_RUN = SEALED.parent / "medmap_er_reason_baselines_sealed" / "s1_20261112_01"
BL_PUBLIC = EXP / "medmap_er_reason_baselines" / "outputs" / "s1_20261112_01" / "s1_models.json"
SC = (-2, -1, 0, 1, 2)
SEED, NBOOT = 20261112, 2000

R_UNIT = re.compile(r"\d\s*(?:%|°|(?:mg|mcg|µg|ug|ng|pg|mmol|meq|iu|mm|cm|bpm|mmhg|kg|ml|dl|l/min|k/ul|/ul|/min|degrees?)\b)|\d\s*/\s*\d+\s*mmhg", re.I)
R_CHANGE = re.compile(r"\b(?:increas(?:e|ed|es|ing)|decreas(?:e|ed|es|ing)|elevated|rising|rose|worsen(?:ed|ing|s)?|improv(?:ed|ing|es)|dropp(?:ed|ing)|declin(?:ed|ing)|"
                      r"trend(?:ed|ing)? (?:up|down)|went (?:up|down)|(?:higher|lower) than)\b", re.I)
FEATURES = {
    "부정 표현 포함 문장(기존 정규식 R_NEG_PRE·R_NEG_POST)": lambda t: bool(PS.R_NEG_PRE.search(t) or PS.R_NEG_POST.search(t)),
    "불확실·점수·기준 표현 포함 문장(기존 정규식 R_UNC)": lambda t: bool(PS.R_UNC.search(t)),
    "과거·만성 표현 포함 문장(기존 정규식 R_HIST)": lambda t: bool(PS.R_HIST.search(t)),
    "대기·주문 표현 포함 문장(기존 정규식 R_PEND·R_ORDER)": lambda t: bool(PS.R_PEND.search(t) or PS.R_ORDER.search(t)),
    "현재 상태 표현 포함 문장": lambda t: bool(re.search(r"\b(currently|ongoing|on arrival|at present|presents? with|presenting with|in the ed)\b", t, re.I)),
    "숫자 포함 문장": lambda t: bool(re.search(r"\d", t)),
    "숫자+단위 포함 문장": lambda t: bool(R_UNIT.search(t)),
    "증감 동사 포함 문장": lambda t: bool(R_CHANGE.search(t)),
    "심각도 형용사 포함 문장": lambda t: bool(re.search(r"\b(mild(?:ly)?|moderate(?:ly)?|severe(?:ly)?|marked(?:ly)?|massive|minimal|slight(?:ly)?|extensive|profound)\b", t, re.I)),
    "검사 결과 서술 포함 문장": lambda t: bool(re.search(r"\b(normal|abnormal|unremarkable|positive|negative|within normal limits|wnl|showed|reveal(?:s|ed)?|demonstrat(?:es|ed)|consistent with|notable for)\b", t, re.I)),
}


def words(t: str) -> int:
    return len(re.findall(r"\w+", t or ""))


def small_or(k, n, nd=2):
    """분자 또는 보수가 1~9 면 비율 가림. 0.01 단위."""
    if n == 0:
        return None
    return "<10건" if small(k, n) else round(k / n, nd)


def sign(v):
    return int(v > 0) - int(v < 0)                                             # numpy 정수에서도 동작(불리언 뺄셈 금지)


def err_type(y: int, p: int) -> str:
    """상호 배타 오류 분류(우선순위: 정답 → 방향 반대 → 변화 없음 혼동 → 강도)."""
    if y == p:
        return "정답"
    if sign(y) * sign(p) == -1:
        return "방향 반대"
    if y == 0 or p == 0:
        return "변화 없음 혼동"
    return "강도"


class ClusterBoot:
    """환자 단위 군집 부트스트랩(같은 재표본 가중치를 모든 지표가 공유). 행 단위 재표집 아님."""

    def __init__(self, patients, n_boot=NBOOT, seed=SEED):
        pats = sorted(set(patients))
        idx = {p: i for i, p in enumerate(pats)}
        self.g = np.array([idx[p] for p in patients])
        rng = np.random.default_rng(seed)
        self.W = np.stack([np.bincount(rng.integers(0, len(pats), len(pats)), minlength=len(pats)) for _ in range(n_boot)]).astype(float)

    def _sum(self, v):
        return self.W @ np.bincount(self.g, weights=np.asarray(v, float), minlength=self.W.shape[1])

    def ratio(self, num, den):
        """sum(num)/sum(den) 의 95% 구간. den 이 0 인 반복은 제외, 유효 반복 95% 미만이면 None."""
        a, b = self._sum(num), self._sum(den)
        ok = b > 0
        if ok.mean() < 0.95:
            return None
        r = a[ok] / b[ok]
        return [round(float(np.percentile(r, 2.5)), 2), round(float(np.percentile(r, 97.5)), 2)]

    def diff(self, num1, den1, num2, den2):
        a1, b1, a2, b2 = self._sum(num1), self._sum(den1), self._sum(num2), self._sum(den2)
        ok = (b1 > 0) & (b2 > 0)
        if ok.mean() < 0.95:
            return None
        r = a1[ok] / b1[ok] - a2[ok] / b2[ok]
        return [round(float(np.percentile(r, 2.5)), 2), round(float(np.percentile(r, 97.5)), 2)]

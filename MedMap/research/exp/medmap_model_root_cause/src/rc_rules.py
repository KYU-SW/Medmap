"""EXP-MAI-010 가설 판정 규칙(1차 심사 반영, 함수 분리·단위 테스트 대상). 판정: SUPPORTED / CONTRADICTED / INCONCLUSIVE / NOT_EVALUATED.
임계값은 관습적 값이며 이론적 근거가 없다. H6 의 0.10 과 H1 의 0.15 는 EXP-MAI-009 R1/R2 저장 확률(Δ≈0.15)을 본 뒤 정했다(사후).
'증가 쪽'은 사전 지정 언어적 참조 방향이며 ER-REASON 점수 정의나 임상 정답이 아니다.
"""
from __future__ import annotations

THR = {"H6_DELTA": 0.10, "H6_NULL": 0.05, "H1_WEAK": 0.05, "H1_STRONG": 0.15, "H3_HI": 0.80, "H3_LO": 0.50, "H2_POS": 0.10, "H4_MIN_N": 30}


def h7_implementation(checks: dict):
    """점검 항목이 모두 참이면 '점검한 항목에서 오류 없음'(CONTRADICTED), 하나라도 거짓이면 SUPPORTED."""
    bad = [k for k, v in checks.items() if v is not True]
    return ("CONTRADICTED", "점검한 항목에서 구현 오류 없음(오류 없음의 증명 아님)") if not bad else ("SUPPORTED", f"실패 항목: {bad}")


def h6_argmax_masking(argmax1, argmax2, d_inc: float, d_m2: float):
    """사후 기술(검정 아님): argmax 동일 + 증가 방향 합 ≥ +0.10 + P(−2) ≤ −0.10 → SUPPORTED; argmax 동일 + 두 변화 모두 |·|<0.05 → CONTRADICTED."""
    if argmax1 == argmax2 and d_inc >= THR["H6_DELTA"] and d_m2 <= -THR["H6_DELTA"]:
        return "SUPPORTED"
    if argmax1 == argmax2 and abs(d_inc) < THR["H6_NULL"] and abs(d_m2) < THR["H6_NULL"]:
        return "CONTRADICTED"
    return "INCONCLUSIVE"


def h5_prior_tilt(intercept_part: float, candidate_part: float, evidence_part: float, empty_argmax_same: bool):
    """R2 1위 대 2위 로짓 차 = 절편 + 후보 + 근거. 근거가 2위 쪽을 밀고(evid<0) 절편+후보가 그보다 크며 근거 없음 예측이 같으면 SUPPORTED.
    근거도 1위 쪽(evid≥0)이면 INCONCLUSIVE(근거도 1위 지지 — 사전 기울기 단독 원인 아님). 절편+후보 ≤0 이면 CONTRADICTED."""
    prior = intercept_part + candidate_part
    if prior <= 0:
        return "CONTRADICTED"
    if evidence_part >= 0:
        return "INCONCLUSIVE"
    return "SUPPORTED" if (prior > abs(evidence_part) and empty_argmax_same) else "INCONCLUSIVE"


def h3a_insensitivity(same_flags: list):
    """분모(사전 한정 문장) 중 근거 없음 입력과 같은 argmax 비율 ≥0.80 SUPPORTED, ≤0.50 CONTRADICTED."""
    if not same_flags:
        return "NOT_EVALUATED", None
    r = sum(same_flags) / len(same_flags)
    return ("SUPPORTED" if r >= THR["H3_HI"] else "CONTRADICTED" if r <= THR["H3_LO"] else "INCONCLUSIVE"), r


def h1_negation_response(neg_abs: list, ctrl_abs: list):
    """부정 편집의 |Δ(P증가−P감소)| 평균을 비부정 대조 편집과 비교(방향 기대 없음). 부정 평균 <0.05 이고 대조보다 작으면 SUPPORTED(부정 반응 약함),
    부정 평균 ≥0.15 이고 대조보다 크면 CONTRADICTED, 그 외 INCONCLUSIVE."""
    if not neg_abs or not ctrl_abs:
        return "NOT_EVALUATED"
    n, c = sum(neg_abs) / len(neg_abs), sum(ctrl_abs) / len(ctrl_abs)
    if n < THR["H1_WEAK"] and n < c:
        return "SUPPORTED"
    if n >= THR["H1_STRONG"] and n > c:
        return "CONTRADICTED"
    return "INCONCLUSIVE"


def h2_designated_expression(contrast_sum: float | None):
    """R2 에만 있고 R1 에 없는 비질병명 특징(지정 표현 구성)의 증가−감소 로짓 대비 기여 합. ≤0 SUPPORTED(참조 방향으로 작동 안 함), >0.10 CONTRADICTED."""
    if contrast_sum is None:
        return "NOT_EVALUATED"
    return "SUPPORTED" if contrast_sum <= 0 else "CONTRADICTED" if contrast_sum > THR["H2_POS"] else "INCONCLUSIVE"


def h4_vocab_shift(oov1, oov2, p90_1, p90_2, med1, med2, n1=None, n2=None):
    """R1·R2 각각 길이 맞춘 ER-REASON 기준선 대비: 둘 다 90백분위 초과 SUPPORTED, 둘 다 중앙값 이하 CONTRADICTED('어휘 포함률이 분포 범위 안'까지만).
    길이 맞춘 기준선 행이 H4_MIN_N 미만이면 NOT_EVALUATED(2차 심사 반영)."""
    if None in (oov1, oov2, p90_1, p90_2, med1, med2):
        return "NOT_EVALUATED"
    if n1 is not None and n2 is not None and min(n1, n2) < THR["H4_MIN_N"]:
        return "NOT_EVALUATED"
    if oov1 > p90_1 and oov2 > p90_2:
        return "SUPPORTED"
    if oov1 <= med1 and oov2 <= med2:
        return "CONTRADICTED"
    return "INCONCLUSIVE"

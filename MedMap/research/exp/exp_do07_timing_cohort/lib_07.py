"""EXP-DO-07 단계 2 공용 함수(데이터 접근 없음).

egfr_ckd_epi_2021: Inker 외 NEJM 2021;385:1737 / NKF 'CKD-EPI Creatinine Equation (2021)' 계수.
  eGFR = 142 × min(Scr/κ,1)^α × max(Scr/κ,1)^−1.200 × 0.9938^Age × 1.012(여성). κ 0.7(여)/0.9(남), α −0.241(여)/−0.302(남). Scr mg/dL.
  적용 조건(아니면 None + 사유): 성인(≥18), 성별 F/M(MIMIC patients.gender — 행정 성별), 단위 mg/dL 문자열, 양수 값, 나이 상한 비식별(anchor_age 91 = 89 초과 묶음) 제외.
  계산값은 원 검사가 아니다(provenance 로 원 크레아티닌 사건에 연결). 급성 신손상 등 비안정 상태 여부는 판정하지 않음 → 'STEADY_STATE_NOT_ASSESSED' 표시.
geneva_range: 개정 Geneva(Le Gal 2006) — 심박수는 한 변수(<75:0, 75–94:3, ≥95:5). 미확인이면 [0,5]. 다른 항목 미확인 = [0, 배점].
wells_range: Wells(2000) 7항목, 미확인 = [0, 배점]. 범주는 범위 전체가 한 범주일 때만.
"""
from __future__ import annotations


def egfr_ckd_epi_2021(scr, unit, age, sex, age_capped=False):
    if scr is None or unit is None:
        return None, "INPUT_MISSING"
    if unit.strip() != "mg/dL":
        return None, f"UNIT_NOT_MGDL:{unit}"
    if age is None:
        return None, "AGE_UNKNOWN"
    if age_capped:
        return None, "AGE_DEIDENTIFIED_CAP"
    if age < 18:
        return None, "NOT_ADULT"
    if sex not in ("F", "M"):
        return None, "SEX_UNKNOWN"
    if scr <= 0:
        return None, "INVALID_VALUE"
    k, a = (0.7, -0.241) if sex == "F" else (0.9, -0.302)
    r = scr / k
    v = 142 * (min(r, 1) ** a) * (max(r, 1) ** -1.200) * (0.9938 ** age) * (1.012 if sex == "F" else 1.0)
    return v, "OK_STEADY_STATE_NOT_ASSESSED"


GENEVA = {"AGE_GT_65": 1, "PRIOR_VTE": 3, "SURGERY_FRACTURE_1MO": 2, "ACTIVE_CANCER": 2, "UNILAT_LIMB_PAIN": 3, "HEMOPTYSIS": 2, "PALPATION_EDEMA": 4}
WELLS = {"PRIOR_VTE": 1.5, "HR_GT_100": 1.5, "SURGERY_IMMOB": 1.5, "HEMOPTYSIS": 1, "ACTIVE_CANCER": 1, "DVT_SIGNS": 3, "PE_MOST_LIKELY": 3}


def _rng(st, table, alias=None):
    alias = alias or {}
    lo = sum(p for k, p in table.items() if st.get(alias.get(k, k)) == "PRESENT")
    hi = lo + sum(p for k, p in table.items() if st.get(alias.get(k, k), "UNKNOWN") == "UNKNOWN")
    return lo, hi


def geneva_range(st, hr):
    """hr: 숫자(분당) 또는 None(미확인). 심박수 구간은 상호 배타 — 한 번만 더한다."""
    lo, hi = _rng(st, GENEVA, {"SURGERY_FRACTURE_1MO": "SURGERY_IMMOB", "PALPATION_EDEMA": "DVT_SIGNS"})
    if hr is None:
        hi += 5
    else:
        p = 5 if hr >= 95 else 3 if hr >= 75 else 0
        lo, hi = lo + p, hi + p
    cat = "LOW" if hi <= 3 else "HIGH" if lo >= 11 else "INTERMEDIATE" if (lo >= 4 and hi <= 10) else "UNDETERMINED"
    return (lo, hi), cat


def wells_range(st, hr):
    s = dict(st)
    s["HR_GT_100"] = "UNKNOWN" if hr is None else ("PRESENT" if hr > 100 else "ABSENT")
    lo, hi = _rng(s, WELLS)
    cat = "UNLIKELY" if hi <= 4 else "LIKELY" if lo > 4 else "UNDETERMINED"
    return (lo, hi), cat

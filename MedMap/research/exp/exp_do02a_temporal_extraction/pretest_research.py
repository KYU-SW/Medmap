"""검사 전 확률 '연구 계산값'(추출과 분리). 문서에 기록된 점수가 아니며 임상 판단·M3 입력이 아니다.

- 출처: Revised Geneva(원형) 항목·점수 — Le Gal G et al. Ann Intern Med 2006;144:165-171 (PMID 16461960),
  01B knowledge/KNOWLEDGE_AUDIT.md 항목 11 의 [초록] 확인 기록을 그대로 옮김. 새 점수·임계값을 만들지 않는다.
- 변수가 하나라도 모르면(None) 점수 하나를 내지 않고 가능한 범위 [최소, 최대] 와 COMPUTABLE=False 를 낸다.
- 'Wells' 는 '다른 진단보다 PE 가능성이 높음'(임상의 판단) 항목이 있어 기록 없이 재계산할 수 없다 → 구현하지 않음(NOT_COMPUTABLE).
- 결과는 permitted_use=REFERENCE_ONLY, origin=RESEARCH_DERIVED 로만 표시한다.
"""
from __future__ import annotations

SOURCE = "Le Gal 2006 (PMID 16461960) via 01B KNOWLEDGE_AUDIT item 11 [abstract]"
# 항목 → 점수(이진 항목). 심박수는 별도 구간.
GENEVA_BINARY = {
    "age_over_65": 1,
    "previous_dvt_or_pe": 3,
    "surgery_or_fracture_within_1_month": 2,
    "active_malignancy": 2,
    "unilateral_lower_limb_pain": 3,
    "hemoptysis": 2,
    "pain_on_deep_vein_palpation_and_unilateral_edema": 4,
}
GENEVA_CATEGORIES = ((0, 3, "LOW"), (4, 10, "INTERMEDIATE"), (11, 99, "HIGH"))


def _hr_points(hr: float | None) -> tuple[int, int]:
    if hr is None:
        return 0, 5
    if hr >= 95:
        return 5, 5
    if hr >= 75:
        return 3, 3
    return 0, 0


def revised_geneva_research(components: dict, heart_rate: float | None) -> dict:
    """components: 항목 → True/False/None(모름). 모르는 키가 있으면 거부."""
    unknown_keys = set(components) - set(GENEVA_BINARY)
    if unknown_keys:
        raise KeyError(f"unknown Geneva components: {sorted(unknown_keys)}")
    lo, hi = _hr_points(heart_rate)
    missing = [] if heart_rate is not None else ["heart_rate"]
    for k, pts in GENEVA_BINARY.items():
        v = components.get(k)
        if v is None:
            missing.append(k)
            hi += pts
        elif v:
            lo += pts
            hi += pts
    computable = not missing

    def cat(x):
        return next(c for a, b, c in GENEVA_CATEGORIES if a <= x <= b)
    return {"origin": "RESEARCH_DERIVED", "permitted_use": "REFERENCE_ONLY", "source": SOURCE,
            "computable": computable, "score": lo if computable else None, "range": (lo, hi),
            "category": cat(lo) if computable else None,
            "category_range": (cat(lo), cat(hi)), "missing": sorted(missing)}


def wells_research(*_a, **_k) -> dict:
    return {"origin": "RESEARCH_DERIVED", "computable": False,
            "reason": "Wells includes clinician judgment item ('PE most likely / alternative less likely') — "
                      "cannot be recomputed from extracted findings"}

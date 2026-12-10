"""BASE-07B 결함 수정 ① — CKD '개별 기준 미충족'과 '질환 전체 판단 보류' 분리(보고 층, 엔진 engine_b03 무수정 — 기존 라벨은 그대로 함께 출력).

근거: KDIGO CKD 2024 정의 — 신장 구조·기능 이상 >3개월: GFR <60 또는 신장 손상 표지 ≥1(알부민뇨 ACR ≥30 mg/g, 요침사 이상, 세뇨관 장애,
조직 이상, 영상 이상, 신장 이식 병력). 따라서 eGFR ≥60 하나로는 GFR 기준만 관측 미충족이고 질환 전체는 배제되지 않는다.

기준별 상태: MET / OBSERVED_NOT_MET / INSUFFICIENT / NOT_ASSESSED(입력 범위 밖)
- GFR 기준(eGFR <60 ≥3개월): 지속 literal PRESENT → MET · 최신 eGFR(해석 가능·최신 크레아티닌 반영) ≥60 → OBSERVED_NOT_MET · 그 밖 INSUFFICIENT
- 알부민뇨 기준(ACR ≥30 ≥3개월): 지속 literal PRESENT → MET · 최신 ACR A1 → OBSERVED_NOT_MET · 그 밖 INSUFFICIENT
- 기타 손상 표지(요침사·세뇨관·조직·영상·이식): 입력 계약에 없음 → NOT_ASSESSED
전체: 엔진 CHRONICITY_CRITERIA_MET → MET / ABNORMAL_MARKER... → ABNORMAL_UNPROVEN / GFR·알부민뇨 모두 OBSERVED_NOT_MET → OBSERVED_NOT_MET_OTHER_MARKERS_NOT_ASSESSED
/ 하나만 OBSERVED_NOT_MET → OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN / 그 밖 UNDETERMINED. 어느 경우도 '배제'라 부르지 않는다."""
from __future__ import annotations

OVERALL_ORDER = ("MET", "ABNORMAL_UNPROVEN", "OBSERVED_NOT_MET_OTHER_MARKERS_NOT_ASSESSED", "OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN", "UNDETERMINED")


def _conflict_all_ge60(x) -> bool:
    """interp literal why = 'SAME_TIME_CATEGORY_CONFLICT:['G1', 'G2']' 형식(renal_interp.select_egfr)."""
    if not x or x[0] != "UNCERTAIN" or not str(x[1]).startswith("SAME_TIME_CATEGORY_CONFLICT:"):
        return False
    cats = {c.strip(" '[]") for c in str(x[1]).split(":", 1)[1].split(",")}
    return bool(cats) and cats <= {"G1", "G2"}


def criteria_status(ckd: dict, interp: dict) -> dict:
    """ckd = assessment['diseases']['MM:CKD'], interp = assessment['interp_literals'] ({lit: (status, why)})."""
    ca = ckd["criteria_applied"]
    lit = lambda k: (interp.get(k) or (None, None))[0]  # noqa: E731
    if ca["egfr_persistent_lt_60_ge_3mo"]["status"] == "PRESENT":
        gfr = "MET"
    elif lit("egfr_latest_lt_60") == "ABSENT":
        gfr = "OBSERVED_NOT_MET"
    elif _conflict_all_ge60(interp.get("egfr_latest_lt_60")):
        gfr = "OBSERVED_NOT_MET"                       # 같은 시각 값 충돌이지만 후보 범주가 모두 G1·G2(≥60) — 60 판단에는 충돌 아님
    else:
        gfr = "INSUFFICIENT"
    if ca["acr_ge_30_mg_g_persistent_ge_3mo"]["status"] == "PRESENT":
        alb = "MET"
    elif lit("acr_cat_A1") == "PRESENT":
        alb = "OBSERVED_NOT_MET"
    else:
        alb = "INSUFFICIENT"
    return {"gfr_lt_60_ge_3mo": gfr, "albuminuria_ge_30_ge_3mo": alb, "other_damage_markers": "NOT_ASSESSED",
            "prior_ckd_record": ca["dx_ckd"]["status"]}


def overall(engine_label: str, crit: dict) -> str:
    if engine_label == "CHRONICITY_CRITERIA_MET":
        return "MET"
    if engine_label.startswith("ABNORMAL"):
        return "ABNORMAL_UNPROVEN"
    g, a = crit["gfr_lt_60_ge_3mo"], crit["albuminuria_ge_30_ge_3mo"]
    if g == "OBSERVED_NOT_MET" and a == "OBSERVED_NOT_MET":
        return "OBSERVED_NOT_MET_OTHER_MARKERS_NOT_ASSESSED"
    if "OBSERVED_NOT_MET" in (g, a):
        return "OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN"
    return "UNDETERMINED"


def assess(assessment: dict) -> dict:
    ckd = assessment["diseases"]["MM:CKD"]
    crit = criteria_status(ckd, assessment.get("interp_literals") or {})
    return {"engine_label_unchanged": ckd["assessment"], "criteria": crit, "overall": overall(ckd["assessment"], crit)}

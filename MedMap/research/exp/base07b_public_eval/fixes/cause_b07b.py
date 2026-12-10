"""BASE-07B 결함 수정 ⑥ — BASE-07A 불일치 원인 분류(subject_b07a.cause) 누락 보완. 원본 함수는 보존(BASE-07A 결과 재해석 금지).

BASE-07A 결함(코드 확인):
 (a) PREREG_B07A §5 원인 12종 중 5종만 구현(결과 대기·μmol·같은 시각·오래된 기저치·예외) → 나머지가 '설명 안 됨'으로 과대.
 (b) features() 가 umol_present 를 항상 False 로 넣음(subject_b07a.py:62) → 'μmol 환산' 원인은 배정 불가.
v2: 사전 등록 순서 그대로 12종. 입력 = 원 검사 행(채취·저장·값·단위) + 비교 상대가 쓴 기저치·지표 값(호출자가 넘김) + 인구학 정보. 확률·점수 없음.
"""
from __future__ import annotations

ORDER = ("RESULT_PENDING_AT_T", "UMOL_CONVERSION", "UNIT_UNKNOWN_OR_UNINTERPRETABLE", "SAME_TIME_CONFLICT", "OLDER_BASELINE_ONLY",
         "BASELINE_METHOD_DIFFERENCE", "INDEX_MEASUREMENT_DIFFERENCE", "TIME_BASIS_DIFFERENCE(storetime 미사용)", "EGFR_NOT_CALCULABLE",
         "REPORTED_EGFR_USED", "ENGINE_EXCEPTION", "UNEXPLAINED")
MGDL = ("mg/dL", "mg/dl")
UMOL = ("umol/L", "µmol/L", "μmol/L")
EPS = 1e-9


def features_v2(scr_rows, T, arrival, demo, egfr_rows=()):
    """scr_rows = [(charttime, storetime, value_num_or_None, unit_str)] 원 행(환산 전). egfr_rows = 보고 eGFR 원 행 [(charttime, storetime, value_raw, unit)]."""
    from datetime import timedelta
    vis = [r for r in scr_rows if r[0] is not None and r[0] <= T]
    avail = [r for r in vis if r[1] is not None and r[1] <= T]
    unit = lambda r: (r[3] or "").strip()  # noqa: E731
    good = [r for r in avail if r[2] is not None and r[2] > 0 and unit(r) in MGDL + UMOL]
    by = {}
    for r in good:
        v = r[2] if unit(r) in MGDL else r[2] / 88.4
        by.setdefault(r[0], set()).add(round(v, 4))
    prior = [r for r in good if r[0] < arrival]
    return {
        "pending_scr": any(r[1] is None or r[1] > T for r in vis),
        "umol_present": any(unit(r) in UMOL for r in good),
        "unit_unknown": any(r[2] is not None and unit(r) not in MGDL + UMOL for r in avail) or any(r[2] is None for r in avail),
        "same_time_conflict": any(len(v) > 1 for v in by.values()),
        "older_baseline_only": (not any(arrival - r[0] <= timedelta(days=7) for r in prior)) and any(arrival - r[0] <= timedelta(days=180) for r in prior),
        "storetime_issue": any(r[1] is None or r[1] > T for r in vis),
        "egfr_not_calculable": demo.get("age") is None or bool(demo.get("capped")) or (demo.get("age") or 0) < 18 or demo.get("sex") not in ("F", "M"),
        "reported_egfr_present": any(r[0] is not None and r[0] <= T for r in egfr_rows),
    }


def cause_v2(feat, *, a_baseline=None, other_baseline=None, a_index=None, other_index=None, comparator="", outcome="AKI", other_status=None):
    """첫 해당 원인 하나(사전 등록 순서). comparator: 'E_MIMIC' 이면 storetime 미사용 원인 적용. outcome: 'AKI'|'CKD'."""
    if feat["pending_scr"]:
        return ORDER[0]
    if feat["umol_present"]:
        return ORDER[1]
    if feat["unit_unknown"]:
        return ORDER[2]
    if feat["same_time_conflict"]:
        return ORDER[3]
    if outcome == "AKI" and feat["older_baseline_only"]:
        return ORDER[4]
    if outcome == "AKI" and a_baseline is not None and other_baseline is not None and abs(a_baseline - other_baseline) > EPS:
        return ORDER[5]
    if outcome == "AKI" and a_index is not None and other_index is not None and abs(a_index - other_index) > EPS:
        return ORDER[6]
    if comparator == "E_MIMIC" and feat["storetime_issue"]:
        return ORDER[7]
    if outcome == "CKD" and feat["egfr_not_calculable"]:
        return ORDER[8]
    if outcome == "CKD" and feat["reported_egfr_present"]:
        return ORDER[9]
    if other_status == "ERROR":
        return ORDER[10]
    return ORDER[11]

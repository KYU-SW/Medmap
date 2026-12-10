"""BASE-07B 결함 수정 ③ — 보고 eGFR 세부 분류가 빠짐없이 나뉘지 않음(avail_core_b05.py:89, v3 동결 파일 무수정).

BASE-07A 공개 집계: RECORD_IN_FRAME 109,247 인데 NUMERIC_INTERPRETABLE·LOWER_BOUND_ONLY·UNIT_MISSING 모두 0 — 상태 RESULTED·ABOVE_DETECTION(단위 있음)·
UNIT_UNKNOWN 만 세고 그 밖 상태(값 공란 NO_VALUE 등)는 어느 칸에도 안 들어감. 68회차 확정 사실(eGFR 기록 값 공란)과 맞는 가설 — 실제 분포는 봉인 자료라 확인 필요.
v4: 기록마다 정확히 한 범주(합계 = 기록 수 불변식 검사). 단위 없는 eGFR 은 계속 해석하지 않는다(정책 기본 꺼짐 유지) — 분류만 드러낸다.
"""
from __future__ import annotations

CATS = ("NUMERIC_WITH_UNIT", "ABOVE_DETECTION_WITH_UNIT", "ABOVE_DETECTION_NO_UNIT", "NUMERIC_NO_UNIT", "NO_VALUE", "OTHER_STATUS")


def classify(rec: dict) -> str:
    """rec = avail 레코드 dict(status, D(=단위 확인), unit_std, value). 정확히 한 범주."""
    st, unit_ok = rec.get("status"), bool(rec.get("D") or rec.get("unit_std"))
    if st == "RESULTED":
        return "NUMERIC_WITH_UNIT" if unit_ok else "NUMERIC_NO_UNIT"
    if st == "ABOVE_DETECTION":
        return "ABOVE_DETECTION_WITH_UNIT" if unit_ok else "ABOVE_DETECTION_NO_UNIT"
    if st == "UNIT_UNKNOWN":
        return "NUMERIC_NO_UNIT"
    if st in ("NO_VALUE", "EMPTY", "MISSING_VALUE") or rec.get("value") in (None, ""):
        return "NO_VALUE"
    return "OTHER_STATUS"


def breakdown(records: list) -> dict:
    out = {c: 0 for c in CATS}
    other = {}
    for r in records:
        c = classify(r)
        out[c] += 1
        if c == "OTHER_STATUS":
            other[str(r.get("status"))] = other.get(str(r.get("status")), 0) + 1
    if sum(out.values()) != len(records):
        raise AssertionError("eGFR 분류 합계 ≠ 기록 수")
    out["_n_records"] = len(records)
    out["_other_status_names"] = other
    return out

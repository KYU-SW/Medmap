"""BASE-07B MedMap 어댑터 — pyAKI 시간 단위 입력 → 기존 MedMap 사례 형식(cases_b05: LAB·UO·WT·FLAG) → runner_b06(K_B06). 새 엔진 없음.

변환 규칙(정답 열람 전 고정, PREREG_B07B.md §4):
- 시각: 기준 T0 = 2150-01-01 00:00 UTC + hour_index 시간(원 날짜는 임의 이동값이라 쓰지 않음).
- 크레아티닌: 값이 바뀐 시점(첫 행 포함)만 LAB(LOINC 2160-0, mg/dL). 채취 = 가용 = 해당 시각(원 자료에 가용 시각 없음 — 참조 판정과 같은 표 조건, 실시간 가용 평가 아님).
- 소변량: 값 있는 시간마다 UO 구간 [h−1, h] mL(결측 시간은 만들지 않음 — 대체 없음).
- 체중: 체류 첫 시각 WT(kg).
- 신대체요법: rrt_status=1 인 첫 시각 ≤ h 가 있으면 FLAG KRT_INITIATED PRESENT, 없으면 h 시각 ABSENT(원 자료 설명 '0 or NaN = no RRT').
- 나이·성별: 원 자료에 없음 → None(AKI 판정에 쓰지 않음).
- 가설: mode='detect' → 없음 / mode='review' → 모든 사례 같은 연구용 가설(급성 신손상) — 정답에서 유도하지 않음.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import b07bpaths  # noqa: F401

UTC = timezone.utc
T0 = datetime(2150, 1, 1, tzinfo=UTC)
EPS = 1e-9


def at(h):
    return T0 + timedelta(hours=h)


def build_case(rows, h, mode="detect"):
    rows = sorted([r for r in rows if r["hour"] <= h], key=lambda r: r["hour"])
    items, last = [], None
    for r in rows:
        v = r["creat"]
        if v is not None and (last is None or abs(v - last) > EPS):
            t = at(r["hour"])
            items.append({"kind": "LAB", "rid": f"c{r['hour']}", "code": "LOINC:2160-0", "value": float(v), "unit": "mg/dL", "collected_at": t,
                          "available_at": t, "ref": None, "method": None, "specimen_id": None, "corrects": None, "patient": None})
        if v is not None:
            last = v
        if r["urineoutput"] is not None:
            s = at(r["hour"] - 1)
            items.append({"kind": "UO", "rid": f"u{r['hour']}", "d": {"interval_start": s.isoformat(), "interval_end": at(r["hour"]).isoformat(),
                                                                       "volume_ml": float(r["urineoutput"])}})
    wt = next((r["weight"] for r in rows if r["weight"]), None)
    if wt:
        items.append({"kind": "WT", "rid": "wt", "d": {"measured_at": at(rows[0]["hour"]).isoformat(), "value": float(wt), "unit": "kg"}})
    rrt_h = next((r["hour"] for r in rows if r["rrt_status"] == 1), None)
    items.append({"kind": "FLAG", "rid": "krt", "flag": "KRT_INITIATED",
                  "d": {"at": at(rrt_h if rrt_h is not None else h).isoformat(), "status": "PRESENT" if rrt_h is not None else "ABSENT"}})
    wd = []
    if mode == "review":
        wd = [{"input_id": "R_AKI", "label": "급성 신손상", "entered_at": at(h) - timedelta(minutes=1), "action": "SET", "supersedes": None}]
    return {"title": "BASE-07B pyAKI 공개 자료", "wd": wd, "items": items, "demo": {"age": None, "sex": None},
            "hypothesis_origin": "RESEARCH_ASSIGNED(연구용 가설 — 정답 무관 고정)" if wd else "NONE(탐지 시험)"}


def _st(s):
    return {"PRESENT": True, "ABSENT": False}.get(s)


def criterion_stages(a):
    """MedMap AKI 출력 → pyAKI 기준 구분(abs·rel·uo·rrt) 병기. None = 판정 불가."""
    st = {k: v["status"] for k, v in a["criteria_applied"].items()}
    st.update(a["severity"]["per_criterion"])
    g = lambda k: _st(st.get(k))  # noqa: E731
    ab = 3 if g("aki_scr_ge_4_0") else 1 if g("aki_scr_rise_ge_0_3_48h") else 0 if g("aki_scr_rise_ge_0_3_48h") is False else None
    rel = 3 if g("aki_scr_stage_ge_3") else 2 if g("aki_scr_stage_ge_2") else 1 if g("aki_scr_ge_1_5x_baseline_7d") else (
        0 if g("aki_scr_ge_1_5x_baseline_7d") is False else None)
    uo = 3 if (g("aki_uo_lt_0_3_24h") or g("aki_uo_anuria_12h")) else 2 if g("aki_uo_lt_0_5_12h") else 1 if g("aki_uo_lt_0_5_6h") else (
        0 if g("aki_uo_lt_0_5_6h") is False else None)
    rrt = 3 if g("krt_initiated") else 0 if g("krt_initiated") is False else None
    lab = a["assessment"]
    if lab == "CRITERIA_MET":
        overall = a["severity"]["stage_at_least"] or 1
    elif lab.startswith("CRITERIA_NOT_MET_IN_OBSERVED_DATA"):
        overall = 0
    else:
        overall = None
    return {"abs": ab, "rel": rel, "uo": uo, "rrt": rrt, "stage": overall, "label": lab}


def run_hour(rows, h, mode="detect"):
    import runner_b06 as RN
    case = build_case(rows, h, mode)
    try:
        v, r = RN.run_case(case, at(h) + timedelta(minutes=1))
    except Exception as e:  # noqa: BLE001
        return {"error": type(e).__name__}
    if v.get("status") != "OK":
        return {"error": v.get("status")}
    out = criterion_stages(r["assessment"]["diseases"]["MM:AKI"])
    out["hyp_leaks"] = len(v.get("hypothesis_leaks") or [])
    out["safety_items"] = len(v["safety"]["items"])
    out["reviews"] = len(v["reviews"])
    return out

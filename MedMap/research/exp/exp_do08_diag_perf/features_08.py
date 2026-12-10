"""EXP-DO-08 입력 특징(PREREG_08 §5). 데이터 접근 없음 — 조립된 사례(case3 행 + v3 extra 사건)와 메타에서 판단 시점 T 까지 이용 가능한 것만.

가용 규칙: 행 = available_at ≤ T(ED 분류 = 도착 시각). 검사 사건 = available_at(storetime) ≤ T. 결측은 NaN + 상태 열(정상·음성으로 넣지 않음).
금지 입력(참조 라벨·판독·CT 주문·처분·입원 여부)은 메타에서 받지 않는다 — FORBIDDEN_META 키가 들어오면 예외.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

FORBIDDEN_META = {"status", "label", "ref", "t1", "ctpa_location", "first_ct", "hadm", "outtime", "end", "type_of_pe", "disposition", "admitted"}
CC = ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_COUGH", "CC_LEG_PAIN_OR_SWELLING")
VITALS = ("HR", "RR", "SPO2", "SBP", "TEMP")
HX = ("HX_VTE", "HX_MALIGNANCY", "HX_AF")
CHRONIC = ("COPD", "HF", "ASTHMA", "CKD")
# 검사 열(사건 개념 → 열 이름). D-dimer 는 단위 문자열별로 나눈다(환산·통합 안 함). 트로포닌은 개념별.
LAB_COLS = ("DDIMER_NGML", "DDIMER_NGML_FEU", "DDIMER_OTHER_UNIT", "NTPROBNP", "BNP", "TROPONIN_T", "TROPONIN_I", "TROPONIN_T_HS", "TROPONIN_I_HS",
            "TROPONIN_UNSPECIFIED", "CREATININE", "CRP", "SAO2")
LAB_STATES = ("NOT_CHARTED_BY_T", "CHARTED_NOT_STORED_BY_T", "STORED_NO_VALUE", "STORED_VALUE")
GROUPS = {"F0": [], "F1": [], "F2": [], "F3": [], "F4": [], "F5": [], "MISSING": []}


def _t(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    d = datetime.fromisoformat(str(v).replace(" ", "T"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _f(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def lab_col(e) -> str | None:
    c = e.concept
    if not c.startswith("RAW:"):
        return None
    c = c[4:]
    if c == "DDIMER":
        u = (e.unit or "").strip()
        return "DDIMER_NGML" if u == "ng/mL" else "DDIMER_NGML_FEU" if u == "ng/mL FEU" else "DDIMER_OTHER_UNIT"
    if c in ("TROPONIN_T", "TROPONIN_I", "TROPONIN_T_HS", "TROPONIN_I_HS", "TROPONIN_UNSPECIFIED", "NTPROBNP", "BNP", "CREATININE", "CRP", "SAO2"):
        return c
    return None


def feature_names() -> dict:
    g = {"F0": ["age", "age_missing", "sex_f", "sex_missing"],
         "F1": [f"chronic_{n}" for n in CHRONIC] + [f"hx_{h}" for h in HX] + ["n_prior_encounters", "history_insufficient"],
         "F2": [c.lower() for c in CC],
         "F3": [f"v_{v}_last" for v in VITALS] + ["v_DBP_last"] + [f"v_{v}_n" for v in VITALS],
         "F4": [f"lab_{c}" for c in LAB_COLS],
         "F5": ["egfr_ckdepi2021", "shock_index"],
         "MISSING": [f"v_{v}_missing" for v in VITALS + ("DBP",)] + [f"labst_{c}_{s}" for c in LAB_COLS for s in LAB_STATES[:3]] + ["egfr_missing", "shock_index_missing"]}
    return g


def features_at(case3, extra, meta: dict, T, egfr_fn=None) -> dict:
    """case3: StructCase(행), extra: Event 목록, meta: age·capped·sex·chronic·n_prior. 반환 {특징: 값(None=결측)}."""
    bad = FORBIDDEN_META & set(meta)
    if bad:
        raise ValueError(f"금지 메타 키: {sorted(bad)}")
    T = _t(T)
    x = {}
    age = meta.get("age")
    x["age"] = None if (age is None or meta.get("capped")) else float(age)
    x["age_missing"] = int(x["age"] is None)
    sex = meta.get("sex")
    x["sex_f"] = None if sex not in ("F", "M") else int(sex == "F")
    x["sex_missing"] = int(sex not in ("F", "M"))
    ch = meta.get("chronic") or {}
    for n in CHRONIC:
        x[f"chronic_{n}"] = int(ch.get(n) == "CONFIRMED")
    x["n_prior_encounters"] = float(meta.get("n_prior") or 0)
    x["history_insufficient"] = int(not meta.get("n_prior"))
    avail = [r for r in case3.rows if _t(r.get("available_at")) is not None and _t(r.get("available_at")) <= T]
    present = {r["concept"] for r in avail if r.get("value_category") == "PRESENT"}
    for h in HX:
        x[f"hx_{h}"] = int(h in present)
    for c in CC:
        x[c.lower()] = int(c in present)
    for v in VITALS:
        vals = sorted(((_t(r.get("performed_at") or r.get("available_at")), _f(r.get("value"))) for r in avail if r["concept"] == v and _f(r.get("value")) is not None),
                      key=lambda z: z[0])
        x[f"v_{v}_last"] = vals[-1][1] if vals else None
        x[f"v_{v}_n"] = float(len(vals))
        x[f"v_{v}_missing"] = int(not vals)
    dbp = sorted(((e.observed_at, e.value) for e in extra if e.concept == "RAW:DBP" and e.value is not None and _t(e.available_at) is not None
                  and _t(e.available_at) <= T), key=lambda z: _t(z[0]))
    x["v_DBP_last"] = dbp[-1][1] if dbp else None
    x["v_DBP_missing"] = int(not dbp)
    by = {c: [] for c in LAB_COLS}
    for e in extra:
        if getattr(e, "kind", None) != "LAB":
            continue
        col = lab_col(e)
        if col is None:
            continue
        by[col].append(e)
    for col, es in by.items():
        charted = [e for e in es if _t(e.observed_at) is not None and _t(e.observed_at) <= T]
        stored = [e for e in charted if _t(e.available_at) is not None and _t(e.available_at) <= T]
        withv = sorted((e for e in stored if e.value is not None), key=lambda e: (_t(e.available_at), _t(e.observed_at)))
        st = "STORED_VALUE" if withv else "STORED_NO_VALUE" if stored else "CHARTED_NOT_STORED_BY_T" if charted else "NOT_CHARTED_BY_T"
        x[f"lab_{col}"] = float(withv[-1].value) if withv else None
        for s in LAB_STATES[:3]:
            x[f"labst_{col}_{s}"] = int(st == s)
    eg = None
    if egfr_fn is not None:
        cr = sorted((e for e in by["CREATININE"] if e.value is not None and _t(e.available_at) is not None and _t(e.available_at) <= T
                     and _t(e.observed_at) is not None and _t(e.observed_at) <= T), key=lambda e: _t(e.available_at))
        if cr:
            eg, _why = egfr_fn(cr[-1].value, cr[-1].unit, age, sex, age_capped=bool(meta.get("capped")))
    x["egfr_ckdepi2021"] = eg
    x["egfr_missing"] = int(eg is None)
    hr, sbp = x["v_HR_last"], x["v_SBP_last"]
    x["shock_index"] = (hr / sbp) if (hr is not None and sbp not in (None, 0)) else None
    x["shock_index_missing"] = int(x["shock_index"] is None)
    names = [n for g in feature_names().values() for n in g]
    assert set(names) == set(x), (sorted(set(names) ^ set(x)))
    return x


def lab_state(x: dict, col: str) -> str:
    for s in LAB_STATES[:3]:
        if x.get(f"labst_{col}_{s}"):
            return s
    return "STORED_VALUE"

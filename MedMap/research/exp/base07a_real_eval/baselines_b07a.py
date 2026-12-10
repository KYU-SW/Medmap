"""BASE-07A 비교 기준선 — MedMap 코드를 하나도 import 하지 않는 독립 구현(표준 라이브러리만). 사전 등록 PREREG_B07A.md §4 정의 그대로.

입력(환자 1명, 판단 시점 T): scr = [(charttime, storetime, value_mg_dl, itemid)] 단위 확인·환산(mg/dL, μmol/L ÷88.4)·0 이하 제외를 마친 크레아티닌.
'가용' = storetime 이 있고 storetime ≤ T 이며 charttime ≤ T(공통 입력). mimic 변형만 원 코드대로 storetime 을 보지 않는다.
상태: MET / NOT_MET(관측 비교에서 미충족) / UNDETERMINED(비교 불가·같은 시각 충돌로 판정 불가). 확률·점수 없음.

A  simple_kdigo_aki / simple_kdigo_ckd   KDIGO AKI 2012 Rec 2.1.1·Table 2, KDIGO CKD 2024 정의·범주. 연구자 조작적 정의는 BASE-03 B03-OPDEF 와 같게 고정
   (현재 AKI 평가 창 7일, 7일 안 측정 최저값만 기저치 — 추정 기저치 없음, 같은 시각 다른 값 = 구간, 경계 포함) — '규칙 구현 일치도'용
B  ehmann_baselines   Ehmann 2023(Kidney Med) 기저치 3종(원문): ① 도착 전 8일 안 최저, 없으면 8–180일 중앙값 ② 180일 안 최근 3개 중앙값 ③ 180일 안 전체 중앙값.
   지표 SCr = ED 체류 중 첫 측정(원문 세부 미확인 — 고정 선택으로 표시). AKI = 지표 − 기저치 ≥0.3 또는 지표/기저치 ≥1.5
C  nhs_variant        NHS 가이드 수치(1.5·2·3배, 48시간 >26 µmol/L, >1.5배이면서 >354 µmol/L) + 기저치 = Ehmann ①(원 사양 미확인 — '변형')
D  chen_partial       Chen 2025 본문: 지표 = 틀 안 최고 SCr, 기저치 = 90일 안 가장 최근 이전 값(없고 더 오래된 값만 있으면 가장 최근 이전 값),
   이전 값 없음 → D1 정상 가정(지표 >1.3 이면 AKI) / D2 보류. AKI = 지표 >1.3 이고 지표 > 1.5×기저치. CKD = >90일 전 eGFR <60 기록(없음 → D1 아님 / D2 보류)
E' mimic_variant     mimic-code kdigo_creatinine(76289ce8)·kdigo_stages(d274159b) 의 크레아티닌 부분 논리를 ED 틀에 적용(원 코드는 ICU 체류 단위 — 재현 아님):
   itemid 50912 만, 값 ≤150, 같은 시각 평균, storetime 미사용, 측정마다 이전 48h·7일 최저(현재 제외)로 병기."""
from __future__ import annotations

import math
from datetime import timedelta
from statistics import median

EPS = 1e-9
H48, D7 = timedelta(hours=48), timedelta(days=7)
CATS = (("G1", 90, None), ("G2", 60, 90), ("G3a", 45, 60), ("G3b", 30, 45), ("G4", 15, 30), ("G5", None, 15))


def available(scr, T):
    return [x for x in scr if x[0] is not None and x[1] is not None and x[0] <= T and x[1] <= T]


def points(vals):
    """같은 시각 다른 값 = 구간 [최소, 최대]."""
    by = {}
    for x in vals:
        if x[2] is not None:
            by.setdefault(x[0], []).append(x[2])
    return [(t, min(v), max(v)) for t, v in sorted(by.items())]


# ── A: 단순 KDIGO ──
def simple_kdigo_aki(scr, T, window_d=7):
    P = points(available(scr, T))
    idx = [p for p in P if p[0] >= T - timedelta(days=window_d)]
    met_p = met_o = False
    any_cmp = False
    best_ratio_p = 0.0
    big = False
    for b in idx:
        prev48 = [a for a in P if timedelta(0) < b[0] - a[0] <= H48]
        prev7 = [a for a in P if timedelta(0) < b[0] - a[0] <= D7]
        if prev48:
            any_cmp = True
            m48p = any(b[1] - a[2] >= 0.3 - EPS for a in prev48)
            m48o = any(b[2] - a[1] >= 0.3 - EPS for a in prev48)
        else:
            m48p = m48o = False
        if prev7:
            any_cmp = True
            rp = b[1] / min(a[2] for a in prev7)
            ro = b[2] / min(a[1] for a in prev7)
        else:
            rp = ro = 0.0
        mp = m48p or rp >= 1.5 - EPS
        mo = m48o or ro >= 1.5 - EPS
        if mp:
            met_p = True
            best_ratio_p = max(best_ratio_p, rp)
            big = big or b[1] >= 4.0 - EPS
        met_o = met_o or mo
    if met_p:
        stage = 3 if (best_ratio_p >= 3.0 - EPS or big) else (2 if best_ratio_p >= 2.0 - EPS else 1)
        return {"status": "MET", "stage": stage}
    if met_o:
        return {"status": "UNDETERMINED", "why": "SAME_TIME_CONFLICT"}
    if not idx:
        return {"status": "UNDETERMINED", "why": "NO_SCR_IN_WINDOW"}
    if not any_cmp:
        return {"status": "UNDETERMINED", "why": "NO_COMPARISON"}
    return {"status": "NOT_MET"}


def ckd_epi_2021(scr, age, female):
    """CKD-EPI 2021(인종 항 없음, NKF·ASN 2021 계수) — 독립 구현."""
    k, a = (0.7, -0.241) if female else (0.9, -0.302)
    v = 142 * min(scr / k, 1) ** a * max(scr / k, 1) ** -1.200 * 0.9938 ** age
    return v * 1.012 if female else v


def _cat(v):
    for g, lo, hi in CATS:
        if (lo is None or v >= lo - EPS) and (hi is None or v < hi - EPS):
            return g
    return None


def egfr_series(scr, T, demo):
    if demo.get("age") is None or demo.get("capped") or demo["age"] < 18 or demo.get("sex") not in ("F", "M"):
        return None
    out = []
    for t, lo, hi in points(available(scr, T)):
        e_lo, e_hi = ckd_epi_2021(hi, demo["age"], demo["sex"] == "F"), ckd_epi_2021(lo, demo["age"], demo["sex"] == "F")
        out.append((t, e_lo, e_hi))
    return out


def steady(scr, T):
    P = points(available(scr, T))
    if len(P) < 2:
        return False
    if simple_kdigo_aki(scr, T)["status"] == "MET":
        return False
    b = P[-1]
    prev = [a for a in P if timedelta(0) < b[0] - a[0] <= timedelta(days=365)]
    if not prev:
        return False
    if b[2] / min(a[1] for a in prev) >= 1.5 - EPS:
        return False
    if any(b[2] - a[1] >= 0.3 - EPS for a in prev if b[0] - a[0] <= H48):
        return False
    return True


def simple_kdigo_ckd(scr, uacr, T, demo):
    """uacr = [(charttime, storetime, value_mg_g)] (mg/g 만). 반환 status·G·A."""
    es = egfr_series(scr, T, demo)
    ua = sorted([x for x in uacr if x[0] <= T and x[1] is not None and x[1] <= T], key=lambda x: x[0])
    if not es and not ua:
        return {"status": "UNDETERMINED", "why": "NO_EGFR_OR_UACR"}
    eg_ab = eg_chr = None
    if es:
        last = es[-1]
        if last[2] < 60 - EPS:
            eg_ab = True
            i = len(es) - 1
            while i - 1 >= 0 and es[i - 1][2] < 60 - EPS:
                i -= 1
            eg_chr = (last[0] - es[i][0]).days >= 90
        elif last[1] >= 60 - EPS:
            eg_ab = False
        else:
            eg_ab = None                                   # 같은 시각 구간이 60 을 걸침
    ac_ab = ac_chr = None
    if ua:
        if ua[-1][2] >= 30 - EPS:
            ac_ab = True
            i = len(ua) - 1
            while i - 1 >= 0 and ua[i - 1][2] >= 30 - EPS:
                i -= 1
            ac_chr = (ua[-1][0] - ua[i][0]).days >= 90
        else:
            ac_ab = False
    if eg_chr or ac_chr:
        g = _cat(es[-1][1]) if (es and steady(scr, T) and _cat(es[-1][1]) == _cat(es[-1][2])) else None
        a = None
        if ua:
            v = ua[-1][2]
            a = "A1" if v < 30 - EPS else ("A2" if v <= 300 + EPS else "A3")
        return {"status": "MET", "G": g, "A": a}
    if eg_ab or ac_ab:
        return {"status": "ABNORMAL_UNPROVEN"}
    if eg_ab is False or ac_ab is False:
        return {"status": "NOT_MET"}
    return {"status": "UNDETERMINED", "why": "EGFR_INTERVAL_STRADDLES_60"}


# ── B: Ehmann 2023 ──
def ehmann_baselines(scr, arrival, ed_out, T):
    av = available(scr, T)
    av = [x for x in av if x[2] is not None]
    prior = sorted([x for x in av if arrival - timedelta(days=180) <= x[0] < arrival], key=lambda x: x[0])
    ed = sorted([x for x in av if arrival <= x[0] <= min(ed_out or T, T)], key=lambda x: x[0])
    out = {"has_ed_scr": bool(ed), "has_prior_180d": bool(prior)}
    if not ed or not prior:
        for m in ("M1", "M2", "M3"):
            out[m] = {"status": "UNDETERMINED", "why": "NO_ED_SCR" if not ed else "NO_PRIOR_180D"}
        return out
    idx = ed[0][2]
    lt8 = [x[2] for x in prior if arrival - x[0] < timedelta(days=8)]
    b1 = min(lt8) if lt8 else median([x[2] for x in prior if arrival - x[0] >= timedelta(days=8)])
    b2 = median([x[2] for x in prior[-3:]])
    b3 = median([x[2] for x in prior])
    for m, b in (("M1", b1), ("M2", b2), ("M3", b3)):
        met = idx - b >= 0.3 - EPS or idx / b >= 1.5 - EPS
        out[m] = {"status": "MET" if met else "NOT_MET", "baseline": round(b, 3), "index": idx}
    return out


# ── C: NHS 변형 ──
def nhs_variant(scr, arrival, T):
    av = sorted([x for x in available(scr, T) if x[2] is not None], key=lambda x: x[0])
    cur = [x for x in av if arrival <= x[0] <= T]
    if not cur:
        return {"status": "UNDETERMINED", "why": "NO_CURRENT_SCR"}
    best = 0
    any_base = False
    for c in cur:
        prior = [x for x in av if x[0] < c[0]]
        lt8 = [x[2] for x in prior if c[0] - x[0] < timedelta(days=8)]
        p8 = [x[2] for x in prior if timedelta(days=8) <= c[0] - x[0] <= timedelta(days=180)]
        base = min(lt8) if lt8 else (median(p8) if p8 else None)
        if base is None:
            continue
        any_base = True
        rv = c[2] / base
        st = 3 if (rv >= 3.0 - EPS or (rv >= 1.5 - EPS and c[2] > 4.0)) else 2 if rv >= 2.0 - EPS else 1 if rv >= 1.5 - EPS else 0
        if st == 0:
            p48 = [x[2] for x in prior if c[0] - x[0] <= H48]
            if p48 and (c[2] - min(p48)) * 88.4 > 26 + EPS:
                st = 1
        best = max(best, st)
    if not any_base:
        return {"status": "UNDETERMINED", "why": "NO_BASELINE_180D"}
    return {"status": "MET", "stage": best} if best else {"status": "NOT_MET"}


# ── D: Chen 2025 부분 ──
def chen_partial(scr, arrival, T, demo, assume_normal: bool):
    av = sorted([x for x in available(scr, T) if x[2] is not None], key=lambda x: x[0])
    frame = [x for x in av if arrival <= x[0] <= T]
    out = {}
    if not frame:
        out["AKI"] = {"status": "UNDETERMINED", "why": "NO_FRAME_SCR"}
    else:
        ix = max(frame, key=lambda x: (x[2], x[0]))
        if ix[2] <= 1.3 + EPS:
            out["AKI"] = {"status": "NOT_MET", "why": "INDEX_LE_1_3"}
        else:
            prior = [x for x in av if x[0] < ix[0]]
            p90 = [x for x in prior if ix[0] - x[0] <= timedelta(days=90)]
            base = (p90[-1][2] if p90 else (prior[-1][2] if prior else None))
            if base is None:
                out["AKI"] = {"status": "MET", "why": "NO_PRIOR_ASSUMED_NORMAL"} if assume_normal else {"status": "UNDETERMINED", "why": "NO_PRIOR"}
            else:
                out["AKI"] = {"status": "MET" if ix[2] > 1.5 * base + EPS else "NOT_MET", "baseline": base}
    es = egfr_series(scr, T, demo) or []
    old = [e for e in es if e[0] < arrival - timedelta(days=90)]
    if old:
        out["CKD"] = {"status": "MET" if any(e[2] < 60 - EPS for e in old) else "NOT_MET"}
    else:
        out["CKD"] = {"status": "NOT_MET", "why": "NO_PRIOR_EGFR_ASSUMED_NORMAL"} if assume_normal else {"status": "UNDETERMINED", "why": "NO_PRIOR_EGFR"}
    return out


# ── E': mimic-code 크레아티닌 논리 ED 적용 변형 ──
def mimic_variant(scr_all, arrival, T):
    raw = lambda x: x[4] if len(x) > 4 and x[4] is not None else x[2]            # noqa: E731 — 원 코드는 valuenum 을 단위 확인 없이 사용
    vals = [(x[0], x[1], raw(x), x[3]) for x in scr_all if x[3] == "50912" and raw(x) is not None and 0 < raw(x) <= 150 and x[0] is not None and arrival - D7 <= x[0] <= T]
    by = {}
    for t, _s, v, _i in vals:
        by.setdefault(t, []).append(v)
    pts = [(t, sum(v) / len(v)) for t, v in sorted(by.items())]
    best = 0
    any_cmp = False
    for t, c in pts:
        if t < arrival:
            continue
        l48 = [v for u, v in pts if timedelta(0) < t - u <= H48]
        l7 = [v for u, v in pts if timedelta(0) < t - u <= D7]
        lo48, lo7 = (min(l48) if l48 else None), (min(l7) if l7 else None)
        if lo48 is not None or lo7 is not None:
            any_cmp = True
        st = 0
        if lo7 is not None and c >= lo7 * 3.0:
            st = 3
        elif c >= 4 and ((lo48 is not None and c >= lo48 + 0.3) or (lo7 is not None and c >= 1.5 * lo7)):
            st = 3
        elif lo7 is not None and c >= lo7 * 2.0:
            st = 2
        elif (lo48 is not None and c >= lo48 + 0.3) or (lo7 is not None and c >= lo7 * 1.5):
            st = 1
        best = max(best, st)
    if best:
        return {"status": "MET", "stage": best}
    if not pts or not any_cmp:
        return {"status": "UNDETERMINED", "why": "NO_COMPARISON"}
    return {"status": "NOT_MET"}

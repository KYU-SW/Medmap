"""BASE-07B-2 D — AKI 현재 상태와 발생 이력 분리(보고 층, 엔진 무수정). 입력 = MedMap 엔진 실행 결과(r: 해석 계열·기록 사건) + 판단 시점 T.

근거(정답 열람 전 2026-12-01 고정):
- KDIGO AKI 2012 Rec 2.1.1(정의: 48h 안 SCr ≥0.3 상승 · 7일 안 기저치 대비 ≥1.5배 · 소변량 <0.5 mL/kg/h 6h), Rec 2.1.2·Table 2(병기: 가장 높은 기준, ≥4.0 은 급성 상승 동반, RRT 시작 = 3).
- ADQI 16(Chawla 2017 Nat Rev Nephrol 13:241) 1A: AKI 발생 후 KDIGO 기준이 48h 넘게 계속 = 지속 AKI, 48h 안 완전 반전 = 빠른 반전.
  1B: 두 AKI 사건을 나누려면 반전이 최소 48h 유지. 1C·Box 3: 시작 후 ≥7일 1단계 이상 = AKD, >90일 = CKD. 2B: 회복 = 최고 병기에서 병기 감소.
연구자 조작적 정의(지침에 세부 없음 — '연구자 정의'로 표시):
- 진단(발생) 판정: 크레아티닌 측정 시각 t 에서 이전 측정만으로 기저치(t 이전 7일 최저)·48h 최저와 비교. 소변량은 t 에서 끝나는 연속 기록. RRT 는 상태 사건.
- 사건(episode) 기저치 = 발생 시점의 기저치로 고정(이후 높아진 값이 기저치가 되지 않음 — 이동 최저 기저치와 다름).
- 계속(continuance) 판정: 최신 SCr ≥1.5×사건 기저치 또는 ≥ 사건 기저치+0.3 → 1단계 이상(≥2.0·≥3.0·≥4.0 급성 동반 병기) · 소변량 T 에서 끝나는 연속 구간 · 최신 RRT 상태.
- 현재 소변량: 마지막 구간 끝이 T−1h 보다 이르면 '현재 미확인'(대체 없음). 체중 없으면 소변량 기준 판정 불가. 미확인 기준이 있고 충족 기준이 없으면 현재 병기 = 판정 불가(None).
- 크레아티닌만 기준 미만으로 내려가고 소변량이 미확인이면 '반전 미확인'(회복 확정 안 함). 반전이 48h 유지되고 그 동안 모든 판정 가능 기준이 미충족이면 '반전 유지'.
상태 출력: current_met(True/False/None) · current_stage · onset_time · history_7d · peak_stage(관측 창 — 소변량은 엔진 평가 창 7일) · status ∈
NO_AKI_OBSERVED / ACTIVE_EARLY(≤48h) / ACTIVE_PERSISTENT(>48h) / ACTIVE_AKD_RANGE(≥7일) / REVERSAL_UNCONFIRMED / SUSTAINED_REVERSAL / UNDETERMINED
+ recovering_from_peak(ADQI 2B) · rapid_reversal · relapse(48h 반전 뒤 재발) · akd_ckd_note. 확률·점수 없음."""
from __future__ import annotations

from datetime import datetime, timedelta

EPS = 1e-9
H48, D7 = timedelta(hours=48), timedelta(days=7)


def _dt(x):
    return datetime.fromisoformat(x) if isinstance(x, str) else x


def series_from_engine(r):
    s = r["extra_report"].series if r.get("extra_report") else {}
    scr = []
    for t, lo, hi, ids in s.get("scr_points", []):
        scr.append((_dt(t), lo, hi, list(ids)))
    uo = [(_dt(a), _dt(b), v, rate) for a, b, v, rate in s.get("urine_output_intervals", [])]
    wt = s.get("weight_kg")
    krt = sorted([(e.observed_at, e.status, e.event_id) for e in r["_record"].events if e.concept == "krt_initiated" and e.observed_at is not None],
                 key=lambda x: x[0])
    return {"scr": sorted(scr, key=lambda x: x[0]), "uo": sorted(uo, key=lambda x: x[1]), "weight": wt, "krt": krt}


def _scr_dx_stage(scr, i):
    """측정 i 에서의 진단 병기(이전 측정만 비교). 같은 시각 구간(lo≠hi)이면 None."""
    t, lo, hi, _ = scr[i]
    if abs(hi - lo) > EPS:
        return None, None
    prev7 = [x for x in scr[:i] if t - x[0] <= D7 and x[0] < t]
    if not prev7:
        return None, None
    base = min(x[1] for x in prev7)
    prev48 = [x for x in prev7 if t - x[0] <= H48]
    rise = bool(prev48) and hi - min(x[1] for x in prev48) >= 0.3 - EPS
    r = hi / base
    st = 3 if r >= 3 - EPS else 2 if r >= 2 - EPS else 1 if (r >= 1.5 - EPS or rise) else 0
    if hi >= 4.0 - EPS and (rise or r >= 1.5 - EPS):
        st = 3
    return st, base


def _continuance_stage(v, base):
    r = v / base
    st = 3 if r >= 3 - EPS else 2 if r >= 2 - EPS else 1 if (r >= 1.5 - EPS or v - base >= 0.3 - EPS) else 0
    if v >= 4.0 - EPS and st >= 1:
        st = 3
    return st


def _uo_stage_at(uo, t):
    """t 에서 끝나는 연속 구간(구간 끝 = t, 연속 = 이전 구간 끝 = 다음 구간 시작). None = 6h 미만 기록·체중 없음."""
    run = []
    cur = t
    for a, b, v, rate in reversed([x for x in uo if x[1] <= t]):
        if abs((b - cur).total_seconds()) > 1:
            break
        run.append((b - a, v, rate))
        cur = a
    tot = sum(d.total_seconds() for d, _, _ in run) / 3600
    if tot < 6 - EPS:
        return None

    def lead(pred):
        h = 0.0
        for d, v, rate in run:
            if pred(v, rate):
                h += d.total_seconds() / 3600
            else:
                break
        return h
    if lead(lambda v, r: r < 0.3 - EPS) >= 24 - EPS or lead(lambda v, r: v <= EPS) >= 12 - EPS:
        return 3
    if lead(lambda v, r: r < 0.5 - EPS) >= 12 - EPS:
        return 2
    if lead(lambda v, r: r < 0.5 - EPS) >= 6 - EPS:
        return 1
    return 0


def _krt_at(krt, t):
    xs = [x for x in krt if x[0] <= t]
    if not xs:
        return None
    return 3 if xs[-1][1] == "PRESENT" else 0


def assess(ser, T):
    scr, uo, krt = ser["scr"], ser["uo"], ser["krt"]
    uo_ok = bool(ser["weight"])
    times = sorted({x[0] for x in scr if x[0] <= T} | {x[1] for x in uo if x[1] <= T} | {x[0] for x in krt if x[0] <= T} | {T})
    idx = {x[0]: i for i, x in enumerate(scr)}
    episodes, cur, rev_start = [], None, None
    peak = 0
    trace = []
    for t in times:
        latest = [x for x in scr if x[0] <= t]
        # 진단(발생) 판정 재료: 최신 측정의 진단 병기(다음 측정 전까지 유지) · 현재 소변량 · 최신 RRT 상태
        s_dx, base_t = (_scr_dx_stage(scr, idx[latest[-1][0]]) if latest else (None, None))
        u = _uo_stage_at(uo, t) if uo_ok else None
        uo_current = u if (uo_ok and any(abs((x[1] - t).total_seconds()) <= 3600 for x in uo if x[1] <= t)) else None
        k = _krt_at(krt, t)
        if cur is None:
            parts = [s_dx, uo_current, k]                                   # 소변량 미확인(기록·체중 없음)은 미확인 그대로
            cand = [x for x in (s_dx, uo_current, k) if x is not None]
            if cand and max(cand) >= 1 and (rev_start is None or t - rev_start >= H48 or not episodes):
                if s_dx and s_dx >= 1:
                    base = base_t
                else:
                    prev = [x for x in latest if t - x[0] <= D7 and abs(x[2] - x[1]) <= EPS]
                    base = min((x[1] for x in prev), default=None)
                cur = {"onset": t, "baseline": base, "peak": max(cand), "relapse": bool(episodes), "reversal_at": None}
                episodes.append(cur)
                rev_start = None
                stage_now, met_now = max(cand), True
            elif None not in parts:
                stage_now, met_now = 0, False
            else:
                stage_now, met_now = None, None                             # 일부 기준 미확인 + 충족 없음 → 판정 불가
        else:
            s_c = _continuance_stage(latest[-1][2], cur["baseline"]) if (latest and cur["baseline"]) else None
            parts = [s_c, uo_current, k]
            known = [x for x in parts if x is not None]
            stage_now = max(known) if known else None
            if stage_now is not None and stage_now >= 1:
                met_now = True
                cur["peak"] = max(cur["peak"], stage_now)
                rev_start = None
            elif None in (s_c, uo_current, k):
                met_now = None                                          # 일부 기준 미확인(크레아티닌만 내려감 포함) — 반전 확정 안 함
                stage_now = None
                rev_start = rev_start or t
            else:
                met_now = False
                rev_start = rev_start or t
            if met_now is False and rev_start is not None and cur.get("reversal_at") is None and t - rev_start >= H48:
                cur["reversal_at"] = rev_start
                cur["rapid_reversal"] = rev_start - cur["onset"] <= H48
                cur = None
        peak = max(peak, stage_now or 0)
        trace.append((t, stage_now, met_now))
    last = trace[-1]
    ep = episodes[-1] if episodes else None
    out = {"current_stage": last[1] if last[1] is not None else None, "current_met": last[2], "onset_time": ep["onset"].isoformat() if ep else None,
           "first_onset_time": episodes[0]["onset"].isoformat() if episodes else None, "n_episodes": len(episodes),
           "history_7d": any(T - e["onset"] <= D7 for e in episodes) or any(T - t <= D7 and (s or 0) >= 1 for t, s, _ in trace),
           "peak_stage_observed": peak, "relapse": any(e["relapse"] for e in episodes), "rapid_reversal": bool(ep and ep.get("rapid_reversal")),
           "episode_baseline": ep["baseline"] if ep else None}
    if not episodes:
        out["status"] = "NO_AKI_OBSERVED" if last[1] == 0 else "UNDETERMINED"
    elif cur is None:
        out["status"] = "SUSTAINED_REVERSAL"
    elif last[2] is True:
        dur = T - ep["onset"]
        out["status"] = "ACTIVE_AKD_RANGE" if dur >= D7 else "ACTIVE_PERSISTENT" if dur > H48 else "ACTIVE_EARLY"
        out["recovering_from_peak"] = (last[1] or 0) < ep["peak"]
    else:
        out["status"] = "REVERSAL_UNCONFIRMED"
    if out["status"] == "ACTIVE_AKD_RANGE":
        out["akd_ckd_note"] = "ADQI 16 1C: 시작 후 ≥7일 1단계 이상 — AKD 범위(>90일이면 CKD 검토)"
    return out


def criterion_current(ser, T):
    """기준별 현재 판정(pyAKI 기준 구분과 비교용): abs = T 에서 끝나는 48h 창 상승 · rel = 최신/사건 기저치(사건 없으면 최신/이전 7일 최저)
    · uo = T 에서 끝나는 연속 구간 · rrt = 최신 상태."""
    scr = [x for x in ser["scr"] if x[0] <= T and abs(x[2] - x[1]) <= EPS]
    ab = rel = None
    if scr:
        v = scr[-1][1]
        w48 = [x[1] for x in scr if T - x[0] <= H48]
        if len(w48) >= 2:
            ab = 1 if v - min(w48) >= 0.3 - EPS else 0
        st = assess(ser, T)
        base = st["episode_baseline"] if st["status"].startswith(("ACTIVE", "REVERSAL_UNCONFIRMED")) else None
        if base is None:
            prev = [x[1] for x in scr[:-1] if T - x[0] <= D7]
            base = min(prev) if prev else None
        if base:
            r = v / base
            rel = 3 if r >= 3 - EPS else 2 if r >= 2 - EPS else 1 if r >= 1.5 - EPS else 0
        if ab is not None and v >= 4.0 - EPS and (ab == 1 or (rel or 0) >= 1):
            ab = 3
    uo = _uo_stage_at(ser["uo"], T) if ser["weight"] and any(abs((x[1] - T).total_seconds()) <= 3600 for x in ser["uo"] if x[1] <= T) else None
    return {"abs": ab, "rel": rel, "uo": uo, "rrt": _krt_at(ser["krt"], T)}

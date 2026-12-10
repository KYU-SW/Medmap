"""BASE-08 자체 AKI 판단 D2 — BASE-07B-2 D(aki_state_b07b2)를 공통 시계열 모듈(timeseries_common_b08) 위로 옮기고 다음을 바꿈(엔진 무수정, 보고 층).

① 소변량: 매시간 <기준 연속(D) → 구간 누적량 /(체중·시간)(시간 가중 평균). 1단계 6h <0.5 · 2단계 12h <0.5 · 3단계 24h <0.3 또는 12h 누적 0(무뇨).
   근거: KDIGO 2012 Table 2 '소변량 <0.5 mL/kg/h 6–12시간' — 매시간·평균 중 어느 쪽인지 본문 명시 확인 못 함(확인 필요). 연구자 선택 이유: 측정 간격이
   1시간이 아닌 묶음 기록도 같은 규칙으로 다룰 수 있음(공통 구조), 한 시간의 일시적 증가가 6시간 저하를 지우지 않음. pyAKI 결과에 맞추려는 선택이 아님(정답 미열람 상태에서 결정).
② 크레아티닌 측정: 값 변화 + 결측 뒤 재등장(어댑터 v3). 이전 값 유지 행은 측정 아님.
③ 소변량 창은 끝 시각 ≤ T 인 기록만(미래 소급 배분 없음). 체중 없으면 소변량 판정 불가. RRT 정보 자체가 없으면 미확인(0 으로 두지 않음).
④ 상태: EpisodeTracker(ADQI 16 1A·1B — 48h 반전 유지, 재발). 기저치 = D 와 같음(판단 시점 이전 7일 측정 최저, 사건 시작 때 고정).
"""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
for q in (HERE, HERE.parent / "base07b2_aki_state"):
    if str(q) not in sys.path:
        sys.path.insert(0, str(q))
import aki_state_b07b2 as D  # noqa: E402
import timeseries_common_b08 as TS  # noqa: E402

EPS = 1e-9
series_from_engine = D.series_from_engine


def uo_stage(ser, t):
    iv = [(a, b, v) for a, b, v, _r in ser["uo"]]
    w = ser["weight"][0] if ser["weight"] else None
    r6, _ = TS.window_rate(iv, t, 6, w)
    if r6 is None:
        return None
    r12, _ = TS.window_rate(iv, t, 12, w)
    r24, _ = TS.window_rate(iv, t, 24, w)
    if (r24 is not None and r24 < 0.3 - EPS) or (r12 is not None and r12 <= EPS):
        return 3
    if r12 is not None and r12 < 0.5 - EPS:
        return 2
    return 1 if r6 < 0.5 - EPS else 0


def assess(ser, T):
    scr, krt = ser["scr"], ser["krt"]
    idx = {x[0]: i for i, x in enumerate(scr)}
    times = sorted({x[0] for x in scr if x[0] <= T} | {x[1] for x in ser["uo"] if x[1] <= T} | {x[0] for x in krt if x[0] <= T} | {T})
    tr = TS.EpisodeTracker()
    base, peak, last = None, 0, (None, None, "NONE")
    for t in times:
        latest = [x for x in scr if x[0] <= t]
        u = uo_stage(ser, t)
        k = D._krt_at(krt, t)
        if tr.cur is None:
            s_dx, b_t = D._scr_dx_stage(scr, idx[latest[-1][0]]) if latest else (None, None)
            parts = [s_dx, u, k]
            known = [x for x in parts if x is not None]
            stage = max(known) if known and max(known) >= 1 else (0 if None not in parts else None)
            if stage and stage >= 1:
                base = b_t if (s_dx and s_dx >= 1) else min((x[1] for x in latest if t - x[0] <= timedelta(days=7)), default=None)
        else:
            s_c = D._continuance_stage(latest[-1][2], base) if (latest and base) else None
            parts = [s_c, u, k]
            known = [x for x in parts if x is not None]
            stage = max(known) if known and max(known) >= 1 else (0 if None not in parts else None)
        st = tr.step(t, stage)
        peak = max(peak, stage or 0)
        last = (stage, st)
    ep = tr.episodes[-1] if tr.episodes else None
    status = {"NONE": "NO_AKI_OBSERVED" if last[0] == 0 else "UNDETERMINED"}.get(last[1], last[1])
    if status == "ACTIVE":
        dur = T - ep["onset"]
        status = "ACTIVE_AKD_RANGE" if dur >= timedelta(days=7) else "ACTIVE_PERSISTENT" if dur > timedelta(hours=48) else "ACTIVE_EARLY"
    return {"current_stage": last[0], "status": status, "onset_time": ep["onset"].isoformat() if ep else None, "n_episodes": len(tr.episodes),
            "history_7d": any(T - e["onset"] <= timedelta(days=7) for e in tr.episodes), "peak_stage_observed": peak,
            "relapse": any(e["relapse"] for e in tr.episodes), "rapid_reversal": bool(ep and ep.get("rapid_reversal")),
            "recovering_from_peak": bool(ep and tr.cur is not None and (last[0] or 0) < ep["peak"]), "episode_baseline": base if ep else None}


def criterion_current(ser, T):
    cc = D.criterion_current(ser, T)
    cc["uo"] = uo_stage(ser, T)
    return cc

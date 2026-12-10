"""BASE-07B 독립 KDIGO 구현(A) — 시간 단위 ICU 자료. MedMap·pyAKI 코드를 import 하지 않는다(표준 라이브러리만).

근거: KDIGO AKI 2012 Rec 2.1.1(정의)·2.1.2·Table 2(병기). 연구자 조작적 정의(정답 열람 전 2026-11-30 고정, PREREG_B07B.md §4):
- 판단 시점 h(체류 내 경과 시간) 에 h 이하 자료만 쓴다(미래 정보 금지).
- 크레아티닌 측정 = 값이 바뀐 시점(첫 행 포함). 원 자료가 시간 단위 앞값 채움이라 같은 값 반복 측정은 구분 불가(한계).
- 절대 기준: 최신 SCr − (h−48h, h] 안 측정 최저 ≥ 0.3 → 1단계. 최신 SCr ≥ 4.0 이면서 급성 상승(절대 또는 상대 1.5배) 동반 → 3단계(Table 2 각주).
  48시간 안 측정이 최신 1개뿐 → 판정 불가(UNDETERMINED).
- 상대 기준: 기저치 = (h−7d, h] 안 측정 최저. 최신/기저치 ≥1.5 → 1, ≥2.0 → 2, ≥3.0 → 3. 측정 1개뿐 → UNDETERMINED.
- 소변량: 시간당 소변량 / 체중(kg) = mL/kg/h. h 에서 끝나는 연속 기록 구간(결측 시간에서 끊김 — 대체 없음)에서
  각 시간 <0.5 가 ≥6h → 1, ≥12h → 2, 각 시간 <0.3 가 ≥24h 또는 무뇨(0 mL) ≥12h → 3.
  h 에서 끝나는 연속 기록이 6h 미만 → UNDETERMINED. 체중 없음 → UNDETERMINED.
- 신대체요법: rrt_status = 1 이 h 이하에 있으면 3단계. 원 자료 설명('0 or NaN indicating no RRT')대로 0·결측 = 없음(0단계).
- 전체 병기 = 판정된 기준 병기의 최대. 하나라도 ≥1 → AKI. 모두 0 → NOT_MET. 그 밖(≥1 없음 + 판정 불가 존재) → UNDETERMINED.
상태: 각 기준 {stage: 0~3 또는 None(판정 불가)}. 확률·점수 없음."""
from __future__ import annotations

EPS = 1e-9


def scr_measurements(rows):
    """rows = [(hour, creat or None)] 시간 순. 값이 바뀐 시점만 측정으로."""
    out, last = [], None
    for h, v in rows:
        if v is None:
            continue
        if last is None or abs(v - last) > EPS:
            out.append((h, v))
        last = v
    return out


def abs_stage(meas, h, rel1_met):
    xs = [(t, v) for t, v in meas if t <= h]
    if not xs:
        return None
    cur = xs[-1][1]
    win = [v for t, v in xs if t > h - 48]
    if len(win) < 2:
        return None
    st = 1 if cur - min(win) >= 0.3 - EPS else 0
    if cur >= 4.0 - EPS and (st == 1 or rel1_met):
        st = 3
    return st


def rel_stage(meas, h):
    xs = [(t, v) for t, v in meas if t <= h]
    win = [v for t, v in xs if t > h - 24 * 7]
    if len(win) < 2:
        return None
    r = xs[-1][1] / min(win)
    return 3 if r >= 3.0 - EPS else 2 if r >= 2.0 - EPS else 1 if r >= 1.5 - EPS else 0


def uo_stage(uo, weight, h):
    """uo = {hour: mL}. h 에서 끝나는 연속 구간만."""
    if not weight or weight <= 0:
        return None
    run = []
    t = h
    while t in uo and uo[t] is not None:
        run.append(uo[t])
        t -= 1
    if len(run) < 6:
        return None

    def lead(pred):
        n = 0
        for v in run:
            if pred(v):
                n += 1
            else:
                break
        return n
    n05 = lead(lambda v: v / weight < 0.5 - EPS)
    n03 = lead(lambda v: v / weight < 0.3 - EPS)
    nan = lead(lambda v: v <= EPS)
    if n03 >= 24 or nan >= 12:
        return 3
    if n05 >= 12:
        return 2
    if n05 >= 6:
        return 1
    return 0


def rrt_stage(rrt, h):
    return 3 if any(t <= h and v == 1 for t, v in rrt.items()) else 0


def stay_stages(rows):
    """rows = [{'hour', 'creat', 'urineoutput', 'weight', 'rrt_status'}] 한 체류, 시간 순. 반환 시간별 dict."""
    rows = sorted(rows, key=lambda r: r["hour"])
    meas = scr_measurements([(r["hour"], r["creat"]) for r in rows])
    uo = {r["hour"]: r["urineoutput"] for r in rows if r["urineoutput"] is not None}
    wt = next((r["weight"] for r in rows if r["weight"]), None)
    rrt = {r["hour"]: r["rrt_status"] for r in rows if r["rrt_status"] is not None}
    out = []
    for r in rows:
        h = r["hour"]
        rel = rel_stage(meas, h)
        ab = abs_stage(meas, h, rel is not None and rel >= 1)
        u = uo_stage(uo, wt, h)
        rr = rrt_stage(rrt, h)
        sts = [s for s in (ab, rel, u, rr) if s is not None]
        mx = max(sts) if sts else None
        overall = mx if (mx and mx >= 1) else (0 if None not in (ab, rel, u, rr) else None)
        out.append({"hour": h, "abs": ab, "rel": rel, "uo": u, "rrt": rr, "stage": overall})
    return out

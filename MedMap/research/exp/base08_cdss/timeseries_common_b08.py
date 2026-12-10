"""BASE-08 공통 시계열 처리(질환 무관). 신장 전용이 아니라 '시간 창·누적 측정·상태 변화'를 다루는 공통 기능.

1. measured_points: 값 표(시간 단위 등)에서 실제 측정 후보만 — 값이 바뀐 시점 + 결측 뒤 다시 나타난 값(이전 값 유지 행은 측정으로 세지 않음).
   원 자료에 측정 시각이 따로 없으면 이 규칙은 근사(같은 값 반복 측정 구분 불가 — 한계 표시).
2. window_rate: 구간 기록(시작·끝·양) 가운데 '끝 시각 ≤ T'(결과 가용)인 것만으로 [T−H, T] 를 빈틈없이 덮을 때 누적량/(체중·H).
   덮지 못하면 None(대체·보간 없음). 긴 구간 기록(묶음 측정)은 창 경계에 걸치면 겹친 비율만큼 비례 배분하되, 끝이 T 를 넘는 기록은 쓰지 않음
   — 미래 측정량을 과거 시각 판단에 소급 배분하지 않는다.
3. EpisodeTracker: 시각별 (병기 또는 None) 을 받아 발생·최고·반전 시작·반전 유지(기본 48h)·재발을 추적. None(미확인)은 반전 확정에 쓰지 않음.
"""
from __future__ import annotations

from datetime import timedelta

EPS = 1e-9


def measured_points(rows, key="value", time="t"):
    out, last, gap = [], None, True
    for r in sorted(rows, key=lambda x: x[time]):
        v = r.get(key)
        if v is None:
            gap = True
            continue
        if last is None or abs(v - last) > EPS or gap:
            out.append((r[time], v))
        last, gap = v, False
    return out


def window_rate(intervals, T, hours, weight):
    """intervals = [(start, end, volume)]. 반환 (rate mL/kg/h, 덮은 시간) 또는 (None, 덮은 시간)."""
    if not weight or weight <= 0:
        return None, 0.0
    lo = T - timedelta(hours=hours)
    usable = sorted([(s, e, v) for s, e, v in intervals if e <= T and e > lo and e > s], key=lambda x: x[0])
    vol, cur = 0.0, lo
    for s, e, v in usable:
        a, b = max(s, lo), min(e, T)
        if b <= a:
            continue
        if a > cur + timedelta(seconds=1):
            return None, (cur - lo).total_seconds() / 3600                # 빈틈 — 대체 없음
        a2 = max(a, cur)                                                 # 겹친 기록은 이미 센 구간 제외
        if b > a2:
            vol += v * (b - a2).total_seconds() / (e - s).total_seconds()  # 창 안에 든 비율만(끝 ≤ T 인 기록만이라 미래 배분 없음)
        cur = max(cur, b)
    covered = (cur - lo).total_seconds() / 3600
    if cur < T - timedelta(seconds=1):
        return None, covered
    return vol / weight / hours, covered


class EpisodeTracker:
    def __init__(self, sustain=timedelta(hours=48)):
        self.sustain, self.episodes, self.cur, self.rev_start = sustain, [], None, None

    def step(self, t, stage, onset_allowed=True):
        """stage = 그 시각 판정(0~3) 또는 None(미확인). 반환 현재 상태 문자열."""
        if self.cur is None:
            if stage is not None and stage >= 1 and onset_allowed and (self.rev_start is None or t - self.rev_start >= self.sustain or not self.episodes):
                self.cur = {"onset": t, "peak": stage, "relapse": bool(self.episodes), "reversal_at": None}
                self.episodes.append(self.cur)
                self.rev_start = None
                return "ACTIVE"
            return "SUSTAINED_REVERSAL" if self.episodes else "NONE"           # 종결 뒤에도 이력 유지(1차: 확정 시각에만 표시 — 시험에서 발견)
        if stage is not None and stage >= 1:
            self.cur["peak"] = max(self.cur["peak"], stage)
            self.rev_start = None
            return "ACTIVE"
        self.rev_start = self.rev_start or t
        if stage == 0 and t - self.rev_start >= self.sustain:
            self.cur["reversal_at"] = self.rev_start
            self.cur["rapid_reversal"] = self.rev_start - self.cur["onset"] <= timedelta(hours=48)
            self.cur = None
            return "SUSTAINED_REVERSAL"
        return "REVERSAL_UNCONFIRMED"

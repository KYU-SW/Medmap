"""의사 기기(수신 쪽) 보조: MM2 중복 수신·시각 점검. 팀 의사 화면 규칙(같은 handoffId 또는 같은 contentDigest 는
한 번만 표시하고 알림, 다른 묶음은 앞의 것을 대체)을 Python 으로 옮긴 것. 메모리 전용, 저장 없음.

MM2 에는 만료 규칙이 없다(팀 규격). 그래서 여기서는 거부하지 않고 createdAt 기준 경과 시간·미래 시각만 보고한다.
8자리 제품 인계 코드(15분·1회용)는 서버 handoff_codes 가 따로 처리한다 — 두 방식을 같은 것으로 보지 않는다.
"""
from __future__ import annotations

from datetime import datetime, timezone

FUTURE_SKEW_S = 300


class HandoffReceiver:
    def __init__(self):
        self._current: tuple | None = None        # (handoffId, digest)

    def receive(self, handoff: dict) -> str:
        """'NEW' | 'DUPLICATE' | 'REPLACED'."""
        key = (handoff["handoffId"], handoff["contentDigest"])
        if self._current is not None and (key[0] == self._current[0] or key[1] == self._current[1]):
            return "DUPLICATE"
        outcome = "NEW" if self._current is None else "REPLACED"
        self._current = key
        return outcome


def freshness(handoff: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    created = datetime.fromisoformat(handoff["createdAt"].replace("Z", "+00:00"))
    age = (now - created).total_seconds()
    return {"age_s": int(age), "created_in_future": age < -FUTURE_SKEW_S, "expiry_rule": "NONE_IN_MM2_SPEC"}

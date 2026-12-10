"""시간 조건 계층(추상 합성 규칙 — 의학 기준 아님). 지식 extras['time_spec'] 로 주어지며 지식 내용 해시에 포함된다.

현재 구현(04·04A·04B·FIX)이 실제로 가진 시간 의존(코드 감사):
  - 정보 가용 시점(available_at·documented_at·corrected_at ≤ T)   → record_t 유효 사건 선택
  - 정정·철회가 알려지는 시점(정정 사건 가용·retracted_at ≤ T)     → record_t
  - eGFR·UACR 지속(달력 3개월): 관측 시각 사이 간격만 봄 — T 가 직접 들어가지 않음(유효 사건이 바뀔 때만 변함) → labs_v2
  - CURRENT/HISTORICAL 시간성: 사건에 고정된 표식 — T 와 무관
  - md04 규칙 조건에는 시간 연산이 없다. 유효기간·지속 기간·약물 적용 시간 같은 임상 시간 기준은 구현돼 있지 않다(만들지 않음).
알고리즘 검증용 추상 시간 조건(이번 추가):
  DURATION_SINCE_FIRST anchor h : anchor 의 첫 유효 PRESENT 관측 + h 시간 ≤ T → PRESENT, 그 전 ABSENT(다음 경계 = 첫 관측 + h)
  VALID_WITHIN_LAST   anchor h : 마지막 유효 PRESENT 관측 + h 시간 > T → PRESENT, 경계 시각부터 ABSENT(만료; 다음 경계 = 마지막 + h)
  anchor 사실이 FALSE → ABSENT, UNKNOWN·CONFLICT·관측 시각 없음 → UNCERTAIN. 그 밖 종류 → UNCERTAIN + supported=False(보수적 재평가 대상).
파생 시간 사건의 가용 시점 = 현재 상태가 시작된 시각(T 가 아니라 결정론적 — 같은 구간 안에서는 같은 내용).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from md04.patient import Event

TIME_RULE_VERSION = "timecond_t1@2026-11-26"
SUPPORTED = ("DURATION_SINCE_FIRST", "VALID_WITHIN_LAST")


def _avail_max(rec, ids):
    from .record_t import availability
    ts = [availability(rec._orig[i]) for i in ids if i in rec._orig]
    ts = [t for t in ts if isinstance(t, datetime)]
    return max(ts) if ts else None


@dataclass
class TimeState:
    literal: str
    status: str
    parents: tuple
    next_boundary: datetime | None
    supported: bool
    reason: str
    since: datetime | None = None          # 현재 상태가 시작된(알려진) 시각 — 파생 사건의 가용 시점


def evaluate(rec, spec: list) -> dict:
    out = {}
    for s in spec or ():
        lit, kind, a = s["literal"], s.get("kind"), s.get("anchor")
        f = rec.fact(a) if a else None
        if kind not in SUPPORTED:
            ids = tuple(f.events) if f else ()
            out[lit] = TimeState(lit, "UNCERTAIN", ids, None, False, f"UNSUPPORTED_TIME_OP:{kind}", _avail_max(rec, ids))
            continue
        h = timedelta(hours=float(s["hours"]))
        if f.value == "FALSE":
            ids = tuple(f.events)
            out[lit] = TimeState(lit, "ABSENT", ids, None, True, "ANCHOR_ABSENT", _avail_max(rec, ids))
            continue
        anc = _anchors(rec, a)
        if f.value != "TRUE" or not anc:
            ids = tuple(f.events)
            out[lit] = TimeState(lit, "UNCERTAIN", ids, None, True, f"ANCHOR_{f.value}_OR_NO_TIME", _avail_max(rec, ids))
            continue
        ids = tuple(sorted(e.event_id for e in anc))
        av = _avail_max(rec, ids)
        if kind == "DURATION_SINCE_FIRST":
            b = min(e.observed_at for e in anc) + h
            out[lit] = TimeState(lit, "PRESENT", ids, None, True, f"SINCE_FIRST>={s['hours']}h", max(b, av)) if rec.as_of >= b else \
                TimeState(lit, "ABSENT", ids, b, True, f"SINCE_FIRST<{s['hours']}h", av)
        else:
            b = max(e.observed_at for e in anc) + h
            out[lit] = TimeState(lit, "PRESENT", ids, b, True, f"WITHIN_LAST<{s['hours']}h", av) if rec.as_of < b else \
                TimeState(lit, "ABSENT", ids, None, True, f"EXPIRED>={s['hours']}h", max(b, av))
    return out


def derived_events(rec, states: dict) -> list:
    out = []
    for lit, st in sorted(states.items()):
        if not st.parents:
            continue                                      # 앵커 기록 자체가 없음 → 사건 만들지 않음(NOT_IN_RECORD)
        out.append(Event(f"TIME:{lit}:{'+'.join(st.parents)}", rec.patient_id, lit, st.status, kind="FINDING",
                         observed_at=None, available_at=st.since,
                         provenance=(("parents", ",".join(st.parents)), ("rule", TIME_RULE_VERSION), ("time_reason", st.reason),
                                     ("supported", str(st.supported)), ("derived_evidence_id", f"TIME:{lit}"))))
    return out


def _anchors(rec, concept):
    return [e for e in rec._index.get(concept, ()) if e.status == "PRESENT" and isinstance(e.observed_at, datetime)]

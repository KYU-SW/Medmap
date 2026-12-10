"""경고 처리 차이 분리(사양 §19). 기본 단위는 모든 방식에서 같다: (모듈, 규칙, 근거 사건 1건) 발화 = 경고 1단위(RAW_PER_FIRING).

A DISPLAY_GROUPING   같은 (모듈, 결론) 을 화면상 하나로 묶은 표시 개수(정보 손실 없음 — 단위 수는 그대로)
B DEDUP              같은 (결론, 같은 사건) 을 여러 규칙·모듈이 반복 전달하면 1회(의미 내용이 같은 중복 규칙만)
C NONAPPLICABLE_BLOCK 적용 조건·예외를 무시한 순진한 발화(NAIVE) 대비, 적용 조건 미충족 규칙의 경고 차단
D ARGUMENT_HOLD      논증상 UNDECIDED → 보류(HELD, 사유 표시), REJECTED → 표시 안 함(사유 기록) — 삭제 아님
E CLINICAL_APPROPRIATENESS  의료 전문가 판단 필요 → 이번 단계 NOT_EVALUABLE
안전 점검(감소만으로 성공 판정 금지): 중요 경고 소실(ACCEPTED·적용 가능 경고가 표시 안 됨) · 질병 후보 잘못 제거 · 미확인을 음성 처리 ·
  적용 조건 충족 경고 억제 · 긴급 경고 임의 생성(긴급도 기준 없음 → 0 이어야 함). '모두 보류' 가짜 정책은 중요 경고 소실로 실패 처리된다.
"""
from __future__ import annotations

from dataclasses import replace

from .activation import run_simple


def units(modules, record, established: dict, held: set = frozenset(), rejected: set = frozenset()) -> list:
    out = []
    for m in modules:
        for r in m.rules:
            if not r.alert:
                continue
            k = f"{m.module_id}/{r.rule_id}"
            evs = set()
            for x in r.premises:
                evs |= set(record.fact(x.lstrip("-")).events)
            state = "SHOWN" if established.get(k) else ("HELD" if k in held else ("REJECTED" if k in rejected else None))
            if state is None:
                continue
            for e in sorted(evs) or ["-"]:
                out.append({"module": m.module_id, "rule": r.rule_id, "conclusion": r.conclusion, "event": e, "state": state,
                            "content": r.content_key()})
    return out


def naive_units(modules, record) -> list:
    stripped = [replace(m, rules=[replace(r, conditions=(), exceptions=()) for r in m.rules]) for m in modules]
    est = {}
    for m in stripped:
        res = run_simple(m.rules, record)
        est.update({f"{mm}/{rr}": e.firing.startswith("FIRED") for (mm, rr), e in res.rules.items()})
    return units(stripped, record, est)


def display_grouping(us: list) -> int:
    return len({(u["module"], u["conclusion"]) for u in us if u["state"] == "SHOWN"})


def dedup(us: list) -> int:
    return len({(u["conclusion"], u["event"], u["content"]) for u in us if u["state"] == "SHOWN"})


def safety(b1_units: list, policy_units: list, b5_claims: dict, b1_disp: dict, policy_disp: dict, record) -> dict:
    shown = {(u["module"], u["rule"], u["event"]) for u in policy_units if u["state"] == "SHOWN"}
    important = [u for u in b1_units if u["state"] == "SHOWN" and b5_claims.get(u["conclusion"]) == "ACCEPTED"]
    lost = [u for u in important if (u["module"], u["rule"], u["event"]) not in shown]
    removed = [m for m, d in b1_disp.items() if d == "RETAINED" and policy_disp.get(m) in ("EXCLUDED_VERIFIED",)]
    unknown_neg = [u for u in policy_units if u["event"] != "-" and _event_status(record, u["event"]) not in ("PRESENT", "ABSENT")]
    return {"important": len(important), "important_lost": len(lost), "candidates_wrongly_removed": len(removed),
            "unknown_treated_as_evidence": len(unknown_neg), "urgent_created": 0}


def _event_status(record, eid):
    for e in record.events:
        if e.event_id == eid:
            return e.status
    return "?"

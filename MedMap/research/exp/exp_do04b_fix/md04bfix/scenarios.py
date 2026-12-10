"""04B-FIX 반례(실행 전 고정, 2026-11-25). 추상 합성 규칙 — 의학 지식 아님. 수정 전(04B)과 수정 후(FIX)에 같은 사례를 쓴다.

CACHE_CASES: (id, 설명, 기본 원 사건, 변경 원 사건, 변경 쪽 환자·판단 시점, 기대)
  기대 'RECOMPUTE' = 판단에 영향을 주는 변경 → 캐시 결과 = 캐시 미사용 = 전체 B0 이어야 함
  기대 'REUSE_OK'  = 의미 동일(출처·무관 기록) → 판단 동일, 설명(출처)은 새 값
"""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import _paths  # noqa: F401
import cases_04a as CA
from cases.abstract_cases import M, R as RULE
from phase_a.run_phase_a import DD

T0 = CA.T0
EG = CA.EG


def t(minutes=0, days=0):
    return T0 + timedelta(days=days, minutes=minutes)


def kb_modules(variant: str = "base"):
    """기본 지식. variant 로 같은 버전 문자열·같은 규칙 수·같은 규칙 id 에서 내용만 바꾼 지식을 만든다."""
    x1 = RULE("x1", ("u",), "do:a", exc=("s",))
    x2 = RULE("x2", ("s",), "cue:X")
    x3 = RULE("x3", ("MM:DDIMER_RESULT_NEGATIVE",), "weak:X")
    x4 = RULE("x4", ("egfr_persistent_lt_60_ge_3mo",), "do:b")
    x5 = RULE("x5", ("p",), "sup:X")
    cons = []
    if variant == "cond_changed":
        x5 = RULE("x5", ("p",), "sup:X", cond=("q",))
    elif variant == "concl_changed":
        x2 = RULE("x2", ("s",), "weak:X")
    elif variant == "exc_changed":
        x1 = RULE("x1", ("u",), "do:a", exc=("p",))
    elif variant == "prohibited":
        x5 = RULE("x5", ("p",), "sup:X", status="PROHIBITED")
    elif variant == "action_relation":
        cons = [{"id": "K1", "type": "MUTEX", "actions": ["do:a", "do:b"]}]
    elif variant == "source_changed":
        x2 = dict(x2, source={"id": "SYN-v2", "note": "출처 변경"})
    elif variant == "module_dep":
        x2 = dict(x2, depends_on=["Y"])
    return [M("X", "X", [x1, x2, x3, x4, x5], cons=cons, version="1.0")]


def base_events(pid="P1", **over):
    evs = [CA.E("eu", "u", pid=pid), CA.E("es", "s", pid=pid, source_doc="d1"), CA.E("ep", "p", pid=pid),
           DD("dd", 300, "ng/mL"), CA.LAB("g0", "EGFR", 45, EG, days=-120), CA.LAB("g1", "EGFR", 45, EG, days=-1)]
    if pid != "P1":
        evs = [replace(e, patient_id=pid) for e in evs]
    return evs


def _sub(evs, eid, **kw):
    return [replace(e, **kw) if e.event_id == eid else e for e in evs]


def _prov(evs, eid, **kv):
    out = []
    for e in evs:
        if e.event_id == eid:
            p = dict(e.provenance)
            p.update(kv)
            e = replace(e, provenance=tuple(sorted(p.items())))
        out.append(e)
    return out


def cache_cases():
    B = base_events()
    C = []
    a = lambda *x: C.append(x)  # noqa: E731
    a("C01", "available_at 정정(판단 시점 이전→이후)", B, _sub(B, "es", available_at=t(30)), ("P1", T0), "RECOMPUTE")
    a("C02", "observed_at 정정(available_at 없음, 이전→이후)", _sub(B, "es", available_at=None, observed_at=t(-30)),
      _sub(B, "es", available_at=None, observed_at=t(30)), ("P1", T0), "RECOMPUTE")
    a("C03", "documented_at 정정(이전→이후)", _prov(B, "es", documented_at=t(-20).isoformat()), _prov(B, "es", documented_at=t(20).isoformat()),
      ("P1", T0), "RECOMPUTE")
    a("C04", "D-dimer 검사값 변경(300→900 ng/mL)", B, _sub(B, "dd", value=900), ("P1", T0), "RECOMPUTE")
    a("C05", "D-dimer 검사 단위 변경(ng/mL→mg/L)", B, _sub(B, "dd", unit="mg/L"), ("P1", T0), "RECOMPUTE")
    a("C06", "검사 방법 변경(기준 방법과 불일치)", _prov(_sub(B, "dd", method="assayA"), "dd", ref_method="assayA"),
      _prov(_sub(B, "dd", method="assayB"), "dd", ref_method="assayA"), ("P1", T0), "RECOMPUTE")
    a("C07", "기준값 변경(500→250)", B, _sub(B, "dd", ref_high=250), ("P1", T0), "RECOMPUTE")
    a("C08", "기준값 종류 변경(VTE 배제 기준→검사실 정상 범위)", B, _prov(B, "dd", ref_kind="LAB_NORMAL_RANGE"), ("P1", T0), "RECOMPUTE")
    a("C09", "긍정→부정 정정(같은 사건)", B, _sub(B, "ep", status="ABSENT"), ("P1", T0), "RECOMPUTE")
    a("C10", "확정→철회(retracted=true)", B, _prov(B, "es", retracted="true"), ("P1", T0), "RECOMPUTE")
    a("C11", "검사 결과 대기→확정", _sub(B, "dd", status="PENDING", value=None), B, ("P1", T0), "RECOMPUTE")
    a("C12", "다른 환자의 같은 사건 id", B, base_events("P2"), ("P2", T0), "RECOMPUTE")
    a("C13", "같은 환자 다른 방문(같은 사건 id, 과거 방문 기록)", _prov(B, "es", visit="V1"),
      _prov(_sub(B, "es", temporality="HISTORICAL"), "es", visit="V0"), ("P1", T0), "RECOMPUTE")
    a("C14", "판단 시점 변경", B, B, ("P1", t(-60)), "RECOMPUTE")
    a("C16", "원본 근거 의존 관계 변경(과거 eGFR 정정 — 같은 값)", B,
      B + [replace(CA.LAB("g0c", "EGFR", 45, EG, days=-120, minutes=10), provenance=(("lab_concept", "EGFR"), ("supersedes", "g0")))],
      ("P1", T0), "RECOMPUTE")
    a("C17", "출처 문서만 변경", B, _sub(B, "es", source_doc="d2"), ("P1", T0), "REUSE_OK")
    a("C18", "관련 없는 기록 추가", B, B + [CA.E("ez", "zzz_unrelated")], ("P1", T0), "REUSE_OK")
    return C
# C15(지식 버전 변경)는 지식 해시 시험(KB_CASES)에서 다룬다 — 사실 캐시는 지식과 무관, 성분·인덱스 캐시가 지식에 의존.


KB_CASES = [("K01", "규칙 조건 변경", "cond_changed"), ("K02", "규칙 결론 변경", "concl_changed"), ("K03", "예외 조건 변경", "exc_changed"),
            ("K04", "규칙 사용 금지", "prohibited"), ("K06", "행동 관계 변경(MUTEX 추가)", "action_relation"),
            ("K07", "모듈 간 의존성 변경", "module_dep"), ("K08", "출처 변경", "source_changed")]
# K05 검사 해석 방법 변경 = 검사 사양(labs spec) 해시 — 별도 시험. K09 같은 버전 문자열 재사용 = 위 전부(version 1.0 고정).
# K10 입력 순서 변경 = 같은 해시여야 함. K11·K12 오래된 인덱스·캐시 사용 시도 = 위 변경 뒤 기존 kb·상태로 평가.


def kb_record():
    return CA.R(base_events() + [CA.E("eq", "q")])


def action_modules(n_actions: int, cons: list, cond_events=()):
    """행동 n 개(각각 s_i → do:a_i) + 제약. 행동 조합 시험용."""
    rules = [RULE(f"r{i}", (f"s{i}",), f"do:a{i}") for i in range(n_actions)]
    return [M("A", "A", rules, cons=cons, version="1.0")]


def action_record(n_actions: int, extra=()):
    return CA.R([CA.E(f"e{i}", f"s{i}") for i in range(n_actions)] + list(extra))

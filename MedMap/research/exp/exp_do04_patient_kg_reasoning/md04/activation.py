"""규칙 적용 가능성(활성) 분류 + 3값 전방 추론(단순 규칙 기반 기준선: 04-B1~B3).

값: T(참) / F(거짓) / U(미확인) / C(기록 충돌).
규칙 활성(적용 조건·지식 상태 기준 — 전제 충족과 분리):
  DEPRECATED   지식 버전상 사용 중단
  PROHIBITED   출처·안전 정책상 추론 사용 금지
  INACTIVE     적용 조건 F, 또는 참조 전용 정책, 또는 출처 있는 예외 T  → 실행 그래프에서 제외(원본 지식은 유지, 이유 기록)
  PENDING      적용 조건 U(정보 부족)  → 보류 경로로 유지
  CONFLICT     적용 조건에 기록 충돌(C)
  ACTIVE       적용 조건 모두 T
발화(전제 기준): FIRED(전제 모두 T) / FIRED_CONFLICT(전제에 C) / NOT_FIRED_FALSE / NOT_FIRED_UNKNOWN.
파생 literal 의 F 판정: 그 literal 을 결론으로 하는 규칙이 모두 '발화 불가'(전제·조건 중 F, 또는 예외 T)이고 사실도 아니면 F
(파생 중간 literal 에 한정한 실패-부정. 환자 사실 개념에는 쓰지 않는다 — 미기록 사실은 U 로 남는다).
순환 규칙(p→q, q→p)은 근거 사실 없이 T 가 되지 않는다(U 유지).
복잡도: 규칙 r, 반복 ≤ 파생 literal 수 L → O(r·L·k)(k = 규칙당 literal 수).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .model import Rule, atom, is_neg, neg

V_RANK = {"F": 0, "C": 1, "U": 2, "T": 3}


def conj(vals) -> str:
    vals = list(vals)
    if not vals:
        return "T"
    if "F" in vals:
        return "F"
    if "C" in vals:
        return "C"
    if "U" in vals:
        return "U"
    return "T"


@dataclass
class RuleEval:
    rule_id: str
    module_id: str
    activation: str
    firing: str
    reason: str = ""
    unmet: tuple = ()
    missing: tuple = ()         # 전제·조건 중 U 인 literal
    conflict: tuple = ()
    exception_unverified: tuple = ()


@dataclass
class SimpleResult:
    values: dict = field(default_factory=dict)          # literal → T/F/U/C
    reasons: dict = field(default_factory=dict)         # literal → 사유
    rules: dict = field(default_factory=dict)           # (module, rule_id) → RuleEval
    derived_by: dict = field(default_factory=dict)      # literal → [(module, rule_id)]
    iterations: int = 0


class FactView:
    """L1 사실 조회. 환자 사실 개념만 PatientRecord 에서 읽는다(파생 literal 은 run_simple 이 관리)."""

    def __init__(self, record):
        self.record = record

    def base(self, lit: str):
        fs = self.record.fact(atom(lit))
        v = {"TRUE": "T", "FALSE": "F", "UNKNOWN": "U", "CONFLICT": "C"}[fs.value]
        if is_neg(lit):
            v = {"T": "F", "F": "T"}.get(v, v)
        return v, fs.reason


def run_simple(rules: list, record, max_iter: int = 1000) -> SimpleResult:
    """rules 전체를 한 추론 공간으로 본다(모듈 분리 여부는 호출자가 rules 를 나눠서 결정)."""
    usable = [r for r in rules if r.status == "ACTIVE" and r.kind != "CONTEXT"]
    fv = FactView(record)
    res = SimpleResult()
    vals: dict = {}

    def val(lit: str) -> str:
        """사실 우선. 사실이 U 이면 파생값. 사실(T/F)과 파생값이 반대면 C(충돌 — 어느 쪽도 고르지 않음)."""
        f = fv.base(atom(lit))[0]
        d = vals.get(atom(lit))
        if f == "U" and d is not None:
            v = d
        elif d in ("T", "F") and f in ("T", "F") and d != f:
            v = "C"
        else:
            v = f
        if is_neg(lit):
            v = {"T": "F", "F": "T"}.get(v, v)
        return v
    changed, it = True, 0
    while changed and it < max_iter:
        changed, it = False, it + 1
        can_fire: dict = {}
        for r in usable:
            pc = conj([val(x) for x in r.premises] + [val(x) for x in r.conditions])
            exc = [val(x) for x in r.exceptions]
            blocked = "T" in exc
            a, positive = atom(r.conclusion), not is_neg(r.conclusion)
            if not blocked and pc in ("T", "C"):
                newv = ("T" if pc == "T" else "C") if positive else ("F" if pc == "T" else "C")
                cur = vals.get(a)
                if cur is None or cur == "U":
                    vals[a] = newv
                    changed = True
                elif cur != newv and cur != "C":
                    vals[a] = "C"                           # 같은 literal 에 T 와 F 가 동시에 도출 = 충돌(해결하지 않음)
                    changed = True
            if not blocked and pc != "F":
                can_fire[a] = True
            else:
                can_fire.setdefault(a, False)
        for a, cf in can_fire.items():                       # 실패-부정(파생 literal 만 — 환자 사실이 있는 개념은 제외)
            if not cf and a not in vals and fv.base(a)[1] == "NOT_IN_RECORD":
                vals[a] = "F"
                res.reasons[a] = "NO_APPLICABLE_RULE"
                changed = True
    res.iterations = it
    res.values = dict(vals)
    # 규칙별 분류
    for r in rules:
        res.rules[(r.module_id, r.rule_id)] = classify(r, val)
        if res.rules[(r.module_id, r.rule_id)].firing.startswith("FIRED"):
            res.derived_by.setdefault(r.conclusion, []).append((r.module_id, r.rule_id))
    res._val = val  # type: ignore[attr-defined]
    return res


def classify(r: Rule, val) -> RuleEval:
    if r.status == "DEPRECATED":
        return RuleEval(r.rule_id, r.module_id, "DEPRECATED", "NOT_EVALUATED", "KNOWLEDGE_DEPRECATED")
    if r.status == "PROHIBITED":
        return RuleEval(r.rule_id, r.module_id, "PROHIBITED", "NOT_EVALUATED", "PROHIBITED_BY_SOURCE_OR_POLICY")
    if r.status == "REFERENCE_ONLY":
        return RuleEval(r.rule_id, r.module_id, "INACTIVE", "NOT_EVALUATED", "REFERENCE_ONLY_POLICY")
    if r.kind == "CONTEXT":
        return RuleEval(r.rule_id, r.module_id, "ACTIVE", "CONTEXT", "KNOWLEDGE_CONTEXT")
    cv = {c: val(c) for c in r.conditions}
    ev = {x: val(x) for x in r.exceptions}
    exc_true = tuple(x for x, v in ev.items() if v == "T")
    exc_unk = tuple(x for x, v in ev.items() if v in ("U", "C"))
    cc = conj(cv.values())
    if exc_true:
        act, why = "INACTIVE", "EXCEPTION_MET:" + ",".join(exc_true)
    elif cc == "F":
        act, why = "INACTIVE", "CONDITION_FALSE"
    elif cc == "C":
        act, why = "CONFLICT", "CONDITION_RECORD_CONFLICT"
    elif cc == "U":
        act, why = "PENDING", "CONDITION_UNKNOWN"
    else:
        act, why = "ACTIVE", ""
    pv = {p: val(p) for p in r.premises}
    pc = conj(pv.values())
    if act in ("INACTIVE",):
        firing = "NOT_FIRED_INAPPLICABLE"
    elif act in ("PENDING",):
        firing = "NOT_FIRED_PENDING"
    else:
        firing = {"T": "FIRED", "C": "FIRED_CONFLICT", "F": "NOT_FIRED_FALSE", "U": "NOT_FIRED_UNKNOWN"}[pc] if act == "ACTIVE" else (
            "FIRED_CONFLICT" if pc in ("T", "C") else "NOT_FIRED_" + {"F": "FALSE", "U": "UNKNOWN"}[pc])
    return RuleEval(r.rule_id, r.module_id, act, firing, why,
                    unmet=tuple(c for c, v in cv.items() if v == "F"),
                    missing=tuple(x for x, v in list(cv.items()) + list(pv.items()) if v == "U"),
                    conflict=tuple(x for x, v in list(cv.items()) + list(pv.items()) if v == "C"),
                    exception_unverified=exc_unk)


def run_per_module(modules: list, record) -> dict:
    """기존 방식: 모듈마다 독립 추론(다른 모듈 파생값을 보지 않는다)."""
    return {m.module_id: run_simple(list(m.rules), record) for m in modules}


__all__ = ["run_simple", "run_per_module", "classify", "conj", "RuleEval", "SimpleResult", "neg"]

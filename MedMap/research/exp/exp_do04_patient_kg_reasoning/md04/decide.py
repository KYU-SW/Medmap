"""질병 단위 판단 상태(03A core.py 상태 정의를 그대로 따른다 — 의미 변경 없음).

입력은 '어떤 결론 literal 이 성립했는가'(단순 규칙: 발화, 논증: ACCEPTED/UNDECIDED)뿐이라 B1~B6 이 같은 함수를 쓴다.
CONFLICT > SUPPORTED > EXCLUDED(검증 배제 규칙만 — 현재 지식에 없음) > WEAKENED > UNKNOWN(지식 없음) > NOT_APPLICABLE > UNKNOWN
추가 처분(B5·B6): 약화·지지 주장이 논증상 UNDECIDED 이면 HELD_FOR_REVIEW(자동 판단 대신 검토 요청) — 상태는 바꾸지 않고 review 로만 표시.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SUPPORT_PREFIX = ("cue:", "sup:", "rec:")
DECISION_KNOWLEDGE = ("cue:", "sup:", "weak:", "expl:")


@dataclass
class DiseaseDecision:
    module_id: str
    disease: str
    status: str
    reasons: tuple = ()
    support_rules: tuple = ()
    weakening_rules: tuple = ()
    pending_rules: tuple = ()
    inactive_rules: tuple = ()
    review_required: bool = False
    hypothesis_origins: tuple = ()     # 판단에 가설(H1/H2) 이 들어갔으면 그 출처
    held: tuple = ()                   # 논증 UNDECIDED 로 보류된 주장


def _target(conclusion: str, D: str) -> bool:
    return conclusion in (f"cue:{D}", f"sup:{D}", f"rec:{D}", f"weak:{D}") or conclusion.startswith(f"expl:{D}:")


def decide(module, evals: dict, established: dict, conflict_lits: set = frozenset(), held: set = frozenset(),
           hyp_origins: tuple = ()) -> DiseaseDecision:
    """evals: (module, rule_id) → RuleEval. established: rule_id → True(결론 성립에 쓰임). conflict_lits: 기록 충돌로 발화한 규칙 id."""
    D = module.disease_concept
    sup, weak, pend, inact, conflict = [], [], [], [], []
    has_k = any(r.status == "ACTIVE" and r.kind != "CONTEXT" and r.conclusion.startswith(DECISION_KNOWLEDGE) and _target(r.conclusion, D)
                for r in module.rules)
    any_active = False
    for r in module.rules:
        if not _target(r.conclusion, D):
            continue
        e = evals.get((module.module_id, r.rule_id))
        if e is None:
            continue
        if r.status == "ACTIVE" and r.conclusion.startswith(DECISION_KNOWLEDGE) and e.activation == "ACTIVE":
            any_active = True
        if e.activation == "PENDING":
            pend.append(r.rule_id)
        elif e.activation in ("INACTIVE", "PROHIBITED", "DEPRECATED"):
            inact.append(r.rule_id)
        if not established.get(r.rule_id):
            continue
        if r.rule_id in conflict_lits:
            conflict.append(r.rule_id)
        if r.conclusion.startswith(SUPPORT_PREFIX):
            sup.append(r.rule_id)
        elif r.conclusion.startswith("weak:"):
            weak.append(r.rule_id)
    reasons: list = []
    if conflict or (sup and weak):
        status = "CONFLICT"
        reasons = [f"CONFLICTING_RECORDS:{x}" for x in conflict] + (["SUPPORT_AND_APPLICABLE_WEAKENING"] if sup and weak else [])
    elif sup:
        status, reasons = "SUPPORTED", [f"SUPPORT:{x}" for x in sup]
    elif weak:
        status, reasons = "WEAKENED", [f"APPLICABLE_WEAKENING:{x}" for x in weak] + ["WEAKENED_NOT_EXCLUDED"]
    elif not has_k:
        status, reasons = "UNKNOWN", ["NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE"]
    elif not any_active:
        status, reasons = "NOT_APPLICABLE", ["ALL_DECISION_RULES_PRECONDITION_UNMET(≠부재)"]
    else:
        status, reasons = "UNKNOWN", ["NO_DECISION_EVIDENCE_ESTABLISHED"]
    review = status == "CONFLICT" or bool(held)
    if status == "SUPPORTED" and any(module.rule(x).conclusion.startswith(("cue:", "sup:")) for x in sup):
        review = True
    return DiseaseDecision(module.module_id, D, status, tuple(reasons), tuple(sup), tuple(weak), tuple(pend), tuple(inact), review,
                           tuple(sorted(set(hyp_origins))), tuple(sorted(held)))


@dataclass
class Disposition:
    """통합 후 처분(03A M2 처분 어휘 재사용). 삭제(EXCLUDED_VERIFIED)는 검증 배제 규칙뿐."""
    module_id: str
    disposition: str
    status: str
    extra: dict = field(default_factory=dict)


def disposition(d: DiseaseDecision) -> str:
    return {"SUPPORTED": "RETAINED", "CONFLICT": "RETAINED", "EXCLUDED": "EXCLUDED_VERIFIED", "WEAKENED": "HELD_WEAKENED",
            "NOT_APPLICABLE": "NOT_APPLICABLE"}.get(d.status, "NO_KNOWLEDGE" if "NO_DIAGNOSTIC_KNOWLEDGE_IN_MODULE" in d.reasons else "HELD_UNKNOWN")

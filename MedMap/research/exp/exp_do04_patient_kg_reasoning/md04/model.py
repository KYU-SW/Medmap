"""일반 규칙 지식 표현(INTERFACES.md §3). 질병 모듈 = 규칙 + 제약 + 출처 + 버전.

literal: 'x' 또는 '-x'(부정). 행동 권고 'do:<action>', 진단 방향 'cue:<D>'(검토 단서)·'sup:<D>'(지지)·'weak:<D>'(약화)·
'expl:<D>:<finding>'(설명 범위)·'risk:<D>'(위험요인 맥락)·'state:<S>'(질병 상태 활성)·'applicable:<rule>'(규칙 적용 가능성, undercut 대상).
진단 결론과 행동 결론을 구분한다: 'do:' 만 제약조건의 변수가 된다(질병 후보는 제약으로 지우지 않는다).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

RULE_KINDS = ("STRICT", "DEFEASIBLE", "CONTEXT")
KNOWLEDGE_STATUS = ("ACTIVE", "PROHIBITED", "DEPRECATED", "REFERENCE_ONLY")
CONSTRAINT_TYPES = ("MUTEX", "REQUIRES", "FORBIDDEN_IF")
DECISION_PREFIXES = ("cue:", "sup:", "weak:")


def neg(lit: str) -> str:
    return lit[1:] if lit.startswith("-") else "-" + lit


def atom(lit: str) -> str:
    return lit[1:] if lit.startswith("-") else lit


def is_neg(lit: str) -> bool:
    return lit.startswith("-")


def applicable(rule_id: str) -> str:
    return f"applicable:{rule_id}"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    module_id: str
    kind: str
    premises: tuple = ()
    conditions: tuple = ()
    conclusion: str = ""
    exceptions: tuple = ()          # 만족(TRUE)되면 규칙 적용 자체를 막는다(undercut). 출처 필수
    priority_over: tuple = ()       # 출처 있는 우선순위만
    status: str = "ACTIVE"
    source: tuple = ()              # ((key, value), ...) — 해시 가능
    depends_on: tuple = ()
    origin: str = ""                # 원 지식 id(예: 01B relation_id)
    alert: bool = False             # 이 규칙 발화가 경고 단위가 되는가(모듈 선언)
    priority_source: str = ""       # priority_over 의 출처 위치

    def __post_init__(self):
        if self.kind not in RULE_KINDS:
            raise ValueError(f"{self.rule_id}: kind {self.kind}")
        if self.status not in KNOWLEDGE_STATUS:
            raise ValueError(f"{self.rule_id}: status {self.status}")
        if self.priority_over and not self.priority_source:
            raise ValueError(f"{self.rule_id}: 출처 없는 우선순위 금지")
        if self.exceptions and not self.source:
            raise ValueError(f"{self.rule_id}: 출처 없는 예외 금지")

    def content_key(self) -> tuple:
        """중복 규칙 판별용(출처·id 제외 의미 내용)."""
        return (self.kind, tuple(sorted(self.premises)), tuple(sorted(self.conditions)), self.conclusion, tuple(sorted(self.exceptions)))

    def src(self) -> dict:
        return dict(self.source)


@dataclass(frozen=True)
class Constraint:
    cid: str
    module_id: str
    ctype: str
    actions: tuple                  # 'do:x' 들
    condition: tuple = ()           # FORBIDDEN_IF·REQUIRES 조건 literal
    source: tuple = ()

    def __post_init__(self):
        if self.ctype not in CONSTRAINT_TYPES:
            raise ValueError(self.ctype)
        if not self.source:
            raise ValueError(f"{self.cid}: 출처 없는 강제 제약 금지")
        if any(not a.lstrip("-").startswith("do:") for a in self.actions):
            raise ValueError(f"{self.cid}: 제약 변수는 행동(do:)만 — 질병 후보를 제약으로 지우지 않는다")


@dataclass
class Module:
    module_id: str
    version: str
    disease_concept: str
    rules: list = field(default_factory=list)
    constraints: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    scope: str = ""
    concept_map: dict = field(default_factory=dict)        # 로컬 개념 → 표준 id(EXACT 정렬용)
    concept_relations: list = field(default_factory=list)  # (a, BROADER|NARROWER|RELATED, b) — 병합하지 않고 보존
    meta: dict = field(default_factory=dict)               # 발행일·적용 범위·변경 이력·의존·테스트·검증 상태
    synthetic: bool = False                                # 추상 합성 규칙(의학 지식 아님)

    def khash(self) -> str:
        payload = {"id": self.module_id, "v": self.version, "rules": sorted(json.dumps(asdict(r), sort_keys=True, default=list) for r in self.rules),
                   "cons": sorted(json.dumps(asdict(c), sort_keys=True, default=list) for c in self.constraints),
                   "map": sorted(self.concept_map.items()), "rel": sorted(map(tuple, self.concept_relations))}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def rule(self, rid: str) -> Rule:
        for r in self.rules:
            if r.rule_id == rid:
                return r
        raise KeyError(rid)


def _tup(v):
    if v is None:
        return ()
    if isinstance(v, (list, tuple)):
        return tuple(v)
    return (v,)


def _src(d) -> tuple:
    if not d:
        return ()
    return tuple(sorted((str(k), json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v) for k, v in dict(d).items()))


def module_from_dict(d: dict, synthetic: bool | None = None) -> Module:
    mid = d["module_id"]
    rules = []
    for r in d.get("rules", []) or []:
        rules.append(Rule(rule_id=r["id"], module_id=mid, kind=r.get("kind", "DEFEASIBLE"), premises=_tup(r.get("premises")),
                          conditions=_tup(r.get("conditions")), conclusion=r["conclusion"], exceptions=_tup(r.get("exceptions")),
                          priority_over=_tup(r.get("priority_over")), status=r.get("status", "ACTIVE"), source=_src(r.get("source")),
                          depends_on=_tup(r.get("depends_on")), origin=r.get("origin", ""), alert=bool(r.get("alert", False)),
                          priority_source=r.get("priority_source", "")))
    cons = [Constraint(cid=c["id"], module_id=mid, ctype=c["type"], actions=_tup(c.get("actions")), condition=_tup(c.get("condition")),
                       source=_src(c.get("source"))) for c in d.get("constraints", []) or []]
    return Module(module_id=mid, version=str(d.get("version", "0")), disease_concept=d.get("disease_concept", ""), rules=rules,
                  constraints=cons, sources=list(d.get("source_guidelines", []) or []), scope=d.get("scope", ""),
                  concept_map=dict(d.get("concept_map", {}) or {}), concept_relations=[tuple(x) for x in d.get("concept_relations", []) or []],
                  meta=dict(d.get("meta", {}) or {}), synthetic=bool(d.get("synthetic", False) if synthetic is None else synthetic))


def load_module_yaml(path: Path) -> Module:
    import yaml
    return module_from_dict(yaml.safe_load(Path(path).read_text(encoding="utf-8")))

"""BASE-05 가설 차단 강화(BASE-04 separate_hypothesis_states 의 잔여 결함 수정 — 원 함수는 그대로 두고 새 함수로).

BASE-04 함수의 한계(재현: repro/repro_base04_defects.py D7):
  ① 의사 가설(hyp:*)을 '직접' 전제로 쓰는 규칙이 만든 상태만 잡는다 — 그 상태에서 다시 파생된 상태(여러 규칙을 거친 간접 경로)는 놓친다.
  ② 진단 지지·원인 설명(expl·sup·cue·rec·weak)만 막고 중증도(sev:·CX06)·위험 맥락(risk:·CX08)은 가설 상태를 조건으로 그대로 쓴다.
수정 원칙: 가설은 '검토 대상 선택'(do:·-do:·info·noinfo·testcond — 검사·확인 권고)에만 쓴다. 그 밖의 결론(지지·설명·중증도·위험·공존·비특이·
근거 기반 상태)은 가설 의존 literal 을 전제·조건(부정 포함)으로 쓸 수 없다 → '<literal>:EVIDENCE_BASED'(가설 경로로는 만들어지지 않는 literal)로 치환.
가설 의존(tainted) = 고정점: 그 literal 을 만드는 규칙 '모두'가 hyp:* 또는 가설 의존 literal 을 전제·조건으로 가짐.
상태(state:) 규칙: 결론 자체가 가설 의존이면(순수 가설 사슬 — 검토 대상 선택용 표시) 유지, 결론이 근거로도 만들어질 수 있는 상태면
가설 의존 전제를 치환(가설이 근거 기반 상태로 '세탁'되는 것 차단). 원 규칙 id 유지, 바꾼 내역 반환."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

REVIEW_ONLY_PREFIX = ("do:", "-do:", "info:", "noinfo:", "testcond:")
SUFFIX = ":EVIDENCE_BASED"


def _base(x: str) -> str:
    return x[1:] if x.startswith("-") else x


def _is_hyp(x: str) -> bool:
    return _base(x).startswith("hyp:")


def tainted_literals(rules) -> set:
    prod = defaultdict(list)
    for r in rules:
        prod[r.conclusion].append(r)
    tainted: set = set()
    changed = True
    while changed:
        changed = False
        for lit, rs in prod.items():
            if lit in tainted or lit.startswith(REVIEW_ONLY_PREFIX):
                continue
            if all(any(_is_hyp(x) or _base(x) in tainted for x in tuple(r.premises) + tuple(r.conditions)) for r in rs):
                tainted.add(lit)
                changed = True
    return tainted


def guard(mods):
    """반환 (새 모듈 목록, 보고 dict)."""
    rules = [r for m in mods for r in m.rules]
    tainted = tainted_literals(rules)
    changed, out = [], []
    for m in mods:
        new_rules = []
        for r in m.rules:
            used = {_base(x) for x in tuple(r.premises) + tuple(r.conditions) + tuple(r.exceptions)} & tainted
            concl = r.conclusion
            keep = concl.startswith(REVIEW_ONLY_PREFIX) or (concl.startswith("state:") and concl in tainted)
            if used and not keep:
                def sub(xs):
                    return tuple((("-" if x.startswith("-") else "") + _base(x) + SUFFIX) if _base(x) in tainted else x for x in xs)
                r = replace(r, premises=sub(r.premises), conditions=sub(r.conditions), exceptions=sub(r.exceptions))
                changed.append({"module": m.module_id, "rule": r.rule_id, "conclusion": concl, "tainted_inputs": sorted(used)})
            new_rules.append(r)
        out.append(replace(m, rules=new_rules) if changed and new_rules != list(m.rules) else m)
    return out, {"tainted_literals": sorted(tainted), "rules_changed": changed,
                 "policy": "가설 의존 literal 은 검토 대상 선택(do:·info) 규칙에만 — 지지·설명·중증도·위험·근거 기반 상태 규칙에서는 치환"}

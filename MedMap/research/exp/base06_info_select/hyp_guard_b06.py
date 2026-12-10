"""BASE-06 가설 경로 분리(BASE-05 hyp_guard_b05 의 잔여 결함 수정 — 원 함수는 그대로 두고 새 함수).

BASE-05 결함(repro/repro_base05_defects.py R1~R3):
  R1 hyp:* 를 '직접' 전제로 쓰는 지지 규칙(hyp:X → sup:X)은 치환되지 않음 — 가설 의존 집합에 hyp:* 자체가 없었음.
  R2 같은 상태를 실제 근거 규칙과 가설 규칙이 함께 만들면 그 상태는 '가설 의존'으로 분류되지 않아 가설 경로가 지지까지 이어짐(상태 이름만 비교).
  R3 검토 권고(do:)를 거친 간접 경로(hyp → do:X → sup)를 막지 않음 — do: literal 을 가설 의존 판정에서 제외했음.
수정 원칙(상태 이름이 아니라 '생성 경로'로 분리):
  - 가설 경로로 만들어지는 literal 은 별도 이름 '<literal>@HYP' 로 만든다. 원 이름 <literal> 은 실제 근거 경로(사건·근거 규칙)로만 참이 된다.
  - hyp:* 를 전제·조건으로 쓰는 규칙 → 결론을 <c>@HYP 로 바꾼다(원 규칙 대체 — 이 규칙은 가설 없이는 발화할 수 없음).
  - 근거 규칙 중 전제에 @HYP 변형이 있는 literal 을 쓰는 규칙:
      · 검토 권고(do:·-do:·info·noinfo·testcond)·상태(state:) 결론 → 복제 규칙(<id>@HYP: 해당 전제를 @HYP 로, 결론도 @HYP)을 '추가'(원 규칙은 그대로 — 근거 경로 유지)
      · 지지·설명·중증도·위험·공존·비특이 등 그 밖 결론 → 복제하지 않음(가설은 이 결론을 만들 수 없음)
  - 부정 조건(-L)은 원 이름(근거) 기준 그대로 — 가설이 규칙을 막지도 않는다.
  - 고정점까지 반복. 결과: 같은 실제 의료정보에서 가설만 추가·변경·철회해도 원 이름 literal(객관 근거)은 바뀌지 않는다.
검토 권고 do:X@HYP 는 '가설로 선택된 검토 권고'(근거 아님)로 보고 층이 따로 표시한다."""
from __future__ import annotations

from dataclasses import replace

HYP = "@HYP"
REVIEW_ONLY_PREFIX = ("do:", "-do:", "info:", "noinfo:", "testcond:")
CHAIN_OK = REVIEW_ONLY_PREFIX + ("state:",)


def _base(x: str) -> str:
    return x[1:] if x.startswith("-") else x


def _is_hyp(x: str) -> bool:
    return _base(x).startswith("hyp:")


def _hv(c: str) -> str:
    return c + HYP


def is_hyp_variant(lit: str) -> bool:
    return lit.endswith(HYP)


def separate(mods):
    """반환 (새 모듈 목록, 보고 dict)."""
    hv: set = set()
    rep = {"hypothesis_rules_renamed": [], "clones_added": [], "blocked_evidence_conclusions": []}
    stage1 = []
    for m in mods:
        new = []
        for r in m.rules:
            if any(_is_hyp(x) for x in tuple(r.premises) + tuple(r.conditions)):
                c = r.conclusion
                if c.startswith(CHAIN_OK):
                    r = replace(r, conclusion=_hv(c))
                    hv.add(c)
                    rep["hypothesis_rules_renamed"].append({"module": m.module_id, "rule": r.rule_id, "conclusion": c, "as": _hv(c)})
                else:                                   # 가설이 직접 지지·설명·중증도를 만드는 규칙(R1) → 아무도 쓰지 않는 차단 literal 로
                    r = replace(r, conclusion="blocked:" + _hv(c))
                    rep["blocked_evidence_conclusions"].append({"module": m.module_id, "rule": r.rule_id, "conclusion": c, "hyp_inputs": ["hyp:*(직접)"]})
            new.append(r)
        stage1.append((m, new))
    originals = [(m, [r for r in rs if not any(_is_hyp(x) for x in tuple(r.premises) + tuple(r.conditions))]) for m, rs in stage1]
    added = {m.module_id: [] for m, _ in stage1}
    done = set()
    changed = True
    while changed:
        changed = False
        for m, rs in originals:
            for r in rs:
                pos = [x for x in tuple(r.premises) + tuple(r.conditions) if not x.startswith("-")]
                use = [x for x in pos if x in hv]
                if not use or (m.module_id, r.rule_id) in done:
                    continue
                done.add((m.module_id, r.rule_id))
                if r.conclusion.startswith(CHAIN_OK):
                    # BASE-07A E4: 가설 변형 전제의 '부분 조합'마다 복제(이전: 전부 @HYP 로 바꾼 복제 하나 — 일부는 실제 근거·일부는 가설인 혼합 검토 권고 누락).
                    # 조합 수 상한 2^4−1(전제 4개 초과면 전체 치환 하나만 — 보고에 표시)
                    from itertools import combinations
                    subsets = [set(c) for k in range(1, len(use) + 1) for c in combinations(use, k)] if len(use) <= 4 else [set(use)]
                    for j, subset in enumerate(subsets):
                        sub = lambda xs, ss=subset: tuple(_hv(x) if (not x.startswith("-") and x in ss) else x for x in xs)   # noqa: E731
                        rid = r.rule_id + HYP + ("" if subset == set(use) else f"[{j}]")
                        cl = replace(r, rule_id=rid, premises=sub(r.premises), conditions=sub(r.conditions), conclusion=_hv(r.conclusion))
                        added[m.module_id].append(cl)
                        rep["clones_added"].append({"module": m.module_id, "rule": cl.rule_id, "conclusion": cl.conclusion, "hyp_inputs": sorted(subset),
                                                    "subset_limit_applied": len(use) > 4})
                    if r.conclusion not in hv:
                        hv.add(r.conclusion)
                        changed = True
                else:
                    rep["blocked_evidence_conclusions"].append({"module": m.module_id, "rule": r.rule_id, "conclusion": r.conclusion, "hyp_inputs": use})
    out = []
    for m, rs in stage1:
        out.append(replace(m, rules=list(rs) + added[m.module_id]))
    rep["hypothesis_variant_literals"] = sorted(hv)
    rep["policy"] = "가설 경로 = <literal>@HYP(별도 이름). 원 이름은 실제 근거 경로로만. 검토 권고·상태 사슬만 @HYP 로 이어짐, 지지·설명·중증도·위험은 가설로 만들 수 없음"
    return out, rep

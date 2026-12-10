"""BASE-05 근거 의존성 그래프(보고 층 — 엔진 실행 결과만 읽음, 판단을 새로 만들지 않음).

노드: 원본 사건(RAW 검사·신호·시술 표지) · 파생 사건(계산 eGFR 등, provenance derived+parents) · 해석 literal 사건(B03:/B04:/DER:/INT:/TIME:, parents)
      · 의사 가설 사건(HYPOTHESIS) · 발화 규칙(module:rule, 전제·조건 literal) · 최종 판단(모듈 결정·행동).
간선은 '정확히 일치하는 ID' 로만 잇는다(parents 는 쉼표 구분 목록, 부분 문자열 비교 금지).
독립 원본 = 원본 사건의 source_event_key(같은 검체·같은 기록) 단위. 같은 크레아티닌에서 나온 변화량·비율·eGFR·범주 literal 은 원본 1개로 센다.
근거 개수에 가중치·확률을 붙이지 않는다(개수는 중복 확인용 표시일 뿐).
"""
from __future__ import annotations

from collections import defaultdict

import b05paths  # noqa: F401

LIT_PREFIX = ("B03:", "B04:", "DER:", "INT:", "TIME:", "B05:")
REVIEW_ONLY = ("do:", "-do:", "info:", "noinfo:", "testcond:")


def _p(e):
    return dict(e.provenance or ())


def _parents(e):
    return [x for x in str(_p(e).get("parents", _p(e).get("interpretation_of", "")) or "").split(",") if x]


class Deps:
    def __init__(self, cx, r):
        rec, b = r["_record"], r["_result"]
        self.events = {e.event_id: e for e in rec.usable()}
        self.all_events = {e.event_id: e for e in rec.events}
        self.parents = {}
        self.node_kind = {}
        for eid, e in self.events.items():
            p = _p(e)
            if e.kind == "HYPOTHESIS":
                self.node_kind[eid] = "HYPOTHESIS"
            elif eid.startswith(LIT_PREFIX):
                self.node_kind[eid] = "INTERP_LITERAL"
                self.parents[eid] = _parents(e)
            elif p.get("derived"):
                self.node_kind[eid] = "DERIVED"
                self.parents[eid] = _parents(e)
            else:
                self.node_kind[eid] = "ORIGINAL"
        self.lit_events = defaultdict(list)          # literal → 사건 id(그 literal 을 값으로 가진 사건)
        for eid, e in self.events.items():
            self.lit_events[e.concept].append(eid)
        self.rules = cx.b03_rules
        # BASE-06 D9: 행동 온톨로지 제약(ONT-REQ-…)은 모듈 규칙 사전에 없음 → 의존성 노드에서 제외(이전: KeyError)
        self.fired = {f"{k[0]}:{k[1]}": k for k, ev in (b.rule_evals or {}).items() if ev.firing == "FIRED" and k in self.rules}
        self.fired_by_concl = defaultdict(list)
        for rid, k in self.fired.items():
            if k in self.rules:
                self.fired_by_concl[self.rules[k].conclusion].append(rid)
        self.facts = rec

    # ── 정방향(원본 쪽으로) ──
    def literal_sources(self, lit: str) -> list:
        """literal 을 만든 직접 원천: 사건 id(같은 개념) 또는 발화 규칙 id."""
        evs = [i for i in self.lit_events.get(lit, []) if self.events[i].status == "PRESENT" or self.node_kind.get(i) == "ORIGINAL"]
        return evs + list(self.fired_by_concl.get(lit, []))

    def rule_inputs(self, rid: str) -> list:
        k = self.fired[rid]
        r = self.rules[k]
        return [x for x in tuple(r.premises) + tuple(r.conditions) if not x.startswith("-")]

    def ancestors(self, node: str, _seen=None) -> set:
        """node = 사건 id · 규칙 id('module:rule') · literal('lit:<이름>'). 반환 도달한 모든 노드."""
        seen = set() if _seen is None else _seen
        stack = [node]
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            if x.startswith("lit:"):
                stack += self.literal_sources(x[4:])
            elif x in self.fired:
                stack += [f"lit:{i}" for i in self.rule_inputs(x)]
            elif x in self.events:
                stack += self.parents.get(x, [])
        return seen

    def roots(self, node: str) -> dict:
        anc = self.ancestors(node)
        orig = sorted(a for a in anc if self.node_kind.get(a) == "ORIGINAL")
        hyp = sorted(a for a in anc if self.node_kind.get(a) == "HYPOTHESIS")
        groups = defaultdict(list)
        for o in orig:
            groups[self.events[o].source_event_key or o].append(o)
        derived = sorted(a for a in anc if self.node_kind.get(a) in ("DERIVED", "INTERP_LITERAL"))
        rules = sorted(a for a in anc if a in self.fired)
        return {"original_events": orig, "independent_origins": {k: sorted(v) for k, v in sorted(groups.items())}, "n_independent_origins": len(groups),
                "derived_and_interpretation": derived, "rules": rules, "hypothesis_events": hyp}

    # ── 역방향(원본 → 영향받는 판단) ──
    def dependents(self, event_id: str) -> dict:
        lits, rules = set(), set()
        for eid in self.events:
            if event_id in self.ancestors(eid) and eid != event_id:
                lits.add(eid)
        for rid in self.fired:
            if event_id in self.ancestors(rid):
                rules.add(rid)
        concl = sorted({self.rules[self.fired[r]].conclusion for r in rules})
        return {"derived_and_interpretation": sorted(lits), "rules": sorted(rules), "conclusions": concl}

    # ── 가설 자기 지지 검사(간접 경로 포함) ──
    def self_support_violations(self) -> list:
        out = []
        for rid, k in self.fired.items():
            c = self.rules[k].conclusion
            if c.startswith(REVIEW_ONLY):
                continue
            if c.startswith("state:"):
                # 순수 가설 사슬 상태(가설 경로로만 생김)는 '가설 유래 상태'로 표시될 뿐 — 그 상태를 근거로 쓰는 규칙이 위반
                continue
            hyp = self.roots(rid)["hypothesis_events"]
            if hyp:
                out.append({"rule": rid, "conclusion": c, "hypothesis_events": hyp, "path_rules": self.roots(rid)["rules"]})
        return out

    def hypothesis_derived_states(self) -> list:
        out = []
        for rid, k in self.fired.items():
            c = self.rules[k].conclusion
            if c.startswith("state:") and self.roots(rid)["hypothesis_events"]:
                out.append({"rule": rid, "state": c, "hypothesis_events": self.roots(rid)["hypothesis_events"],
                            "note": "의사 가설 유래 상태 — 검토 대상 선택(감별 검사 권고)에만 사용, 지지·설명·중증도 근거 아님"})
        return out

    def summary_for(self, conclusion: str) -> dict:
        rids = self.fired_by_concl.get(conclusion, [])
        if not rids:
            return {"conclusion": conclusion, "fired_rules": [], "n_independent_origins": 0, "original_events": []}
        merged = {"original_events": set(), "groups": {}, "rules": set(), "derived": set()}
        for rid in rids:
            x = self.roots(rid)
            merged["original_events"] |= set(x["original_events"])
            merged["groups"].update(x["independent_origins"])
            merged["rules"] |= set(x["rules"])
            merged["derived"] |= set(x["derived_and_interpretation"])
        return {"conclusion": conclusion, "fired_rules": sorted(rids), "rule_path": sorted(merged["rules"]),
                "original_events": sorted(merged["original_events"]), "independent_origins": merged["groups"],
                "n_independent_origins": len(merged["groups"]), "derived_and_interpretation": sorted(merged["derived"]),
                "n_fired_rules_on_path": len(merged["rules"]),
                "note": "발화 규칙 수 ≠ 독립 근거 수(같은 원본에서 여러 규칙이 발화할 수 있음)"}

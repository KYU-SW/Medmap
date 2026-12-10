"""EXP-DO-03A-R1 PART C — 모듈 선택·충돌 처리 8단계 계산 구조의 '작은 합성 시연'(사양 §17). 연구용, 임상 사용 금지.

이 파일이 하는 일
  - 8단계(후보 검색 → 개념 정렬 → 적용 조건 평가 → 활성 경로 → 부분 그래프 통합 → 충돌 검출 → 논증 기반 규칙 조합 → 통합 그래프 갱신·증분)를
    합성 환자 입력에 대해 결정론적으로 실행한다.
이 파일이 하지 않는 일
  - 의학 지식을 만들지 않는다. 의학 관계는 01B relations.yaml 에서 algorithm_use_scope == USE 인 것만 실행에 쓴다.
    관계의 구조(술어·주어·목적어·구조화 적용 조건)는 02B migrate_relations.RESOLUTION(01B 원문을 사람이 검토해 옮긴 표)을 import 해서 쓴다.
    질병 모듈 경계(어떤 관계 id 가 어느 모듈인가)·상태 활성 조건은 03A md03a.module_loader.default_modules() 를 import 해서 쓴다.
  - 가중치·확률·점수·우선순위를 만들지 않는다. 우선순위는 출처(source) 가 붙은 항목만 받고, 없으면 공격이 대칭으로 남아
    grounded 의미론에서 UNDECIDED → UNRESOLVED_REVIEW(의료진 검토)로 끝난다.
  - 치료 권고 지식이 relations.yaml 에 없으므로 치료 권고 충돌은 NOT_EVALUABLE_NO_KNOWLEDGE 로만 보고한다.
  - 파일을 쓰지 않는다(입력 파일 읽기 전용, 결과는 반환값).
"""
from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
R1 = HERE.parents[1]                       # exp_do03a_r1
EXP = R1.parent                            # exp/
D03A = EXP / "exp_do03a_multidisease"
D02B = EXP / "exp_do02b_ontology"
D01B = EXP / "exp_do01b_coexistence"
RELATIONS_PATH = D01B / "knowledge" / "relations.yaml"
CORE_MODULE_PATH = D02B / "modules" / "core_copd_pe.yaml"

for _d in (D03A, D02B):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

from md03a import module_loader as _ml           # noqa: E402  (03A, import 만)
from ontology import migrate_relations as _mig   # noqa: E402  (02B, import 만 — RESOLUTION 표)

# ---------------------------------------------------------------- 상수(의미 범주, 의학 수치 아님)
RULE_STATES = ("MET", "UNMET", "UNCONFIRMED", "CONFLICT", "TEMPORAL_NA")   # 사양 §17-3
ROLE_OF_PREDICATE = {                       # 02B 술어 → 계산 역할(의미 선언, 질병·관계 id 하드코딩 없음)
    "CAN_EXPLAIN": "EXPLAINS",
    "SHARED_NONSPECIFIC": "NONSPECIFIC",
    "DISCRIMINATING_FOR_REVIEW": "REVIEW_CUE",
    "HAS_RISK_FACTOR": "RISK_CONTEXT",
    "WEAKENS_HYPOTHESIS": "WEAKENS",
    "NOT_INFORMATIVE_FOR": "NOT_INFORMATIVE",
    "COEXISTENCE_PLAUSIBLE": "COEXIST",
    "HAS_APPLICABILITY_CONDITION": "META",
    "MUST_NOT_MAP_TO": "HARD_MAPPING_CONSTRAINT",
}
DISEASE_FIRST = ("CAN_EXPLAIN", "HAS_RISK_FACTOR")   # (질병/상태 → 소견) 방향 술어
ARG_FOR = ("REVIEW_CUE",)                             # '추가 검토' 방향 논증(확진 아님)
ARG_AGAINST = ("WEAKENS",)                            # '약화' 방향 논증(배제 아님)


class DemoError(ValueError):
    pass


# ---------------------------------------------------------------- 입력
@dataclass(frozen=True)
class Obs:
    obs_id: str
    concept: str              # 02B 개념 id(MM:...)
    status: str               # PRESENT / ABSENT / UNKNOWN
    available_at: int         # 합성 시각(분)
    source_id: str            # 합성 원천 id


@dataclass
class PatientCase:
    as_of: int
    observations: list
    states: dict = field(default_factory=dict)        # 상태 개념 → 근거 종류(DIAGNOSIS_RECORD / HYPOTHESIS / STATE_OBSERVATION)
    conditions: dict = field(default_factory=dict)    # 적용 조건 개념 → PRESENT / ABSENT / UNKNOWN / CONFLICT
    confirmed_diagnoses: tuple = ()                   # 기존 확진 목록(후보 제거에 쓰지 않음을 시험하기 위한 입력)


# ---------------------------------------------------------------- 지식 적재(읽기 전용)
def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@dataclass(frozen=True)
class Edge:
    key: str                  # rid|finding|disease
    rid: str
    predicate: str
    role: str
    finding: str
    disease: str
    conditions: tuple
    scope: str                # USE / USE_AS_CONTEXT_ONLY / DO_NOT_USE (01B 원문)
    sources: tuple            # 01B 출처 id


@dataclass
class Knowledge:
    edges: list
    modules: list             # md03a DiseaseModule
    module_targets: dict      # module_id → {질병·상태 개념}
    is_a: dict                # 하위 → {상위} (02B 공식 용어 계층 단언)
    hard_no_map: set          # (patient_concept, relation_concept) 금지 쌍
    relations_sha: str


def _src_ids(src) -> tuple:
    items = src if isinstance(src, list) else [src]
    return tuple(sorted(str(s["id"]) for s in items))


def load_knowledge() -> Knowledge:
    import yaml
    raw = yaml.safe_load(RELATIONS_PATH.read_text(encoding="utf-8"))
    rel = {r["id"]: r for r in raw["relations"]}
    if set(rel) != set(_mig.RESOLUTION):
        raise DemoError("relations.yaml 과 02B RESOLUTION 의 관계 id 집합이 다름 — 추측 매핑 금지로 중단")
    edges, hard = [], set()
    for rid in sorted(rel):
        pred, subs, objs, conds, _pol = _mig.RESOLUTION[rid]
        role = ROLE_OF_PREDICATE.get(pred)
        if role is None:
            raise DemoError(f"알 수 없는 술어 {pred}({rid})")
        for s in subs:
            for o in objs:
                if pred == "MUST_NOT_MAP_TO":
                    hard.add((s, o))       # 금지 제약은 사용 범위와 무관하게 강제(검증된 안전 조건으로 취급)
                d, f = (s, o) if pred in DISEASE_FIRST else (o, s)
                edges.append(Edge(f"{rid}|{f}|{d}", rid, pred, role, f, d, tuple(conds), rel[rid]["algorithm_use_scope"],
                                  _src_ids(rel[rid]["source"])))
    core = yaml.safe_load(CORE_MODULE_PATH.read_text(encoding="utf-8"))
    is_a: dict = {}
    for a in core.get("assertions", []) or []:
        if a.get("predicate") == "IS_A" and a.get("evidence_type") == "OFFICIAL_TERMINOLOGY_HIERARCHY":
            is_a.setdefault(a["subject_id"], set()).add(a["object_id"])
    mods = _ml.default_modules()
    targets = {m.module_id: {m.disease_concept, *m.activation().keys()} for m in mods}
    return Knowledge(edges, mods, targets, is_a, hard, sha256(RELATIONS_PATH))


# ---------------------------------------------------------------- 1~8 단계
def _module_of(k: Knowledge, e: Edge) -> list:
    return sorted(m.module_id for m in k.modules if e.rid in m.relation_ids and e.disease in k.module_targets[m.module_id])


def step1_candidates(k: Knowledge, case: PatientCase) -> dict:
    """후보 모듈 검색. 모든 모듈을 후보로 남긴다(확진 목록에 없다고 제거 금지). 닿은 개념만 기록."""
    seen = {o.concept for o in case.observations}
    out = {}
    for m in k.modules:
        touched = sorted({e.finding for e in k.edges if e.rid in m.relation_ids and e.finding in seen})
        out[m.module_id] = {"status": "CANDIDATE", "touched_concepts": touched,
                            "in_confirmed_list": m.disease_concept in case.confirmed_diagnoses}
    return out


def _ancestors(k: Knowledge, c: str) -> set:
    out, stack = set(), [c]
    while stack:
        for p in k.is_a.get(stack.pop(), ()):
            if p not in out:
                out.add(p)
                stack.append(p)
    return out


def step2_align(k: Knowledge, case: PatientCase) -> dict:
    """개념 정렬. EXACT 만 판단에 통합. 상하위(NARROWER/BROADER)는 별도 관계로 기록만. 금지 쌍은 BLOCKED."""
    rel_concepts = sorted({e.finding for e in k.edges})
    exact, other = {}, []
    for o in case.observations:
        for r in rel_concepts:
            if o.concept == r:
                exact.setdefault(r, []).append(o)
            elif (o.concept, r) in k.hard_no_map:
                other.append({"obs_id": o.obs_id, "patient": o.concept, "relation_concept": r, "type": "BLOCKED_BY_HARD_CONSTRAINT"})
            elif r in _ancestors(k, o.concept):
                other.append({"obs_id": o.obs_id, "patient": o.concept, "relation_concept": r, "type": "NARROWER_NOT_MERGED"})
            elif o.concept in _ancestors(k, r):
                other.append({"obs_id": o.obs_id, "patient": o.concept, "relation_concept": r, "type": "BROADER_NOT_MERGED"})
    return {"exact": exact, "non_exact": other}


def _state_active(k: Knowledge, case: PatientCase, concept: str) -> bool | None:
    for m in k.modules:
        act = m.activation()
        if concept in act:
            kind = case.states.get(concept)
            return kind in act[concept][0] if kind else False
    return None                    # 상태 개념이 아님


def evaluate_edge(k: Knowledge, case: PatientCase, e: Edge, exact: dict) -> dict:
    """한 관계 간선의 적용 상태(사양 §17-3) + 소견 상태. 결정론, 다른 간선과 독립."""
    rec = {"key": e.key, "rid": e.rid, "role": e.role, "finding": e.finding, "disease": e.disease, "scope": e.scope,
           "sources": e.sources, "modules": _module_of(k, e), "obs_ids": (), "need_info": []}
    if e.scope != "USE":
        rec.update(rule_state="INACTIVE_SCOPE", reason=f"01B 사용 범위 {e.scope}(원본 보존, 실행 제외)", triggered=False)
        return rec
    if e.role in ("META", "COEXIST", "HARD_MAPPING_CONSTRAINT"):
        rec.update(rule_state="KNOWLEDGE_ONLY", reason="소견 판단 규칙이 아님(지식 메타 관계)", triggered=False)
        return rec
    st = _state_active(k, case, e.disease)
    if st is False:
        rec.update(rule_state="UNMET", reason="질병 상태 비활성(상태 활성 조건 불충족)", triggered=False)
        return rec
    cstates = [case.conditions.get(c, "UNKNOWN") for c in e.conditions]
    if "CONFLICT" in cstates:
        rec.update(rule_state="CONFLICT", reason="적용 조건 기록 충돌", triggered=False)
        return rec
    if "ABSENT" in cstates:
        rec.update(rule_state="UNMET", reason="적용 조건 불충족(비활성, 원본 보존)", triggered=False)
        return rec
    if "UNKNOWN" in cstates:
        rec.update(rule_state="UNCONFIRMED", reason="적용 조건 미확인(보류)", triggered=False,
                   need_info=[c for c, s in zip(e.conditions, cstates) if s == "UNKNOWN"])
        return rec
    obs = exact.get(e.finding, [])
    late = [o for o in obs if o.available_at > case.as_of]
    now = [o for o in obs if o.available_at <= case.as_of]
    if late and not now:
        rec.update(rule_state="TEMPORAL_NA", reason="판단 시점 이후 근거만 있음", triggered=False, obs_ids=tuple(o.obs_id for o in late))
        return rec
    stats = {o.status for o in now}
    rec["obs_ids"] = tuple(sorted(o.obs_id for o in now))
    if {"PRESENT", "ABSENT"} <= stats:
        rec.update(rule_state="CONFLICT", reason="같은 개념 PRESENT·ABSENT 기록", triggered=False)
    elif "PRESENT" in stats:
        rec.update(rule_state="MET", reason="적용 조건 충족 + 소견 확인", triggered=True)
    elif "ABSENT" in stats:
        rec.update(rule_state="MET", reason="적용 조건 충족, 소견 음성(배제 근거로 쓰지 않음)", triggered=False)
    else:
        rec.update(rule_state="UNCONFIRMED", reason="소견 미확인(미확인 ≠ 음성)", triggered=False, need_info=[e.finding])
    return rec


def step3_applicability(k: Knowledge, case: PatientCase, align: dict) -> dict:
    return {e.key: evaluate_edge(k, case, e, align["exact"]) for e in k.edges}


def step4_active_paths(rules: dict) -> dict:
    """모듈별 활성 경로(관측 → 관계 → 질병). 깊이·길이·점수 없음."""
    out: dict = {}
    for r in rules.values():
        if r["triggered"]:
            for m in r["modules"]:
                out.setdefault(m, []).append({"obs_ids": r["obs_ids"], "rid": r["rid"], "role": r["role"], "to": r["disease"],
                                              "sources": r["sources"]})
    return {m: sorted(v, key=lambda x: (x["rid"], x["to"])) for m, v in sorted(out.items())}


def step5_merge(rules: dict) -> dict:
    """부분 그래프 통합. 개념 노드 1개(공유 소견도 1개), 간선은 모듈·관계별 보존. 같은 개념은 독립 단위 1개로만 센다."""
    nodes: dict = {}
    for r in rules.values():
        if r["triggered"]:
            n = nodes.setdefault(r["finding"], {"obs_ids": set(), "edges": []})
            n["obs_ids"].update(r["obs_ids"])
            n["edges"].append((r["rid"], r["role"], r["disease"], tuple(r["modules"])))
    for c, n in nodes.items():
        n["obs_ids"] = tuple(sorted(n["obs_ids"]))
        n["edges"] = sorted(n["edges"])
        n["explains_multiple"] = len({d for _, _, d, _ in n["edges"]}) >= 2
    return dict(sorted(nodes.items()))


def step6_conflicts(case: PatientCase, rules: dict, graph: dict) -> list:
    """충돌 검출. 겹침(OVERLAP)은 충돌이 아님을 구분해 기록."""
    out = []
    by_concept: dict = {}
    for o in case.observations:
        if o.available_at <= case.as_of:
            by_concept.setdefault(o.concept, set()).add(o.status)
    for c, s in sorted(by_concept.items()):
        if {"PRESENT", "ABSENT"} <= s:
            out.append({"type": "RECORD_CONFLICT", "concept": c, "is_conflict": True, "resolution": "PHYSICIAN_REVIEW"})
    for c, n in graph.items():
        if n["explains_multiple"]:
            out.append({"type": "OVERLAP_SHARED_EVIDENCE", "concept": c, "is_conflict": False,
                        "resolution": "두 질병 설명 가능 유지(진단 근거 겹침 — 충돌 아님)"})
    targets = {}
    for r in rules.values():
        if r["triggered"] and r["role"] in ARG_FOR + ARG_AGAINST:
            targets.setdefault(r["disease"], set()).add(r["role"])
    for d, roles in sorted(targets.items()):
        if set(ARG_FOR) & roles and set(ARG_AGAINST) & roles:
            out.append({"type": "SUPPORT_VS_WEAKEN", "concept": d, "is_conflict": True, "resolution": "→ step7 논증"})
    for r in sorted(rules.values(), key=lambda x: x["key"]):
        if r["rule_state"] == "UNCONFIRMED" and r["need_info"] and any(c != r["finding"] for c in r["need_info"]):
            out.append({"type": "TEST_CONDITION_UNCONFIRMED", "concept": r["finding"], "rid": r["rid"], "is_conflict": False,
                        "resolution": f"필요 정보 {r['need_info']} — 규칙 보류"})
        if r["rule_state"] == "CONFLICT":
            out.append({"type": "RULE_CONDITION_CONFLICT", "concept": r["finding"], "rid": r["rid"], "is_conflict": True,
                        "resolution": "PHYSICIAN_REVIEW"})
    out.append({"type": "TREATMENT_RECOMMENDATION", "concept": None, "is_conflict": None,
                "resolution": "NOT_EVALUABLE_NO_KNOWLEDGE(relations.yaml 에 치료 권고 관계 없음)"})
    return out


def grounded(args: list, attacks: set) -> dict:
    """Dung(1995) grounded 의미론. 반복 고정점. O(|A|·|R|) 반복당, 반복 ≤ |A|."""
    lab = {a: None for a in args}
    changed = True
    while changed:
        changed = False
        for a in args:
            if lab[a] is not None:
                continue
            attackers = [b for (b, t) in attacks if t == a]
            if all(lab[b] == "OUT" for b in attackers):
                lab[a] = "IN"
                changed = True
            elif any(lab[b] == "IN" for b in attackers):
                lab[a] = "OUT"
                changed = True
    return {a: (v or "UNDECIDED") for a, v in lab.items()}


def validate_priorities(priorities: list) -> list:
    """우선순위 항목은 (우세 관계 id, 열세 관계 id, 출처) 이며 출처가 비면 거부. 이 시연은 의학 우선순위를 만들지 않는다."""
    ok = []
    for p in priorities or ():
        if not (isinstance(p, dict) and p.get("winner") and p.get("loser") and str(p.get("source", "")).strip()):
            raise DemoError(f"출처 없는 우선순위 거부: {p}")
        ok.append(p)
    return ok


def step7_select(rules: dict, priorities: list = ()) -> dict:
    """논증 기반 규칙 조합. 질병마다 '검토 방향' 논증과 '약화 방향' 논증이 서로 반박(rebut).
    출처 있는 우선순위가 있으면 열세 쪽 공격만 제거(선호 기반 공격). 없으면 대칭 → grounded UNDECIDED → UNRESOLVED_REVIEW."""
    pri = validate_priorities(list(priorities))
    per: dict = {}
    for r in rules.values():
        if r["triggered"] and r["role"] in ARG_FOR + ARG_AGAINST:
            per.setdefault(r["disease"], []).append(r)
    out = {}
    for d, rs in sorted(per.items()):
        args = sorted({f"{r['role']}:{r['finding']}" for r in rs})    # 같은 개념 = 1 논증(중복 계산 금지)
        rid_of = {f"{r['role']}:{r['finding']}": r["rid"] for r in rs}
        attacks = set()
        for a in args:
            for b in args:
                if a.split(":")[0] in ARG_FOR and b.split(":")[0] in ARG_AGAINST:
                    attacks |= {(a, b), (b, a)}
        for p in pri:
            for a in args:
                for b in args:
                    if rid_of[a] == p["loser"] and rid_of[b] == p["winner"]:
                        attacks.discard((a, b))
        lab = grounded(args, attacks)
        if any(v == "UNDECIDED" for v in lab.values()):
            verdict = "UNRESOLVED_REVIEW"
        elif any(v == "IN" and a.startswith(ARG_FOR) for a, v in lab.items()):
            verdict = "REVIEW_ARGUMENT_ACCEPTED"
        else:
            verdict = "WEAKENING_ONLY"
        out[d] = {"arguments": lab, "attacks": sorted(attacks), "verdict": verdict, "priorities_used": pri}
    return out


@dataclass
class Result:
    candidates: dict
    alignment: dict
    rules: dict
    paths: dict
    graph: dict
    conflicts: list
    selection: dict

    def summary(self) -> dict:
        """판정 비교용(관측 순서·객체 id 무관) 정규 요약."""
        return {"rules": {k: (v["rule_state"], v["triggered"], tuple(v["need_info"])) for k, v in sorted(self.rules.items())},
                "graph": {c: (n["obs_ids"], tuple(n["edges"])) for c, n in self.graph.items()},
                "conflicts": sorted((c["type"], str(c["concept"])) for c in self.conflicts),
                "selection": {d: (s["verdict"], tuple(sorted(s["arguments"].items()))) for d, s in self.selection.items()}}


def run_full(k: Knowledge, case: PatientCase, priorities: list = ()) -> Result:
    c = step1_candidates(k, case)
    al = step2_align(k, case)
    rules = step3_applicability(k, case, al)
    paths = step4_active_paths(rules)
    g = step5_merge(rules)
    conf = step6_conflicts(case, rules, g)
    sel = step7_select(rules, priorities)
    return Result(c, al, rules, paths, g, conf, sel)


class IncrementalEngine:
    """8단계: 통합 판단 그래프 갱신. 개념 → 간선 색인으로 새 관측·조건 변경 시 영향 간선만 재평가(ATMS/TMS 의 '영향 범위' 아이디어를
    단순 의존 색인으로 구현). 4~7 단계는 간선 결과에서 다시 만든다(저렴). 정확성 기준: run_full 과 summary 동일."""

    def __init__(self, k: Knowledge, case: PatientCase, priorities: list = ()):
        self.k, self.case, self.priorities = k, case, list(priorities)
        self.by_concept: dict = {}
        for e in k.edges:
            self.by_concept.setdefault(e.finding, set()).add(e.key)
            for c in e.conditions:
                self.by_concept.setdefault(c, set()).add(e.key)
            self.by_concept.setdefault(e.disease, set()).add(e.key)   # 상태 활성 변경 영향
        self.edge_of = {e.key: e for e in k.edges}
        self.res = run_full(k, case, self.priorities)
        self.last_affected: set = set()

    def _refresh(self, affected: set):
        al = step2_align(self.k, self.case)
        rules = dict(self.res.rules)
        for key in affected:
            rules[key] = evaluate_edge(self.k, self.case, self.edge_of[key], al["exact"])
        g = step5_merge(rules)
        self.res = Result(step1_candidates(self.k, self.case), al, rules, step4_active_paths(rules), g,
                          step6_conflicts(self.case, rules, g), step7_select(rules, self.priorities))
        self.last_affected = set(affected)

    def add_observation(self, o: Obs):
        self.case.observations = list(self.case.observations) + [o]
        aff = set(self.by_concept.get(o.concept, set()))
        for parent in _ancestors(self.k, o.concept):
            aff |= self.by_concept.get(parent, set())
        self._refresh(aff)

    def retract_observation(self, obs_id: str):
        gone = [o for o in self.case.observations if o.obs_id == obs_id]
        self.case.observations = [o for o in self.case.observations if o.obs_id != obs_id]
        aff = set()
        for o in gone:
            aff |= self.by_concept.get(o.concept, set())
        self._refresh(aff)

    def set_condition(self, concept: str, status: str):
        self.case.conditions = {**self.case.conditions, concept: status}
        self._refresh(set(self.by_concept.get(concept, set())))

    def set_as_of(self, t: int):
        self.case.as_of = t
        self._refresh(set(self.edge_of))     # 시점 변경은 전체 영향(보수적)

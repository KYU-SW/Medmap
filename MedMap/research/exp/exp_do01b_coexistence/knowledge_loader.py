"""EXP-DO-01B 지식 계약·로더. 의학 지식의 유일한 출처는 knowledge/relations.yaml(지식 출처 감사 담당 작성)이다.
이 모듈은 지식을 만들지 않는다. 파일이 없으면 KnowledgeNotReady, 스키마가 다르면 KnowledgeSchemaError 로 멈춘다(추측 매핑 금지).

내부 관계 계약(Relation) — relations.yaml 의 각 항목이 아래 필드를 가져야 한다(필드 이름이 다르면 KNOWN_FIELD_ALIASES 로만 대응):
  id         : 고유 ID
  status     : USE / HOLD / REJECT 등 — USE 만 사용
  subject    : 소견 개념(01A 어댑터 개념 ID 예: HR, CC_CHEST_PAIN, HX_VTE, DDIMER, 또는 HPO ID — HPO 는 어댑터 개념으로 역매핑)
  predicate  : EXPLAINED_BY_STATE / SUPPORTS_DISEASE / DISCRIMINATES_FOR / RISK_FACTOR_FOR / ARGUES_AGAINST / DEPENDS_ON
  object     : COPD_PRESENT / COPD_EXACERBATION / PE (DEPENDS_ON 이면 다른 소견 개념)
  source     : 출처(문헌·지침 서지, 비어 있으면 거부)
  qualifier  : (선택) {"threshold": [op, value, unit]} — 출처가 정량 근거를 줄 때만. 없으면 어댑터 상태(확인 양성/음성)만 사용
               (선택) {"requires": [개념, ...]} — 이 관계의 원 적용 조건(예: 검사 전 확률 평가). 조건 개념이 모두 확인되지 않으면 관계를 쓰지 않는다
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
if str(EXP / "exp_do01_overshadowing") not in sys.path:
    sys.path.insert(0, str(EXP / "exp_do01_overshadowing"))
from asof_adapter import CONCEPTS  # noqa: E402  (01A 어댑터 개념 — 읽기 전용 재사용)

RELATIONS_PATH = HERE / "knowledge" / "relations.yaml"
PREDICATES = ("EXPLAINED_BY_STATE", "SUPPORTS_DISEASE", "DISCRIMINATES_FOR", "RISK_FACTOR_FOR", "ARGUES_AGAINST", "DEPENDS_ON",
              "SHARED_NONSPECIFIC", "EXCLUSION_TEST")
STATE_OBJECTS = ("COPD_PRESENT", "COPD_EXACERBATION")
DISEASE_OBJECTS = ("PE",)
OPS = (">=", ">", "<=", "<")
KNOWN_FIELD_ALIASES: dict = {}     # 실제 relations.yaml 확인 후에만 채운다(예: {"relation_id": "id"}). 지금은 비어 있음


class KnowledgeNotReady(RuntimeError):
    pass


class KnowledgeSchemaError(ValueError):
    pass


_HP2CONCEPT = {}
for _c in sorted(CONCEPTS):
    _hp = CONCEPTS[_c].get("hp")
    if _hp and _hp not in _HP2CONCEPT:
        _HP2CONCEPT[_hp] = _c


def to_concept(x: str) -> str:
    if x in CONCEPTS:
        return x
    if x in _HP2CONCEPT:
        return _HP2CONCEPT[x]
    return x                       # 어댑터에 없는 개념 — 관계는 남기되 환자 입력과 연결되지 않음(UNMAPPED 로 보고)


@dataclass(frozen=True)
class Relation:
    id: str
    status: str
    subject: str
    predicate: str
    object: str
    source: str
    qualifier: tuple = ()          # (op, value, unit) 또는 ()
    requires: tuple = ()           # 적용 조건 개념(모두 CONFIRMED_POSITIVE 여야 관계 사용)
    raw_subject: str = ""

    @property
    def mapped(self) -> bool:
        return self.subject in CONCEPTS


def _norm_entry(e: dict) -> dict:
    out = {}
    for k, v in e.items():
        out[KNOWN_FIELD_ALIASES.get(k, k)] = v
    return out


def relation_from_dict(e: dict) -> Relation:
    e = _norm_entry(e)
    for k in ("id", "status", "subject", "predicate", "object", "source"):
        if k not in e:
            raise KnowledgeSchemaError(f"필드 없음: {k} (항목 {e.get('id', '?')}) — 스키마 확인 필요, 추측 매핑 금지")
    if not str(e["source"]).strip():
        raise KnowledgeSchemaError(f"출처 없는 관계 거부: {e['id']}")
    if e["predicate"] not in PREDICATES:
        raise KnowledgeSchemaError(f"알 수 없는 predicate {e['predicate']} ({e['id']})")
    q = ()
    thr = (e.get("qualifier") or {}).get("threshold") if isinstance(e.get("qualifier"), dict) else None
    if thr is not None:
        if len(thr) != 3 or thr[0] not in OPS:
            raise KnowledgeSchemaError(f"threshold 형식 오류 {e['id']}")
        q = (thr[0], float(thr[1]), str(thr[2]))
    req = ()
    if isinstance(e.get("qualifier"), dict) and e["qualifier"].get("requires") is not None:
        rq = e["qualifier"]["requires"]
        if not isinstance(rq, list) or not rq:
            raise KnowledgeSchemaError(f"requires 형식 오류 {e['id']}")
        req = tuple(to_concept(str(x)) for x in rq)
    obj = e["object"]
    if e["predicate"] == "DEPENDS_ON":
        obj = to_concept(obj)
    elif obj not in STATE_OBJECTS + DISEASE_OBJECTS:
        raise KnowledgeSchemaError(f"알 수 없는 object {obj} ({e['id']})")
    if e["predicate"] == "EXPLAINED_BY_STATE" and obj not in STATE_OBJECTS:
        raise KnowledgeSchemaError(f"EXPLAINED_BY_STATE 의 object 는 상태여야 함 ({e['id']})")
    return Relation(str(e["id"]), str(e["status"]).upper(), to_concept(str(e["subject"])), e["predicate"], obj, str(e["source"]), q,
                    req, str(e["subject"]))


@dataclass
class KnowledgeBase:
    relations: list
    origin: str = "UNSPECIFIED"           # RELATIONS_YAML / SYNTHETIC_FIXTURE
    skipped_non_use: list = field(default_factory=list)
    context: list = field(default_factory=list)          # USE_AS_CONTEXT_ONLY 원 항목 id — 추적·설명에만
    forbidden: list = field(default_factory=list)        # DO_NOT_USE 원 항목 id — 판정 출력에 나타나면 오류
    flags: dict = field(default_factory=dict)            # 구조화 변환표로 확정한 판정 영향(근거 관계 id 포함)
    trace_only: list = field(default_factory=list)       # USE 지만 판정 경로 없는 항목(개념 없음 등) — 추적용
    context_subjects: dict = field(default_factory=dict) # USE_AS_CONTEXT_ONLY 관계의 소견 개념 → 관계 id(판정 미사용, 별도 집계용)

    @classmethod
    def from_dicts(cls, entries: list, origin: str) -> "KnowledgeBase":
        rels, skipped, ids = [], [], set()
        for e in entries:
            r = relation_from_dict(e)
            if r.id in ids:
                raise KnowledgeSchemaError(f"중복 id {r.id}")
            ids.add(r.id)
            (rels if r.status == "USE" else skipped).append(r)
        return cls(rels, origin, skipped)

    def of(self, predicate: str, obj: str | None = None) -> list:
        return [r for r in self.relations if r.predicate == predicate and (obj is None or r.object == obj)]

    def subjects(self, predicate: str, obj: str) -> dict:
        out: dict = {}
        for r in self.of(predicate, obj):
            out.setdefault(r.subject, []).append(r)
        return out


# ── relations.yaml v1(지식 출처 감사 담당 스키마, 머리말 정의 그대로) → 내부 관계 ─────────────────────────
# 머리말 정의:
#   CAN_EXPLAIN                질환 상태가 이 소견을 보일 수 있다(배제 기준 아님)       → EXPLAINED_BY_STATE(상태)
#   SHARED_NONSPECIFIC         두 상태 모두에서 나타나 구별에 쓰지 못한다               → SHARED_NONSPECIFIC(구별 근거로 쓰지 않음)
#   DISCRIMINATING_FOR_REVIEW  공존 검토의 '추가 검토 근거'(확진·배제 기준 아님)        → DISCRIMINATES_FOR(PE)
#   RISK_FACTOR                PE 위험요인                                             → RISK_FACTOR_FOR(PE)
#   TEST_APPLICABILITY / NOT_INFORMATIVE / COEXISTENCE_PLAUSIBLE / ONTOLOGY_CONSTRAINT → 아래 구조화 변환표(관계 id 단위)
# algorithm_use_scope: USE 만 판정 근거, USE_AS_CONTEXT_ONLY 는 context(추적), DO_NOT_USE 는 forbidden(판정에 나오면 오류)
# 소견 개념 결정 규칙(추측 매핑 금지): finding.concept 가 어댑터 개념이고, finding.hpo 가 없거나 그 어댑터 개념의 HPO 와 같을 때만
#   어댑터 개념. 다르면(예: concept=CC_CHEST_PAIN, hpo=HP:0033771 흉막성) 확장 개념 'EXT:<hpo>' — 어댑터 개념과 연결하지 않는다(R060 준수).
#   좌우 수식어처럼 어댑터가 표현하지 못하는 조건(R036)도 확장 개념으로 둔다.
# 구조화 변환표(자유 서술 적용 조건 중 판정에 영향을 주는 것만, 관계 id 명시 — 사람 검토 대상):
V1_TABLE = {
    "R020": ("FLAG", "coexistence_plausible", "COPD 악화와 PE 공존·흉내 가능 → 공존 가설 허용 전제"),
    "R050": ("EXCLUSION_TEST", ("DDIMER", ("PRETEST_NON_HIGH_DOCUMENTED",)),
             "D-dimer 음성은 비고확률(저·중간/unlikely)에서만 배제 방향 근거 — 검사 전 확률 기록이 확인될 때만"),
    "R051": ("FLAG", "ddimer_positive_not_informative", "D-dimer 양성은 PE 근거 묶음에 넣지 않음"),
    "R070": ("FLAG", "low_prob_cannot_exclude", "저확률 임상 평가만으로 배제 불가 → NO_SIGNAL 대신 HOLD"),
    # 2026-11-24 1차 gate 반영: R041 의 원 조건은 '활성' 악성종양. 어댑터 HX_MALIGNANCY 는 과거 암 진단 코드 전체라 조건을 확인할 수 없다
    # → 적용 조건 ACTIVE_MALIGNANCY_DOCUMENTED 를 붙인 위험요인으로만 변환(입력 계약에 그 개념이 없으므로 항상 조건 미충족).
    "R041": ("RISK_REQUIRES", ("HX_MALIGNANCY", ("ACTIVE_MALIGNANCY_DOCUMENTED",)), "활성 악성 확인 시에만 위험요인"),
    # R035 객혈: limitations '단독으로 PE 시사로 쓰지 말 것' → DISCRIMINATES_FOR 로 변환하되 '단일 점수표 항목' 표시(단독 검토 칸 분리)
    "R035": ("DISC_SINGLE_ITEM", ("CC_HEMOPTYSIS", ()), "점수표 항목 1개 — 단독 검토 표시는 별도 칸, 'PE 시사' 해석 금지"),
}
V1_REQUIRED = ("id", "relation_type", "algorithm_use_scope", "finding", "source", "disease_state")
V1_TYPES = ("CAN_EXPLAIN", "SHARED_NONSPECIFIC", "DISCRIMINATING_FOR_REVIEW", "RISK_FACTOR", "TEST_APPLICABILITY", "NOT_INFORMATIVE",
            "COEXISTENCE_PLAUSIBLE", "ONTOLOGY_CONSTRAINT")
V1_SCOPES = ("USE", "USE_AS_CONTEXT_ONLY", "DO_NOT_USE")


def _v1_sources(src) -> str:
    items = src if isinstance(src, list) else [src]
    out = []
    for x in items:
        if not isinstance(x, dict) or not str(x.get("citation", "")).strip():
            raise KnowledgeSchemaError("출처(citation) 없는 항목")
        out.append(f"{x.get('id', '?')}:{x['citation']}[{x.get('verification', '?')}]")
    return "; ".join(out)


def _v1_subject(finding: dict) -> str | None:
    c, hpo = finding.get("concept"), finding.get("hpo")
    if c is None:
        return None
    if "|" in str(c):
        return None                               # 복수 개념(R062 등) — 단일 소견 관계가 아님
    if c in CONCEPTS and (hpo is None or CONCEPTS[c].get("hp") == hpo):
        return c
    return f"EXT:{hpo}" if hpo else f"EXT:{c}"


def kb_from_relations_v1(doc: dict) -> KnowledgeBase:
    entries = doc.get("relations")
    if not isinstance(entries, list):
        raise KnowledgeSchemaError("relations 목록 없음")
    rels, context, forbidden, trace_only, flags, ids, context_subjects = [], [], [], [], {}, set(), {}
    for e in entries:
        for k in V1_REQUIRED:
            if k not in e:
                raise KnowledgeSchemaError(f"필드 없음: {k} (항목 {e.get('id', '?')})")
        rid, rtype, scope = str(e["id"]), e["relation_type"], e["algorithm_use_scope"]
        if rid in ids:
            raise KnowledgeSchemaError(f"중복 id {rid}")
        ids.add(rid)
        if rtype not in V1_TYPES or scope not in V1_SCOPES:
            raise KnowledgeSchemaError(f"알 수 없는 relation_type/scope {rtype}/{scope} ({rid})")
        src = _v1_sources(e["source"])
        if scope == "DO_NOT_USE":
            forbidden.append(rid)
            continue
        if scope == "USE_AS_CONTEXT_ONLY":
            context.append(rid)
            cs = _v1_subject(e["finding"] or {})
            if cs:
                context_subjects.setdefault(cs, []).append(rid)
            continue
        states = e["disease_state"] if isinstance(e["disease_state"], list) else [e["disease_state"]]
        subj = _v1_subject(e["finding"] or {})
        if rid in V1_TABLE:
            kind, val, why = V1_TABLE[rid]
            if kind == "FLAG":
                flags[val] = rid
            elif kind == "EXCLUSION_TEST":
                c, req = val
                rels.append(Relation(rid, "USE", c, "EXCLUSION_TEST", "PE", src, (), req, c))
            elif kind == "RISK_REQUIRES":
                c, req = val
                rels.append(Relation(rid, "USE", c, "RISK_FACTOR_FOR", "PE", src, (), req, c))
            elif kind == "DISC_SINGLE_ITEM":
                c, _ = val
                rels.append(Relation(rid, "USE", c, "DISCRIMINATES_FOR", "PE", src, (), (), c))
                flags.setdefault("single_item_review", []).append(rid)
            continue
        if subj is None:
            trace_only.append(rid)
            continue
        if rtype == "CAN_EXPLAIN":
            for st in states:
                if st in STATE_OBJECTS:
                    rels.append(Relation(rid, "USE", subj, "EXPLAINED_BY_STATE", st, src, (), (), str(e["finding"].get("concept"))))
        elif rtype == "SHARED_NONSPECIFIC":
            rels.append(Relation(rid, "USE", subj, "SHARED_NONSPECIFIC", "PE", src, (), (), str(e["finding"].get("concept"))))
        elif rtype == "DISCRIMINATING_FOR_REVIEW":
            rels.append(Relation(rid, "USE", subj, "DISCRIMINATES_FOR", "PE", src, (), (), str(e["finding"].get("concept"))))
        elif rtype == "RISK_FACTOR":
            rels.append(Relation(rid, "USE", subj, "RISK_FACTOR_FOR", "PE", src, (), (), str(e["finding"].get("concept"))))
        else:
            trace_only.append(rid)                # TEST_APPLICABILITY·NOT_INFORMATIVE·COEXISTENCE 중 변환표에 없는 것 — 판정 영향 없음
    missing = [k for k in V1_TABLE if k not in ids]
    if missing:
        raise KnowledgeSchemaError(f"구조화 변환표의 관계 id 가 파일에 없음: {missing} — 지식 담당과 대조 필요")
    return KnowledgeBase(rels, "RELATIONS_YAML", [], context, forbidden, flags, trace_only, context_subjects)


def use_count_statement(kb: KnowledgeBase) -> dict:
    """USE 수 정합: 판정 관계 + 변환표 플래그 관계 + 추적 전용 = USE 항목 수(관계 id 고유)."""
    flag_ids = {v for v in kb.flags.values() if isinstance(v, str)} | {x for v in kb.flags.values() if isinstance(v, list) for x in v}
    ids = {r.id for r in kb.relations} | flag_ids | set(kb.trace_only)
    return {"use_ids_total": len(ids), "decision_relations": len({r.id for r in kb.relations}), "flag_only_ids": len(flag_ids - {r.id for r in kb.relations}),
            "trace_only": len(kb.trace_only), "trace_only_ids": list(kb.trace_only), "context": len(kb.context), "do_not_use": len(kb.forbidden)}


def load_relations(path: Path = RELATIONS_PATH) -> KnowledgeBase:
    if not Path(path).exists():
        raise KnowledgeNotReady(f"{path} 없음 — 지식 출처 감사 담당 결과 대기")
    import yaml
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("relations"), list) and doc["relations"] and "relation_type" in doc["relations"][0]:
        return kb_from_relations_v1(doc)          # 지식 담당 스키마 v1
    entries = doc.get("relations") if isinstance(doc, dict) else doc
    if not isinstance(entries, list):
        raise KnowledgeSchemaError("relations.yaml 최상위에 relations 목록이 없음 — 스키마 확인 필요")
    return KnowledgeBase.from_dicts(entries, "RELATIONS_YAML")

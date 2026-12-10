"""01B knowledge/relations.yaml(46관계) → 온톨로지 KnowledgeAssertion 변환기(산출물 6). 원본 YAML 은 읽기만 한다.

알고리즘
  입력  : relations.yaml(01B FREEZE 대상, SHA 확인) + 핵심 개념 모듈(modules/core_copd_pe.yaml)
  자료  : RESOLUTION 표(관계 id → 온톨로지 술어·주어·목적어·구조화 조건) — 사람이 읽고 검토할 수 있는 명시 표(46행)
          판단 의미 표지(semantic_tags)는 01B knowledge_loader.V1_TABLE(01B 사람 검토 변환표)에서 그대로 가져온다(새로 만들지 않음)
  단계  : 1 원본 SHA 확인(FREEZE.json 과 비교, 다르면 중단) 2 항목마다 RESOLUTION 조회(없으면 중단 — 추측 매핑 금지)
          3 (주어, 목적어) 쌍마다 단언 1건 생성. 원 필드 전부 보존(적용 조건·근거 서술·출처 목록·확인 수준·제한·확실성·범위)
          4 사용 범위 USE/USE_AS_CONTEXT_ONLY/DO_NOT_USE → ACTIVE_FOR_REASONING/REFERENCE_ONLY/PROHIBITED_FOR_REASONING
          5 끝난 뒤 원본 SHA 재확인(불변)
  출력  : OntologyStore(핵심 모듈 + 마이그레이션 단언), MigrationReport
  복잡도: 관계 n·쌍 k → O(n·k) 시간, O(n·k) 공간(n=46)
  실패  : SHA 불일치, RESOLUTION 누락·초과, 개념 미존재, V1_TABLE 항목 누락 → MigrationError(조용한 대체 없음)
"""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .data_guard import check_path
from .schema import EvidenceSource, KnowledgeAssertion, SourceRef
from .store import MODULE_DIR, OntologyStore, load_module

EXP = Path(__file__).resolve().parents[2]
D01B = EXP / "exp_do01b_coexistence"
RELATIONS_PATH = D01B / "knowledge" / "relations.yaml"
FREEZE_PATH = D01B / "FREEZE.json"
MIGRATION_DATE = "2026-11-24"

SCOPE2USE = {"USE": "ACTIVE_FOR_REASONING", "USE_AS_CONTEXT_ONLY": "REFERENCE_ONLY", "DO_NOT_USE": "PROHIBITED_FOR_REASONING"}

C = "MM:"
EX, PR, PE = C + "COPD_EXACERBATION", C + "COPD_PRESENT", C + "PE"
# 관계 id → (온톨로지 술어, 주어 목록, 목적어 목록, 구조화 적용 조건, 결과 극성)
# 주어×목적어 곱으로 단언을 만든다. CAN_EXPLAIN 은 '상태 → 소견', HAS_RISK_FACTOR 는 '질병 → 위험요인' 방향(사양 관계 방향).
RESOLUTION: dict[str, tuple] = {
    "R001": ("CAN_EXPLAIN", [PR], [C + "CC_DYSPNEA"], (), None),
    "R002": ("CAN_EXPLAIN", [PR], [C + "CC_COUGH"], (), None),
    "R003": ("CAN_EXPLAIN", [PR], [C + "INCREASED_SPUTUM"], (), None),
    "R004": ("CAN_EXPLAIN", [PR], [C + "SPO2"], (), None),
    "R010": ("CAN_EXPLAIN", [EX], [C + "CC_DYSPNEA"], (), None),
    "R011": ("CAN_EXPLAIN", [EX], [C + "RR"], (), None),
    "R012": ("CAN_EXPLAIN", [EX], [C + "HR"], (), None),
    "R013": ("CAN_EXPLAIN", [EX], [C + "SPO2"], (), None),
    "R014": ("CAN_EXPLAIN", [EX], [C + "CC_CHEST_PAIN"], (), None),
    "R015": ("DISCRIMINATING_FOR_REVIEW", [C + "RESP_INFECTION_SIGNS"], [EX], (), None),
    "R016": ("COEXISTENCE_PLAUSIBLE", [C + "EXACERBATION_CAUSE_UNKNOWN"], [EX], (), None),
    "R020": ("COEXISTENCE_PLAUSIBLE", [EX], [PE], (), None),
    "R021": ("SHARED_NONSPECIFIC", [C + "CC_DYSPNEA"], [EX, PE], (), None),
    "R022": ("SHARED_NONSPECIFIC", [C + "RR"], [EX, PE], (), None),
    "R023": ("SHARED_NONSPECIFIC", [C + "HR"], [EX, PE], (), None),
    "R024": ("SHARED_NONSPECIFIC", [C + "SPO2"], [EX, PE], (), None),
    "R030": ("DISCRIMINATING_FOR_REVIEW", [C + "RR"], [PE], (), None),
    "R031": ("DISCRIMINATING_FOR_REVIEW", [C + "BNP_RESULT_ELEVATED"], [PE], (), "POSITIVE"),
    "R032": ("DISCRIMINATING_FOR_REVIEW", [C + "PACO2_DECREASE_5MMHG"], [PE], (), None),
    "R033": ("DISCRIMINATING_FOR_REVIEW", [C + "PLEURITIC_CHEST_PAIN"], [PE], (), None),
    "R034": ("DISCRIMINATING_FOR_REVIEW", [C + "HEART_FAILURE_SIGNS"], [PE], (), None),
    "R035": ("DISCRIMINATING_FOR_REVIEW", [C + "CC_HEMOPTYSIS"], [PE], (), None),
    "R036": ("DISCRIMINATING_FOR_REVIEW", [C + "UNILATERAL_LEG_PAIN_OR_SWELLING"], [PE], (), None),
    "R040": ("HAS_RISK_FACTOR", [PE], [C + "HX_VTE"], (), None),
    "R041": ("HAS_RISK_FACTOR", [PE], [C + "HX_MALIGNANCY"], (C + "ACTIVE_MALIGNANCY_DOCUMENTED",), None),
    "R042": ("HAS_RISK_FACTOR", [PE], [C + "HX_RECENT_SURGERY_OR_FRACTURE"], (), None),
    "R043": ("HAS_RISK_FACTOR", [PE], [C + "HX_IMMOBILIZATION"], (), None),
    "R044": ("HAS_RISK_FACTOR", [PE], [C + "HX_AF"], (), None),
    "R045": ("HAS_RISK_FACTOR", [PE], [C + "AGE_OVER_65"], (), None),
    "R050": ("WEAKENS_HYPOTHESIS", [C + "DDIMER_RESULT_NEGATIVE"], [PE], (C + "PRETEST_NON_HIGH_DOCUMENTED",), "NEGATIVE"),
    "R051": ("NOT_INFORMATIVE_FOR", [C + "DDIMER_RESULT_POSITIVE"], [PE], (), "POSITIVE"),
    "R052": ("HAS_APPLICABILITY_CONDITION", [C + "DDIMER"], [C + "COND_DDIMER_LOW_SPECIFICITY"], (), None),
    "R053": ("HAS_APPLICABILITY_CONDITION", [C + "DDIMER"], [C + "COND_DDIMER_ADJUSTED_CUTOFF"], (), None),
    "R054": ("HAS_APPLICABILITY_CONDITION", [C + "REVISED_GENEVA"], [C + "COND_GENEVA_POPULATION"], (), None),
    "R055": ("HAS_APPLICABILITY_CONDITION", [C + "WELLS_PE"], [C + "COND_WELLS"], (), None),
    "R056": ("HAS_APPLICABILITY_CONDITION", [C + "YEARS_ALGORITHM"], [C + "COND_YEARS"], (), None),
    "R057": ("HAS_APPLICABILITY_CONDITION", [C + "PERC"], [C + "COND_PERC"], (), None),
    "R058": ("NOT_INFORMATIVE_FOR", [C + "PERC_POSITIVE"], [PE], (), "POSITIVE"),
    "R059": ("HAS_APPLICABILITY_CONDITION", [C + "CTPA"], [C + "COND_CTPA_HIGH_PROB"], (), None),
    "R070": ("NOT_INFORMATIVE_FOR", [C + "LOW_PRETEST_ASSESSMENT_ONLY"], [PE], (), None),
    "R071": ("NOT_INFORMATIVE_FOR", [C + "PHYSICIAN_NOT_SUSPECTING_PE"], [PE], (), None),
    "R072": ("COEXISTENCE_PLAUSIBLE", [EX], [PE], (), None),
    "R073": ("NOT_INFORMATIVE_FOR", [C + "ACTIVE_PE_SEARCH_STRATEGY"], [EX, PE], (), None),
    "R060": ("MUST_NOT_MAP_TO", [C + "CC_CHEST_PAIN"], [C + "PLEURITIC_CHEST_PAIN"], (), None),
    "R061": ("MUST_NOT_MAP_TO", [C + "CC_LEG_PAIN_OR_SWELLING"], [C + "DVT"], (), None),
    "R062": ("NOT_INFORMATIVE_FOR", [C + "RR", C + "HR", C + "SPO2"], [EX, PE], (), None),
}


class MigrationError(RuntimeError):
    pass


@dataclass
class MigrationReport:
    yaml_sha_before: str
    yaml_sha_after: str
    freeze_sha: str
    n_relations: int
    n_assertions: int
    by_scope: dict
    tags: dict
    per_relation: dict = field(default_factory=dict)   # rid → [assertion_id]


def sha256_file(p: Path) -> str:
    check_path(p)
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def freeze_relations_sha() -> str:
    check_path(FREEZE_PATH)
    return json.loads(FREEZE_PATH.read_text(encoding="utf-8"))["relations_yaml"]


def _v1_table() -> dict:
    """01B 사람 검토 변환표(V1_TABLE)를 읽기 전용 import. 판단 의미 표지의 유일한 출처."""
    p = str(D01B)
    if p not in sys.path:
        sys.path.insert(0, p)
    import knowledge_loader as KL  # noqa: E402  (읽기 전용)
    return KL.V1_TABLE


def tags_from_v1_table(v1: dict) -> dict:
    out: dict = {}
    for rid, (kind, val, _why) in v1.items():
        if kind == "FLAG":
            out[rid] = (f"FLAG:{val}",)
        elif kind == "EXCLUSION_TEST":
            out[rid] = ("EXCLUSION_TEST",)
        elif kind == "RISK_REQUIRES":
            out[rid] = ("RISK_REQUIRES_CONDITION",)
        elif kind == "DISC_SINGLE_ITEM":
            out[rid] = ("SINGLE_SCORE_ITEM",)
    return out


def _refs(src) -> tuple:
    items = src if isinstance(src, list) else [src]
    out = []
    for x in items:
        if not isinstance(x, dict) or not str(x.get("citation", "")).strip():
            raise MigrationError("출처(citation) 없는 항목 — 변환 중단")
        out.append(SourceRef(str(x.get("id", "?")), str(x["citation"]), str(x.get("url", "")), str(x.get("location", "")),
                             str(x.get("verification", ""))))
    return tuple(out)


def _version_of(ref: SourceRef) -> str:
    if ref.source_id == "L1":
        return "hp/releases/2026-09-01"
    if ref.source_id == "L2":
        return "dismech commit eaa5fe99"
    return "AS_CITED(source_refs 서지 참조)"


def _src_type(ref: SourceRef, evidence_level: str) -> str:
    if evidence_level in ("GUIDELINE", "INTERNATIONAL_STRATEGY_REPORT"):
        return "Guideline"
    if ref.source_id.startswith("L"):
        return "EvidenceSource"
    return "ResearchArticle"


def load_relations_doc(path: Path = RELATIONS_PATH) -> dict:
    import yaml
    check_path(path)
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def build_core_store(include_migration: bool = True, relations_path: Path = RELATIONS_PATH,
                     check_freeze: bool = True) -> tuple[OntologyStore, MigrationReport | None]:
    store = OntologyStore()
    load_module(store, MODULE_DIR / "core_copd_pe.yaml")
    if not include_migration:
        return store, None
    rep = migrate_into(store, relations_path, check_freeze)
    return store, rep


def migrate_into(store: OntologyStore, relations_path: Path = RELATIONS_PATH, check_freeze: bool = True) -> MigrationReport:
    before = sha256_file(relations_path)
    fz = freeze_relations_sha()
    if check_freeze and before != fz:
        raise MigrationError(f"relations.yaml SHA 가 01B FREEZE 와 다름({before[:12]} != {fz[:12]}) — 변환 중단")
    doc = load_relations_doc(relations_path)
    entries = doc.get("relations")
    if not isinstance(entries, list):
        raise MigrationError("relations 목록 없음")
    ids = [str(e["id"]) for e in entries]
    if len(set(ids)) != len(ids):
        raise MigrationError("중복 관계 id")
    missing, extra = sorted(set(ids) - set(RESOLUTION)), sorted(set(RESOLUTION) - set(ids))
    if missing or extra:
        raise MigrationError(f"RESOLUTION 표 불일치 missing={missing} extra={extra} — 추측 매핑 금지")
    v1 = _v1_table()
    tags = tags_from_v1_table(v1)
    if set(v1) - set(ids):
        raise MigrationError(f"V1_TABLE 관계가 파일에 없음 {sorted(set(v1) - set(ids))}")
    per, by_scope = {}, {}
    for order, e in enumerate(entries):
        rid = str(e["id"])
        pred, subs, objs, conds, pol = RESOLUTION[rid]
        for cid in list(subs) + list(objs) + list(conds):
            if cid not in store.concepts:
                raise MigrationError(f"{rid}: 개념 {cid} 없음(핵심 모듈 확인)")
        refs = _refs(e["source"])
        for r in refs:
            store.add_source(EvidenceSource(r.source_id, r.citation, _src_type(r, e["evidence_level"]), _version_of(r), r.url))
        scope = e["algorithm_use_scope"]
        by_scope[scope] = by_scope.get(scope, 0) + 1
        disease = e["disease"] if isinstance(e["disease"], list) else [e["disease"]]
        states = e["disease_state"] if isinstance(e["disease_state"], list) else [e["disease_state"]]
        legacy = {"relation_type": e["relation_type"], "algorithm_use_scope": scope, "finding": dict(e["finding"] or {}),
                  "disease": list(disease), "disease_state": list(states), "discriminative_evidence": e["discriminative_evidence"],
                  "order": order, "relations_yaml_sha256": before}
        per[rid] = []
        k = 0
        for s in subs:
            for o in objs:
                aid = f"MIG-{rid}" if len(subs) * len(objs) == 1 else f"MIG-{rid}#{k + 1}"
                a = KnowledgeAssertion(
                    assertion_id=aid, relation_id=rid, subject_id=s, predicate=pred, object_id=o, source_id=refs[0].source_id,
                    source_version=_version_of(refs[0]), source_location=refs[0].location, evidence_type=str(e["evidence_level"]),
                    applicability_conditions=str(e["applicability_conditions"]),
                    population_scope="01B 원본에 별도 필드 없음 — applicability_conditions·limitations 원문 참조",
                    clinical_context=f"{'+'.join(disease)}:{'+'.join(states)}", limitations=str(e["limitations"]),
                    validation_status="UNVALIDATED", permitted_use=SCOPE2USE[scope], created_at="2026-11-24", updated_at=MIGRATION_DATE,
                    required_conditions=tuple(conds), result_polarity=pol, qualifiers=(), source_refs=refs, certainty=str(e["certainty"]),
                    semantic_tags=tags.get(rid, ()), legacy=tuple(sorted({**legacy, "sub_index": k}.items(), key=lambda kv: kv[0])),
                    module="core_copd_pe:migrated_01b")
                store.add_assertion(a)
                per[rid].append(aid)
                k += 1
    after = sha256_file(relations_path)
    if after != before:
        raise MigrationError("변환 중 원본 relations.yaml 이 바뀜")
    store.built_from["relations_yaml"] = before
    store.modules.append("migrated_01b_relations")
    return MigrationReport(before, after, fz, len(entries), sum(len(v) for v in per.values()), by_scope,
                           {k: v for k, v in tags.items()}, per)

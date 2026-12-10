"""일반 지식 저장소(OntologyStore) + 데이터 모듈 로더(산출물 8: 질병 계층 로더의 저장 계층).

자료구조
- concepts: dict[concept_id → Concept]
- assertions: dict[assertion_id → KnowledgeAssertion] (삽입 순서 보존 — 01B 관계 순서 재현에 필요)
- 색인: by_subject[(predicate, subject)] / by_object[(predicate, object)] → assertion_id 목록, code_index[(system, code)] → concept_id 목록,
  parents/children: IS_A(HAS_SUBTYPE 는 역방향으로 정규화) 인접 목록. 모든 색인은 add 시 O(1) 갱신.
- 일반 저장소는 환자층(G) 유형 개념을 거부한다(일반 지식 ↔ 환자 기록 분리).
- 새 질병은 modules/*.yaml 데이터로만 추가한다(엔진 코드 수정 없음). 모듈 로더는 단언을 '검증 없이' 넣고, 검증은 validators.py 가 따로 한다
  (자동 수정 금지 — 오류는 보고만).
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from . import ONTOLOGY_SCHEMA_VERSION
from .data_guard import check_path
from .schema import (PATIENT_LAYER_TYPES, CodeMapping, Concept, EvidenceSource, KnowledgeAssertion, KnowledgeVersionInfo, SourceRef)

MODULE_DIR = Path(__file__).resolve().parents[1] / "modules"


class StoreError(ValueError):
    pass


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


class OntologyStore:
    def __init__(self, name: str = "medmap-do02b"):
        self.name = name
        self.concepts: dict[str, Concept] = {}
        self.assertions: dict[str, KnowledgeAssertion] = {}
        self.sources: dict[str, EvidenceSource] = {}
        self.source_citation_variants: dict[str, set] = defaultdict(set)
        self.by_subject: dict[tuple, list] = defaultdict(list)
        self.by_object: dict[tuple, list] = defaultdict(list)
        self.by_relation: dict[str, list] = defaultdict(list)
        self.code_index: dict[tuple, list] = defaultdict(list)
        self.code_str_index: dict[str, list] = defaultdict(list)   # 'code' 또는 'SYSTEM:code' → [(system, code, concept_id)]
        self.parents: dict[str, list] = defaultdict(list)    # child → [(parent, assertion_id)]
        self.children: dict[str, list] = defaultdict(list)   # parent → [(child, assertion_id)]
        self.modules: list[str] = []
        self.built_from: dict = {}

    # ── 개념 ──
    def add_concept(self, c: Concept) -> Concept:
        if c.concept_type in PATIENT_LAYER_TYPES or c.layer != "GENERAL":
            raise StoreError(f"일반 저장소에 환자층 개념 금지: {c.concept_id} ({c.concept_type})")
        prev = self.concepts.get(c.concept_id)
        if prev is not None:
            if prev != c:
                raise StoreError(f"같은 concept_id 다른 정의(덮어쓰기 금지): {c.concept_id}")
            return prev
        self.concepts[c.concept_id] = c
        for m in c.codes:
            self.code_index[(m.system, m.code)].append(c.concept_id)
            for key in {m.code, f"{m.system}:{m.code}"}:
                self.code_str_index[key].append((m.system, m.code, c.concept_id))
        return c

    # ── 출처 ──
    def add_source(self, s: EvidenceSource) -> None:
        if s.source_id not in self.sources:
            self.sources[s.source_id] = s
        self.source_citation_variants[s.source_id].add(s.citation)

    # ── 단언 ──
    def add_assertion(self, a: KnowledgeAssertion) -> KnowledgeAssertion:
        if a.assertion_id in self.assertions:
            if self.assertions[a.assertion_id] != a:
                raise StoreError(f"같은 assertion_id 다른 내용(덮어쓰기 금지): {a.assertion_id}")
            return a
        self.assertions[a.assertion_id] = a
        self.by_subject[(a.predicate, a.subject_id)].append(a.assertion_id)
        self.by_object[(a.predicate, a.object_id)].append(a.assertion_id)
        self.by_relation[a.relation_id].append(a.assertion_id)
        if a.predicate == "IS_A":
            self.parents[a.subject_id].append((a.object_id, a.assertion_id))
            self.children[a.object_id].append((a.subject_id, a.assertion_id))
        elif a.predicate == "HAS_SUBTYPE":
            self.parents[a.object_id].append((a.subject_id, a.assertion_id))
            self.children[a.subject_id].append((a.object_id, a.assertion_id))
        return a

    def remove_assertion(self, assertion_id: str) -> KnowledgeAssertion:
        """영향 추적(Q15)·변경 검증용. 색인도 함께 갱신."""
        a = self.assertions.pop(assertion_id)
        self.by_subject[(a.predicate, a.subject_id)].remove(assertion_id)
        self.by_object[(a.predicate, a.object_id)].remove(assertion_id)
        self.by_relation[a.relation_id].remove(assertion_id)
        if a.predicate in ("IS_A", "HAS_SUBTYPE"):
            ch, pa = (a.subject_id, a.object_id) if a.predicate == "IS_A" else (a.object_id, a.subject_id)
            self.parents[ch].remove((pa, assertion_id))
            self.children[pa].remove((ch, assertion_id))
        return a

    def copy(self) -> "OntologyStore":
        s = OntologyStore(self.name)
        for c in self.concepts.values():
            s.add_concept(c)
        for src in self.sources.values():
            s.add_source(src)
        for k, v in self.source_citation_variants.items():
            s.source_citation_variants[k] |= v
        for a in self.assertions.values():
            s.add_assertion(a)
        s.modules = list(self.modules)
        s.built_from = dict(self.built_from)
        return s

    # ── 조회 기본 ──
    def out(self, subject: str, predicate: str) -> list[KnowledgeAssertion]:
        return [self.assertions[i] for i in self.by_subject.get((predicate, subject), ())]

    def inc(self, obj: str, predicate: str) -> list[KnowledgeAssertion]:
        return [self.assertions[i] for i in self.by_object.get((predicate, obj), ())]

    def of_predicate(self, predicate: str) -> list[KnowledgeAssertion]:
        return [a for a in self.assertions.values() if a.predicate == predicate]

    def resolve(self, concept_or_code: str) -> list[str]:
        """concept_id 이면 그대로, 'SYSTEM:code' 또는 HPO 'HP:xxxx' 이면 EXACT_MATCH 로 연결된 개념만(BROAD/RELATED 로 해석하지 않음)."""
        if concept_or_code in self.concepts:
            return [concept_or_code]
        out = []
        for sysname, code, cid in self.code_str_index.get(concept_or_code, ()):
            if any(m.system == sysname and m.code == code and m.match == "EXACT_MATCH" for m in self.concepts[cid].codes):
                out.append(cid)
        return sorted(set(out))

    def by_legacy(self) -> dict:
        return {c.legacy_m3_id: c.concept_id for c in self.concepts.values() if c.legacy_m3_id}

    # ── 버전 ──
    def version_hash(self) -> str:
        """개념·단언·출처의 정규화 JSON SHA-256(삽입 순서 무관). 지식 변경 추적용(KnowledgeVersion)."""
        h = hashlib.sha256()
        for cid in sorted(self.concepts):
            h.update(_canon(asdict(self.concepts[cid])).encode())
        for aid in sorted(self.assertions):
            h.update(_canon(asdict(self.assertions[aid])).encode())
        for sid in sorted(self.sources):
            h.update(_canon(asdict(self.sources[sid])).encode())
        return h.hexdigest()

    def version_info(self) -> KnowledgeVersionInfo:
        return KnowledgeVersionInfo(self.version_hash(), len(self.concepts), len(self.assertions), tuple(self.modules),
                                    ONTOLOGY_SCHEMA_VERSION, dict(self.built_from))

    # ── 직렬화 ──
    def to_dict(self) -> dict:
        return {"name": self.name, "schema_version": ONTOLOGY_SCHEMA_VERSION, "modules": self.modules,
                "concepts": [asdict(c) for c in self.concepts.values()], "assertions": [asdict(a) for a in self.assertions.values()],
                "sources": [asdict(s) for s in self.sources.values()]}


# ── 데이터 모듈 로더 ─────────────────────────────────────────────────────────────────────
def _tuplize(v):
    if isinstance(v, list):
        return tuple(_tuplize(x) for x in v)
    if isinstance(v, dict):
        return tuple((k, _tuplize(x)) for k, x in v.items())
    return v


def concept_from_dict(d: dict, module: str) -> Concept:
    codes = tuple(CodeMapping(**m) for m in d.get("codes", ()))
    return Concept(d["concept_id"], d["concept_type"], d["label"], "GENERAL", codes, d.get("legacy_m3_id"), module,
                   bool(d.get("synthetic", False)), d.get("definition_source", ""), _tuplize(d.get("components", [])),
                   _tuplize(d.get("attrs", {})))


def assertion_from_dict(d: dict, module: str, defaults: dict) -> KnowledgeAssertion:
    x = {**defaults, **d}
    refs = tuple(SourceRef(**r) for r in x.get("source_refs", ()))
    return KnowledgeAssertion(
        x["assertion_id"], x.get("relation_id", x["assertion_id"]), x["subject_id"], x["predicate"], x["object_id"], x["source_id"],
        str(x["source_version"]), x["source_location"], x["evidence_type"], x["applicability_conditions"], x["population_scope"],
        x["clinical_context"], x["limitations"], x["validation_status"], x["permitted_use"], str(x["created_at"]), str(x["updated_at"]),
        tuple(x.get("required_conditions", ())), x.get("result_polarity"), _tuplize(x.get("qualifiers", {})), refs, x.get("certainty", ""),
        tuple(x.get("semantic_tags", ())), _tuplize(x.get("legacy", {})), x.get("conflict_group"), module)


def load_module(store: OntologyStore, path: Path) -> dict:
    """modules/*.yaml 하나를 저장소에 추가. 반환: {'module', 'concepts', 'assertions', 'sources'} 개수.
    모듈 파일 형식: module, version, description, sources[], concepts[], assertions[], assertion_defaults{}."""
    import yaml
    path = Path(path)
    check_path(path)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    mod = doc["module"]
    if mod in store.modules:
        raise StoreError(f"모듈 중복 로드: {mod}")
    n = {"module": mod, "concepts": 0, "assertions": 0, "sources": 0}
    for s in doc.get("sources", ()):
        store.add_source(EvidenceSource(**s))
        n["sources"] += 1
    for c in doc.get("concepts", ()):
        store.add_concept(concept_from_dict(c, mod))
        n["concepts"] += 1
    defaults = doc.get("assertion_defaults", {})
    for a in doc.get("assertions", ()):
        store.add_assertion(assertion_from_dict(a, mod, defaults))
        n["assertions"] += 1
    store.modules.append(mod)
    store.built_from[mod] = hashlib.sha256(path.read_bytes()).hexdigest()
    return n


def available_modules() -> list[Path]:
    return sorted(MODULE_DIR.glob("*.yaml"))

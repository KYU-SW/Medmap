"""RDF(Turtle) 내보내기 — 교환용 직렬화만. RDF/OWL 추론기는 쓰지 않는다(외부 라이브러리 없음).

- 개념: mm:<id> a mmo:<ConceptType> ; rdfs:label ; skos:exactMatch/broadMatch/... (코드 IRI 는 문자열 리터럴로 — 공식 IRI 규약 미검증)
- 일반 계층: IS_A 를 rdfs:subClassOf 로(출처별 단언 id 는 주석이 아니라 reified 단언에 남김)
- 단언: RDF 표준 reification(rdf:Statement + rdf:subject/predicate/object) + 출처·사용 허용·적용 조건 속성
- 라이선스: SNOMED·UMLS 용어 문자열은 내보내지 않는다(개념 라벨은 MedMap 작성 라벨, 코드는 ID 만).
OWL 클래스 공리·제약(owl:Restriction)은 만들지 않는다 → '형식 온톨로지 추론 가능' 주장 불가(보고서 참조).
"""
from __future__ import annotations

from .store import OntologyStore

PREFIX = """@prefix mm: <https://medmap.local/do02b/id/> .
@prefix mmo: <https://medmap.local/do02b/schema#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
"""
SKOS = {"EXACT_MATCH": "skos:exactMatch", "BROAD_MATCH": "skos:broadMatch", "NARROW_MATCH": "skos:narrowMatch",
        "RELATED_MATCH": "skos:relatedMatch"}


def _iri(cid: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else f"_{ord(ch):x}_" for ch in cid)
    return f"mm:{safe}"


def _lit(s) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def to_turtle(store: OntologyStore, include_synthetic: bool = False) -> str:
    lines = [PREFIX]
    for c in sorted(store.concepts.values(), key=lambda x: x.concept_id):
        if c.synthetic and not include_synthetic:
            continue
        lines.append(f"{_iri(c.concept_id)} a mmo:{c.concept_type} ; rdfs:label {_lit(c.label)} ; mmo:module {_lit(c.module)} .")
        for m in c.codes:
            lines.append(f"{_iri(c.concept_id)} {SKOS[m.match]} {_lit(m.system + ':' + m.code)} .")
    for a in sorted(store.assertions.values(), key=lambda x: x.assertion_id):
        if a.is_synthetic and not include_synthetic:
            continue
        if a.predicate == "IS_A" and a.permitted_use == "ACTIVE_FOR_REASONING":
            lines.append(f"{_iri(a.subject_id)} rdfs:subClassOf {_iri(a.object_id)} .")
        st = _iri("assertion/" + a.assertion_id)
        lines.append(f"{st} a rdf:Statement ; rdf:subject {_iri(a.subject_id)} ; rdf:predicate mmo:{a.predicate} ; "
                     f"rdf:object {_iri(a.object_id)} ; mmo:relationId {_lit(a.relation_id)} ; mmo:sourceId {_lit(a.source_id)} ; "
                     f"mmo:permittedUse {_lit(a.permitted_use)} ; mmo:validationStatus {_lit(a.validation_status)} ; "
                     f"mmo:evidenceType {_lit(a.evidence_type)} .")
    return "\n".join(lines) + "\n"


def turtle_stats(ttl: str) -> dict:
    body = [ln for ln in ttl.splitlines() if ln and not ln.startswith("@prefix")]
    return {"statements": len(body), "all_terminated": all(ln.rstrip().endswith(" .") for ln in body)}

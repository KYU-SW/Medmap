"""표준 코드 매핑 인터페이스(산출물 7).

- concept_codes / lookup_code: 저장소 안의 개념 ↔ 코드 조회(매핑 정확도 SKOS 의미 그대로 반환).
- evidence_mapping_decision: 02A 근거(contract.ClinicalEvidence)의 매핑 상태로 추론 사용 가능 여부 결정.
    EXACT_MATCH  → 추론 사용 가능
    BROAD_MATCH / NARROW_MATCH / RELATED_MATCH → 참조만(보존, 추론 미사용)
      방향 정의는 02A CONCEPT_DICTIONARY(BROAD = 온톨로지 개념이 더 넓음)를 따르되, 계약에 방향이 아직 명시되지 않아
      (CONTRACT_CHANGES 02A-5) 양방향 모두 보수적으로 추론에서 뺀다 — BROAD→EXACT 승격 금지, 상위 표현 → 하위 개념 승격 금지
    UNMAPPED     → 삭제하지 않고 보존, 추론 미사용
  그리고 MUST_NOT_MAP_TO 제약(01B R060·R061)을 검사한다: provenance['mapped_from_concept'] → 이 개념이 금지 방향이면 거부.
- OfficialIdIndex: tools/extract_official_ids.py 가 만든 ID 존재·활성 파일을 읽는 조회기(라이선스 자료 원문 없이 ID 만).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .data_guard import check_path
from .schema import CodeMapping
from .store import MODULE_DIR, OntologyStore

OFFICIAL_IDS_PATH = MODULE_DIR / "official_ids_20261124.json"
REASONING_MATCHES = ("EXACT_MATCH",)


def concept_codes(store: OntologyStore, cid: str) -> list[CodeMapping]:
    return list(store.concepts[cid].codes)


def lookup_code(store: OntologyStore, system: str, code: str) -> list[tuple[str, str]]:
    """(concept_id, match) 목록. EXACT 이 아닌 매핑도 match 와 함께 돌려준다(호출자가 승격하지 않도록)."""
    out = []
    for cid in store.code_index.get((system, code), ()):
        for m in store.concepts[cid].codes:
            if m.system == system and m.code == code:
                out.append((cid, m.match))
    return out


@dataclass(frozen=True)
class MappingDecision:
    concept_id: str | None
    usable_for_reasoning: bool
    reason: str


def evidence_mapping_decision(store: OntologyStore, ev) -> MappingDecision:
    ms = ev.mapping_status.value if hasattr(ev.mapping_status, "value") else str(ev.mapping_status)
    if ms == "UNMAPPED":
        return MappingDecision(None, False, "UNMAPPED_PRESERVED")
    cands = store.resolve(ev.concept_id)
    if not cands:
        return MappingDecision(None, False, f"CONCEPT_NOT_IN_ONTOLOGY:{ev.concept_id}")
    if len(cands) > 1:
        return MappingDecision(None, False, f"AMBIGUOUS_CODE:{'|'.join(cands)}")
    cid = cands[0]
    src = (ev.provenance or {}).get("mapped_from_concept")
    if src:
        src_ids = store.resolve(src) or [src]
        for s in src_ids:
            for a in store.out(s, "MUST_NOT_MAP_TO"):
                if a.object_id == cid:
                    return MappingDecision(cid, False, f"MAPPING_PROHIBITED:{a.relation_id}")
    if ms not in REASONING_MATCHES:
        return MappingDecision(cid, False, f"REFERENCE_ONLY_MAPPING:{ms}")
    return MappingDecision(cid, True, f"OK:{ms}")


class OfficialIdIndex:
    def __init__(self, path: Path = OFFICIAL_IDS_PATH):
        check_path(path)
        self.doc = json.loads(Path(path).read_text(encoding="utf-8"))

    def exists(self, system: str, code: str) -> bool | None:
        """True/False = 로컬 공식 원본에서 확인, None = 이 색인이 다루지 않는 체계(MONDO·UCUM 등 — 원본 미보유)."""
        d = self.doc
        if system == "SNOMEDCT":
            v = d["SNOMEDCT"].get(code)
            return bool(v and v["exists"] and v["active"]) if v else False
        if system == "HPO":
            v = d["HPO"].get(code)
            return bool(v and v["exists"] and v["active"]) if v else False
        sab = {"NCIT": "NCI", "LOINC": "LNC", "RXNORM": "RXNORM", "HGNC": "HGNC", "ICD10CM": "ICD10CM"}.get(system)
        if sab is None:
            return None
        v = d["UMLS"].get(sab, {}).get(code)
        return bool(v and v.get("exists")) if v else False

    def isa_edges(self) -> set:
        return {tuple(x) for x in self.doc["isa"]}

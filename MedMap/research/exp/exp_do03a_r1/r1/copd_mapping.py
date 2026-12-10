"""COPD: 일반 질병 개념 + 환자별 진단 기록 + 표준 매핑 + 진단 상태·시간 (사양 §6).

구조
  1 일반 질병 개념     : 02B MM:COPD(SNOMED CT 13645005 EXACT) — 일반 지식층(환자 사실 아님). 상태 개념 MM:COPD_PRESENT·MM:COPD_EXACERBATION.
  2 환자별 진단 기록   : DiagnosisRecord — 원 코드·코드 체계·기록(이용 가능) 시점·출처·방문 키를 그대로 보존(환자층, 로컬 전용).
  3 표준 매핑          : StandardMappingTable — 로컬 표준 자료(UMLS CUI 동일성·SNOMED IS_A)에서 ID 로만 확인한 결과.
                         **공식 ICD-10-CM/ICD-9-CM ↔ SNOMED 맵을 쓴 것이 아니다** → 주 변형 이름 LOCAL_TERM_CONFIRMED(로컬 용어 확인).
                         확인 안 된 코드의 '미전달'은 COPD 부재가 아니다(491.2x·496 은 CMS 등 COPD 정의에 포함되는 코드).(knowledge/copd_terminology_ids.json,
                         tools/extract_copd_terminology_ids.py). 코드 → 질병 개념 연결 종류:
       EXACT_SAME_CONCEPT  원 코드의 UMLS CUI 가 SNOMED 13645005 의 CUI 와 같음(같은 개념)               → 투영
       SUBTYPE_LOCAL_ISA    원 코드의 CUI 에 연결된 활성 SNOMED 개념이 13645005 로 가는 IS_A 경로를 가짐(하위 질병) → 상위 개념으로 투영
                           (하위 → 상위 함의는 진리 보존. 02B '상위 개념만 유도' 규칙과 같음. 반대 방향 승격은 하지 않음)
       BROADER_THAN_DISEASE 원 코드 개념이 COPD 의 상위(더 넓음)                                         → 투영 금지(하위 승격 금지)
       UNVERIFIED          CUI·SNOMED 연결 또는 IS_A 경로 미확인, 표에 없음                                 → 보존만(정확 매핑 미확인)
       RESEARCHER_DEFINED  (민감도 변형 COHORT_DEFINITION 전용) 01A 연구자 코드 목록(is_copd) — 공식 매핑 아님을 명시
  4 진단 상태·시간     : DiagnosisStatus(실제 기록/의심/연구 가설/관련 증상만/정확 매핑 미확인) × DiseaseState(활성 불명 등).
                         진단 기록 ≠ 현재 악화 판단(J44.1 이전 기록은 '악화 상태'를 활성화하지 않는다). 표현형만으로 COPD 확정 금지.
02A 의 HP:0006510(표현형, RELATED)은 바꾸지 않는다(RELATED→EXACT 단순 변경 금지) — 그런 근거는 RELATED_SYMPTOM_ONLY 로만 들어온다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import _paths
from .contract_r1 import (AssertionStatus, DiagnosisStatus, DiseaseState, MappingStatus, R1EvidenceV2, TimeAvailability,
                          ValidationStatus)

TERMINOLOGY_PATH = _paths.KNOWLEDGE / "copd_terminology_ids.json"
COPD_CONCEPT = "MM:COPD"
COPD_SNOMED = "13645005"
LINKS = ("EXACT_SAME_CONCEPT", "SUBTYPE_LOCAL_ISA", "BROADER_THAN_DISEASE", "UNVERIFIED", "RESEARCHER_DEFINED")
PROJECTING = {"LOCAL_TERM_CONFIRMED": ("EXACT_SAME_CONCEPT", "SUBTYPE_LOCAL_ISA"),
              "COHORT_DEFINITION": ("EXACT_SAME_CONCEPT", "SUBTYPE_LOCAL_ISA", "RESEARCHER_DEFINED")}
VARIANTS = tuple(PROJECTING)


class PatientMixError(ValueError):
    """다른 환자 기록이 현재 환자 입력에 섞임 — 조용히 버리지 않고 중단."""


def _is_01a_copd(system: str, code_nodot: str) -> bool:
    """01A run_dev_pilot.is_copd 와 같은 연구자 정의(청구 코드, 임상 확진 아님). 01A 는 icd_version 10/9 + 점 없는 코드."""
    return (system == "ICD10CM" and code_nodot.startswith("J44")) or (system == "ICD9CM" and (code_nodot.startswith("4912") or code_nodot == "496"))


@dataclass(frozen=True)
class MappingResult:
    system: str
    code: str
    link: str
    target: str | None            # 투영할 일반 질병 개념(MM:COPD) — 투영 안 하면 None
    evidence: tuple               # (근거 종류, ID...) — 예: ('UMLS_CUI', 'CUI_REDACTED'), ('SNOMED_ISA_PATH', '195951007>13645005')
    reason: str


class StandardMappingTable:
    def __init__(self, path: Path = TERMINOLOGY_PATH):
        raw = Path(path).read_bytes()
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.doc = json.loads(raw.decode("utf-8"))
        self.copd_cuis = tuple(self.doc["copd_snomed"]["cuis"])
        self.by_code = {}
        for v in self.doc["icd_codes"].values():
            self.by_code[(v["system"], v["code_nodot"])] = v

    def lookup(self, system: str, code_nodot: str, variant: str = "LOCAL_TERM_CONFIRMED") -> MappingResult:
        if variant not in PROJECTING:
            raise ValueError(f"unknown variant {variant}")
        v = self.by_code.get((system, code_nodot))
        res = None
        if v is not None:
            links = v["snomed_links"]
            if v["same_cui_as_copd_snomed"] and any(x["snomed"] == COPD_SNOMED and x["snomed_active"] for x in links):
                res = MappingResult(system, code_nodot, "EXACT_SAME_CONCEPT", COPD_CONCEPT,
                                    tuple(("UMLS_CUI", c) for c in sorted(set(v["cuis"]) & set(self.copd_cuis))) + (("SNOMEDCT", COPD_SNOMED),),
                                    "원 코드 CUI = SNOMED 13645005 CUI")
            else:
                sub = [x for x in links if x["snomed_active"] and x["path_to_copd"] and len(x["path_to_copd"]) > 1]
                anc = [x for x in links if x.get("snomed_is_ancestor_of_copd")]
                if sub:
                    res = MappingResult(system, code_nodot, "SUBTYPE_LOCAL_ISA", COPD_CONCEPT,
                                        tuple(("SNOMED_ISA_PATH", ">".join(x["path_to_copd"])) for x in sub)
                                        + tuple(("UMLS_CUI", x["cui"]) for x in sub), "하위 질병 개념 → 상위 COPD(진리 보존 방향)")
                elif anc:
                    res = MappingResult(system, code_nodot, "BROADER_THAN_DISEASE", None, tuple(("SNOMEDCT", x["snomed"]) for x in anc),
                                        "원 코드 개념이 COPD 보다 넓음 — 하위 승격 금지")
                else:
                    why = "NO_SNOMED_LINK_VIA_CUI" if not links else "NO_ISA_PATH_TO_COPD"
                    res = MappingResult(system, code_nodot, "UNVERIFIED", None, tuple(("UMLS_CUI", c) for c in v["cuis"]), why)
        if res is None:
            res = MappingResult(system, code_nodot, "UNVERIFIED", None, (), "NOT_IN_LOCAL_TERMINOLOGY_TABLE")
        if variant == "COHORT_DEFINITION" and res.link == "UNVERIFIED" and _is_01a_copd(system, code_nodot):
            res = MappingResult(system, code_nodot, "RESEARCHER_DEFINED", COPD_CONCEPT, res.evidence + (("RESEARCHER_DEFINITION", "01A is_copd"),),
                                "민감도 변형: 01A 연구자 코드 목록(공식 매핑 아님)")
        return res


@dataclass(frozen=True)
class DiagnosisRecord:
    """환자별 진단 기록 1건(로컬 전용). 원 코드·시점·출처를 바꾸지 않는다."""
    patient_key: str
    source_record_key: str
    code_system: str                      # ICD10CM / ICD9CM
    original_code: str                    # 원천 표기(01A norm: 점 제거·대문자)
    available_at: datetime | None         # 기록 이용 가능 시각(01A: 입원 퇴원·ED 퇴실 시각)
    source_type: str                      # HOSP_DIAGNOSES_ICD / ED_DIAGNOSIS ...
    encounter_key: str | None = None      # 기록이 생긴 방문(현재 방문과 다를 수 있음 — 과거력으로만 사용)
    documented_at: datetime | None = None
    status_hint: DiagnosisStatus = DiagnosisStatus.DIAGNOSIS_RECORDED   # 원천이 말하는 기록 종류(코드 테이블 = 진단 기록)
    disease_state: DiseaseState = DiseaseState.ACTIVITY_UNKNOWN
    claimed_concept: str | None = None    # 외부에서 붙여 온 매핑 주장(있으면 표와 대조, 불일치 → 거부)
    source_version: str = "UNSPECIFIED"
    event_key: str | None = None          # 같은 방문(입원·ED)에서 나온 코드 묶음 키 — 같은 방문 다수 코드를 독립 근거로 세지 않음


PROJECTION_STATUSES = ("PROJECTED_EXACT", "PROJECTED_SUBTYPE", "PROJECTED_RESEARCHER_DEFINED", "PRESERVED_UNVERIFIED",
                       "PRESERVED_BROADER_NOT_PROJECTED", "REJECTED_MAPPING_CONFLICT", "EXCLUDED_AFTER_AS_OF", "TIME_UNKNOWN_PRESERVED")


@dataclass(frozen=True)
class Projection:
    status: str
    mapping: MappingResult
    evidence: R1EvidenceV2 | None         # KG 로 갈 R1 근거(보존 근거 포함). REJECTED 면 None


def project_record(rec: DiagnosisRecord, patient_key: str, as_of: datetime, table: StandardMappingTable, variant: str = "LOCAL_TERM_CONFIRMED",
                   evidence_id: str | None = None) -> Projection:
    """진단 기록 → R1 근거. 다른 환자 기록이면 PatientMixError. 시점 이후 기록은 NOT_AVAILABLE_AS_OF 로 보존(KG 가 제외).
    투영(질병 개념 MM:COPD, EXACT) 은 EXACT_SAME_CONCEPT·SUBTYPE_LOCAL_ISA(·민감도에서만 RESEARCHER_DEFINED)일 때뿐."""
    if rec.patient_key != patient_key:
        raise PatientMixError("다른 환자의 진단 기록이 현재 환자 입력에 들어옴")
    m = table.lookup(rec.code_system, rec.original_code, variant)
    eid = evidence_id or f"dx:{rec.source_record_key}"
    if rec.claimed_concept is not None and rec.claimed_concept != (m.target or "") :
        return Projection("REJECTED_MAPPING_CONFLICT", m, None)
    if rec.available_at is None:
        ta, st_time = TimeAvailability.TIME_UNCERTAIN, "TIME_UNKNOWN_PRESERVED"
    elif rec.available_at > as_of or (rec.documented_at is not None and rec.documented_at > as_of):
        ta, st_time = TimeAvailability.NOT_AVAILABLE_AS_OF, "EXCLUDED_AFTER_AS_OF"
    else:
        ta, st_time = TimeAvailability.AVAILABLE_AS_OF, None
    prov = {"mapping_link": m.link, "mapping_evidence": [list(x) for x in m.evidence], "mapping_reason": m.reason,
            "mapping_table_sha256": table.sha256, "variant": variant, "extraction_method": "R1_DIAGNOSIS_RECORD_PROJECTION",
            "original_code_preserved": f"{rec.code_system}:{rec.original_code}"}
    common = dict(patient_key=patient_key, evidence_id=eid, source_record_key=rec.source_record_key, source_type=rec.source_type,
                  source_version=rec.source_version, time_availability=ta, encounter_key=rec.encounter_key,
                  clinical_event_key=rec.event_key or rec.source_record_key, observed_at=None, documented_at=rec.documented_at, available_at=rec.available_at,
                  original_code=rec.original_code, code_system=rec.code_system, temporality="PAST", experiencer="PATIENT",
                  validation_status=ValidationStatus.UNVALIDATED, decision_time=as_of, provenance=prov,
                  concept_name="COPD diagnosis record", original_concept=f"{rec.code_system}:{rec.original_code}",
                  ontology_version="02B core_copd_pe(MM:COPD) + R1 copd_terminology_ids")
    if m.target is not None and m.link in PROJECTING[variant]:
        status = {"EXACT_SAME_CONCEPT": "PROJECTED_EXACT", "SUBTYPE_LOCAL_ISA": "PROJECTED_SUBTYPE",
                  "RESEARCHER_DEFINED": "PROJECTED_RESEARCHER_DEFINED"}[m.link]
        ds = rec.status_hint
        ast = {DiagnosisStatus.DIAGNOSIS_RECORDED: AssertionStatus.HISTORICAL, DiagnosisStatus.PHYSICIAN_SUSPECTED: AssertionStatus.UNCERTAIN,
               DiagnosisStatus.RULED_OUT_RECORDED: AssertionStatus.ABSENT}.get(ds)
        if ast is None:
            raise ValueError(f"진단 기록 투영에 쓸 수 없는 상태 {ds}")
        ev = R1EvidenceV2(concept_id=COPD_CONCEPT, concept_type="Disease", mapping_status=MappingStatus.EXACT_MATCH, assertion_status=ast,
                          diagnosis_status=ds, disease_state=rec.disease_state, **common)
    else:
        status = "PRESERVED_BROADER_NOT_PROJECTED" if m.link == "BROADER_THAN_DISEASE" else "PRESERVED_UNVERIFIED"
        ev = R1EvidenceV2(concept_id=f"UNMAPPED:{rec.code_system}:{rec.original_code}", concept_type="Disease",
                          mapping_status=MappingStatus.UNMAPPED, assertion_status=AssertionStatus.HISTORICAL,
                          diagnosis_status=DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED, disease_state=rec.disease_state, **common)
    return Projection(st_time or status, m, ev)

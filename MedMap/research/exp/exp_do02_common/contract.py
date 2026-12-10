"""EXP-DO-02 공통 데이터 계약 (EXP-DO-02A 추출 ↔ EXP-DO-02B 온톨로지).

소유: 코디네이터. 02A·02B 담당은 이 파일을 직접 고치지 않는다. 필드 변경이 필요하면
CONTRACT_CHANGES.md 에 제안을 적고 코디네이터가 반영한다(두 담당 모두 통보).

- 실제 의료 데이터를 읽지 않는다(import 시 파일 I/O 없음).
- 기존 graph_engine.EvidenceRecord 와는 필드가 다르다. 변환은 02A 의 어댑터(→ EvidenceRecord)와
  02B 의 어댑터(→ 온톨로지 환자 그래프)가 각각 이 계약을 입력으로 받아 수행한다.
- 시간 필드는 timezone-aware datetime 또는 None. None 은 '모름'이며 0·도착 시각 등으로 대체하지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

CONTRACT_VERSION = "do02-contract-0.1.0"


class AssertionStatus(str, Enum):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"              # 명시적 부정(문서에 '없음'이 적힘)
    UNCERTAIN = "UNCERTAIN"
    NOT_MENTIONED = "NOT_MENTIONED"  # 문서에 언급 없음 — ABSENT 아님
    HISTORICAL = "HISTORICAL"
    NOT_PATIENT = "NOT_PATIENT"    # 가족력·타인
    CONDITIONAL = "CONDITIONAL"    # 조건부·가정·교육 문구
    NOT_EVALUABLE = "NOT_EVALUABLE"


class TimeAvailability(str, Enum):
    AVAILABLE_AS_OF = "AVAILABLE_AS_OF"          # 판단 시점 이전 이용 가능이 입증됨
    TIME_UNCERTAIN = "TIME_UNCERTAIN"            # 시각을 확인할 수 없음
    NOT_AVAILABLE_AS_OF = "NOT_AVAILABLE_AS_OF"  # 판단 시점 이후에만 이용 가능
    RETROSPECTIVE_ONLY = "RETROSPECTIVE_ONLY"    # 사후 작성 문서(퇴원 요약 등)의 회고 서술


class MappingStatus(str, Enum):
    EXACT_MATCH = "EXACT_MATCH"
    BROAD_MATCH = "BROAD_MATCH"
    NARROW_MATCH = "NARROW_MATCH"
    RELATED_MATCH = "RELATED_MATCH"
    UNMAPPED = "UNMAPPED"          # 정확한 매핑 불가 — 삭제하지 않고 보존


class ValidationStatus(str, Enum):
    UNVALIDATED = "UNVALIDATED"
    SYNTHETIC_TEST_ONLY = "SYNTHETIC_TEST_ONLY"
    HUMAN_ANNOTATED = "HUMAN_ANNOTATED"        # 독립 사람 라벨과 대조됨
    EXPERT_REVIEWED = "EXPERT_REVIEWED"        # 자격 있는 의료 전문가 검토


class PermittedUse(str, Enum):
    ACTIVE_FOR_REASONING = "ACTIVE_FOR_REASONING"
    REFERENCE_ONLY = "REFERENCE_ONLY"
    UNVALIDATED = "UNVALIDATED"
    PROHIBITED_FOR_REASONING = "PROHIBITED_FOR_REASONING"
    DEPRECATED = "DEPRECATED"


@dataclass(frozen=True)
class ClinicalEvidence:
    """02A 가 생산하고 02B 가 소비하는 환자별 임상 근거 1건."""
    evidence_id: str
    concept_id: str                 # 온톨로지 개념 ID(예: 'HP:0033771') 또는 'UNMAPPED:<원 표현 정규화>'
    concept_type: str               # 02B 스키마의 개념 종류(Symptom, Sign, LaboratoryTest ...)
    concept_name: str
    original_concept: str           # 추출기가 본 원 표현(정규화 전). 원문 span 은 아님
    assertion_status: AssertionStatus
    time_availability: TimeAvailability
    observed_at: datetime | None
    documented_at: datetime | None
    available_at: datetime | None
    source_id: str                  # 원 문서·행 식별자(로컬 전용, 공개 금지)
    source_type: str                # 'ED_TRIAGE_CC', 'RADIOLOGY_REPORT', 'DISCHARGE_SUMMARY' ...
    ontology_version: str
    mapping_status: MappingStatus
    validation_status: ValidationStatus
    permitted_use: PermittedUse
    provenance: dict[str, Any] = field(default_factory=dict)  # extraction_method, code sha, rule id ...
    temporality: str | None = None  # CURRENT / PAST / FUTURE_PLAN / UNKNOWN
    experiencer: str | None = None  # PATIENT / FAMILY / OTHER / UNKNOWN
    laterality: str | None = None   # LEFT / RIGHT / BILATERAL / UNSPECIFIED / None
    severity: str | None = None
    source_span: tuple[int, int] | None = None  # 원문 위치(로컬 전용)
    extraction_method: str | None = None
    extraction_uncertainty: str | None = None

    def __post_init__(self) -> None:
        if not self.evidence_id or not self.source_id:
            raise ValueError("evidence_id and source_id are required")
        if self.mapping_status is MappingStatus.UNMAPPED and not self.concept_id.startswith("UNMAPPED:"):
            raise ValueError("UNMAPPED evidence must use 'UNMAPPED:' concept_id")
        for name in ("observed_at", "documented_at", "available_at"):
            v = getattr(self, name)
            if v is not None and v.tzinfo is None:
                raise ValueError(f"{name} must be timezone-aware or None")

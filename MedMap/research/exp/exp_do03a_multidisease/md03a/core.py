"""EXP-DO-03A 질병 CDSS 표준 출력 계약(사양 §6). 의학 지식·확률·점수 없음.

상태 의미(질병 모듈 1개의 판단 결과 — 진단 아님)
  SUPPORTED       이 모듈 지식의 '지지 방향' 근거(출처 있는 검토 단서·지지 관계, 또는 판단 시점 이전 진단 기록)가 독립 묶음 ≥1 확인됨.
                  확진 아님. '추가 검토 근거 있음'.
  WEAKENED        적용 조건을 충족한 약화 관계(WEAKENS_HYPOTHESIS)만 확인되고 지지 묶음은 없음. 배제 아님(질병을 지우지 않는다).
  UNKNOWN         지지·약화 어느 쪽도 확인되지 않음. 미확인 ≠ 음성. 구별 근거 미확인·지식 없음 사유를 uncertainty_reason 에 남긴다.
  NOT_APPLICABLE  이 모듈의 모든 판정 규칙이 적용 전제(질병 상태 활성·적용 조건)를 충족하지 못함. ≠ 질병 부재.
  CONFLICT        같은 개념의 PRESENT·ABSENT 기록이 동시에 있거나, 지지 묶음과 적용 가능한 약화 근거가 함께 있음.
                  한쪽을 선택하지 않고 review_required=True(의료진 검토).
  EXCLUDED        모듈 파일에 '검증된 배제 규칙'이 선언되고 그 조건이 충족될 때만. 현재 지식(01B 46관계·02B 모듈)에는
                  검증된 배제 규칙이 없다(WEAKENS 는 '약화 ≠ 배제 확정') → 현재 구조적으로 도달 불가.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

STATUSES = ("SUPPORTED", "WEAKENED", "UNKNOWN", "NOT_APPLICABLE", "CONFLICT", "EXCLUDED")
OUTPUT_FIELDS = ("disease_id", "disease_module_version", "assessment_status", "supporting_evidence", "contradicting_evidence",
                 "unknown_evidence", "triggered_rules", "inactive_rules", "exclusion_rules", "decision_path", "evidence_dependencies",
                 "source_references", "temporal_information", "uncertainty_reason", "review_required")

# 근거 역할(규칙의 reasoning_use 에서 일반 규칙으로 결정 — 관계 id 하드코딩 없음)
ROLE_DISCRIMINATING = "DISCRIMINATING_CUE"       # REVIEW_CUE: 추가 검토 단서(확진·배제 아님) — 상태 판정에 사용
ROLE_SUPPORTS = "SUPPORTS_HYPOTHESIS"            # HYPOTHESIS_DIRECTION 지지 — 상태 판정에 사용
ROLE_WEAKENS = "WEAKENS_HYPOTHESIS"              # HYPOTHESIS_DIRECTION 약화(적용 조건 충족 시만)
ROLE_NONSPECIFIC = "NONSPECIFIC_SHARED"          # NOT_DISCRIMINATING(SHARED_NONSPECIFIC): 지지 목록에 표시, 판정 미사용
ROLE_NOT_INFORMATIVE = "NOT_INFORMATIVE"         # NOT_DISCRIMINATING(NOT_INFORMATIVE_FOR): 방향 없음
ROLE_RISK = "RISK_CONTEXT"                       # 위험요인: 맥락 정보, 판정 미사용
ROLE_EXPLAINED = "EXPLAINED_BY_STATE"            # EXPLANATION_SCOPE: 이 질병(활성 상태)이 이 소견을 보일 수 있음
ROLE_RECORD = "DIAGNOSIS_RECORD"                 # 판단 시점 이전 진단 기록(질병 개념 또는 그 하위 개념)
STATUS_ROLES = (ROLE_DISCRIMINATING, ROLE_SUPPORTS, ROLE_RECORD)


@dataclass
class EvidenceItem:
    obs_id: str
    concept_id: str
    assertion_status: str
    role: str
    assertion_ids: tuple
    relation_ids: tuple
    source_id: str
    source_type: str
    observed_at: str | None
    available_at: str | None
    group_id: str | None = None                  # 독립 근거 묶음(evidence_fusion)
    note: str = ""


@dataclass
class RuleRecord:
    assertion_id: str
    relation_id: str
    predicate: str
    reasoning_use: str
    state: str                                   # TRIGGERED / NOT_TRIGGERED_UNKNOWN / NOT_TRIGGERED_ABSENT / INACTIVE
    reason: str
    finding_concept: str
    required_conditions: tuple = ()
    unmet_conditions: tuple = ()
    permitted_use: str = ""


@dataclass
class DiseaseAssessment:
    """사양 §6 필드 전부(필드 이름 고정). 확률·점수 필드 없음."""
    disease_id: str
    disease_module_version: str
    assessment_status: str
    supporting_evidence: list = field(default_factory=list)      # EvidenceItem(역할 포함 — NONSPECIFIC·RISK·EXPLAINED 도 표시)
    contradicting_evidence: list = field(default_factory=list)   # EvidenceItem(WEAKENS, 적용 조건 충족만)
    unknown_evidence: list = field(default_factory=list)         # dict(concept, patient_status, relation_ids, why)
    triggered_rules: list = field(default_factory=list)          # RuleRecord
    inactive_rules: list = field(default_factory=list)           # RuleRecord(적용 조건 미충족·상태 비활성·참조 전용·사용 금지)
    exclusion_rules: list = field(default_factory=list)          # 모듈이 선언한 검증된 배제 규칙(현재 없음) + 평가 결과
    decision_path: list = field(default_factory=list)            # 비배타적 경로 목록(경로마다 만족·미확인 조건·구별력·근거 질)
    evidence_dependencies: list = field(default_factory=list)    # 독립 근거 묶음(사유: 같은 문서·다문서 중복·DEPENDS_ON·파생)
    source_references: list = field(default_factory=list)        # 지식 출처(관계 id·인용·위치·확인 수준) + 환자 원천(문서 id·종류)
    temporal_information: dict = field(default_factory=dict)     # as_of, 근거 시각, 시점 이후 제외 목록
    uncertainty_reason: tuple = ()
    review_required: bool = False
    module_id: str = ""
    executable: bool = True                                      # 판정 지식 없음 → False(상태 UNKNOWN + NO_DIAGNOSTIC_KNOWLEDGE)
    knowledge_hash: str = ""                                     # 이 모듈이 선택한 단언들의 해시(모듈 단위 버전 추적)

    def __post_init__(self):
        if self.assessment_status not in STATUSES:
            raise ValueError(f"unknown status {self.assessment_status}")
        if self.assessment_status == "CONFLICT" and not self.review_required:
            raise ValueError("CONFLICT 는 review_required=True")
        if self.assessment_status == "EXCLUDED" and not any(r.get("met") for r in self.exclusion_rules):
            raise ValueError("EXCLUDED 는 검증된 배제 규칙 충족 시만")

    def status_groups(self) -> list:
        return sorted({e.group_id for e in self.supporting_evidence if e.role in STATUS_ROLES and e.group_id})

    def to_dict(self) -> dict:
        return asdict(self)

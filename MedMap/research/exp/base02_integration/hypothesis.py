"""공통 진단 가설 객체(WorkingDiagnosis) — 기존 6종 비교 후 하이브리드 v1 DiagnosisAssertion(hybrid_reassessment_v1/hybrid/schema.py)을 기준으로 선택, 최소 확장.

선택 근거(HYPOTHESIS_COMPARISON.md 표): DiagnosisAssertion 만 원 입력 문자열(diagnosis_label)·진단 상태 7종(DxStatus: 잠정·확정·감별·배제·과거·환자 보고·모름)·
주장 주체(AssertedBy: 의사·EMR·환자·모델·데이터셋·모의)·세부 유형·확실성 표현(확률 아님)·근거 id·수정(supersedes)을 함께 가진다.
부족해 더한 것(최소): 환자·방문 키, tz 시각(원 객체는 float), 개념 연결 상태(MappingStatus), 활성 상태(R1 DiseaseState), 중증도 원 표현, 동작(SET/REVISE/WITHDRAW).
열거형은 기존 것을 import 해 그대로 쓴다(DxStatus·AssertedBy·MappingStatus·DiseaseState). 새 추론 없음.

엄격 구분(출처): 의사 가설(PHYSICIAN + WORKING/DIFFERENTIAL) / 기존 진단 기록(EMR_RECORD + HISTORICAL·CONFIRMED) / 연구자 가설(SIMULATED) / 모델 후보(MODEL_EXTRACTED)
  — 엔진 가설 사건(hyp_origin PHYSICIAN)은 의사 가설에서만 만든다. 모델 후보·연구자 가설은 의사 가설로 승격하지 않는다.
개념 매핑 실패: concept_id = 'UNMAPPED:DX:<원문>', mapping UNMAPPED — 임의 질병에 붙이지 않는다(엔진 가설 사건을 만들지 않음, 원문 보존).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import b02paths  # noqa: F401
import ucontract as U
from contract import MappingStatus as MS
from hybrid.schema import AssertedBy, DxStatus  # noqa: E402  (기존 열거형 재사용)
from r1.contract_r1 import DiagnosisStatus, DiseaseState

ACTIONS = ("SET", "REVISE", "WITHDRAW")
PHYSICIAN_HYP_STATUSES = (DxStatus.WORKING_DIAGNOSIS, DxStatus.DIFFERENTIAL_DIAGNOSIS)


@dataclass(frozen=True)
class WorkingDiagnosis:
    # DiagnosisAssertion 과 같은 의미의 필드
    assertion_id: str
    encounter_id: str | None
    diagnosis_label: str                 # 의사가 입력한 원 문자열(그대로)
    status: DxStatus
    asserted_by: AssertedBy
    asserted_at: datetime                # tz 필수(원 객체 float → 확장)
    concept_id: str = ""                 # 엔진 질병 개념(MM:*) 또는 'UNMAPPED:DX:<원문>'
    subtype: str = ""
    certainty: str = "UNKNOWN"           # 원문 표현 범주(예: '의심', '가능성 높음') — 확률 아님
    basis_evidence_ids: tuple = ()
    supersedes: str | None = None
    # 최소 확장
    patient_key: str = ""
    mapping_status: MS = MS.UNMAPPED
    activity: DiseaseState = DiseaseState.NOT_STATED
    severity: str = ""                   # 원 표현 그대로(병기 체계 연결은 BASE-03)
    action: str = "SET"
    provenance: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.patient_key:
            raise ValueError("patient_key 필요")
        if self.asserted_at.tzinfo is None:
            raise ValueError("asserted_at tz 필요")
        if self.action not in ACTIONS:
            raise ValueError(f"action {self.action}")
        if self.action in ("REVISE", "WITHDRAW") and not self.supersedes:
            raise ValueError("REVISE/WITHDRAW 는 supersedes(이전 가설 id) 필요")
        if self.mapping_status is MS.UNMAPPED and not self.concept_id.startswith("UNMAPPED:"):
            raise ValueError("미매핑 진단은 UNMAPPED: 개념 id")
        if self.mapping_status is MS.EXACT_MATCH and not self.concept_id.startswith("MM:"):
            raise ValueError("EXACT 진단 개념은 엔진 개념 MM:*")
        if self.asserted_by is AssertedBy.MODEL_EXTRACTED and self.status is DxStatus.CONFIRMED_DIAGNOSIS:
            raise ValueError("모델 후보를 확정 진단으로 쓰지 않음")
        if not self.diagnosis_label.strip():
            raise ValueError("원 입력 문자열 필요")

    @property
    def is_physician_hypothesis(self) -> bool:
        return self.asserted_by is AssertedBy.PHYSICIAN and self.status in PHYSICIAN_HYP_STATUSES

    def to_diagnosis_assertion(self):
        """기존 하이브리드 v1 객체로 하향 변환(호환 확인용, 시각은 epoch 초)."""
        from hybrid.schema import DataClass, DiagnosisAssertion, Provenance
        return DiagnosisAssertion(self.assertion_id, self.encounter_id or "", self.diagnosis_label, self.status, self.asserted_by, self.asserted_at.timestamp(),
                                  Provenance("base02_working_diagnosis", self.assertion_id, DataClass.SYNTHETIC), concept_id=self.concept_id, subtype=self.subtype,
                                  certainty=self.certainty, basis_evidence_ids=self.basis_evidence_ids, supersedes=self.supersedes)


def from_doctor_input(*, patient_key: str, encounter_key: str | None, input_id: str, label: str, entered_at: datetime, concept_lookup: dict,
                      status: DxStatus = DxStatus.WORKING_DIAGNOSIS, certainty: str = "UNKNOWN", subtype: str = "", severity: str = "",
                      supersedes: str | None = None, action: str = "SET") -> WorkingDiagnosis:
    """제품 의사 화면 WD 입력(자유 문자열 또는 49질환 선택 라벨) → 가설. concept_lookup: {원문(정규화): MM:*} — 없으면 미매핑(임의 연결 금지)."""
    key = " ".join(label.strip().lower().split())
    cid = concept_lookup.get(key)
    return WorkingDiagnosis(assertion_id=input_id, encounter_id=encounter_key, diagnosis_label=label, status=status, asserted_by=AssertedBy.PHYSICIAN,
                            asserted_at=entered_at, concept_id=cid or U.unmapped_id("DX", label), certainty=certainty, subtype=subtype, supersedes=supersedes,
                            patient_key=patient_key, mapping_status=MS.EXACT_MATCH if cid else MS.UNMAPPED, severity=severity, action=action,
                            provenance={"lookup_basis": "BASE-02 WD lookup(연구자 표, 임상 검수 전)" if cid else "NO_MATCH"})


def active_hypotheses(items: list) -> list:
    """수정·철회 반영: supersedes 로 대체된 가설은 비활성(삭제 아님), WITHDRAW 자체는 활성 가설이 아님.
    주의(BASE-03 D1): 판단 시점을 보지 않는다 — 시점이 있는 판단에는 active_hypotheses_at 을 쓴다(이 함수는 BASE-02 호환용으로 유지)."""
    superseded = {h.supersedes for h in items if h.supersedes}
    return [h for h in items if h.assertion_id not in superseded and h.action != "WITHDRAW"]


def active_hypotheses_at(items: list, as_of: datetime) -> tuple[list, list]:
    """BASE-03 D1 수정: 판단 시점 as_of 에 알려진 입력(asserted_at ≤ as_of)만으로 수정·철회를 반영한다.
    미래에 입력된 가설·수정·철회는 그 시점 판단에 영향을 주지 않는다(제외 사유 기록, 삭제 아님). 반환 (활성 가설, [(id, 사유)])."""
    if as_of.tzinfo is None:
        raise ValueError("as_of tz 필요")
    known = [h for h in items if h.asserted_at <= as_of]
    skipped = [(h.assertion_id, "ENTERED_AFTER_AS_OF") for h in items if h.asserted_at > as_of]
    return active_hypotheses(known), skipped


def to_engine_inputs(h: WorkingDiagnosis):
    """의사 가설 → (R1 근거[원 입력 보존·KG 가설 근거], HypothesisInput 또는 None). 엔진 가설은 의사 가설 + EXACT 개념일 때만."""
    from ontology.patient_kg import HypothesisInput
    ds = DiagnosisStatus.PHYSICIAN_SUSPECTED if h.asserted_by is AssertedBy.PHYSICIAN else DiagnosisStatus.RESEARCH_HYPOTHESIS
    if h.asserted_by not in (AssertedBy.PHYSICIAN, AssertedBy.SIMULATED):
        raise ValueError(f"{h.asserted_by.value} 출처는 가설 입력으로 쓰지 않음(기존 진단 기록은 진단 근거 경로, 모델 후보는 표시 전용)")
    exact = h.mapping_status is MS.EXACT_MATCH
    e = U.make(patient_key=h.patient_key, encounter_key=h.encounter_id, evidence_id=f"wd:{h.assertion_id}", source_record_key=f"wd:{h.assertion_id}",
               clinical_event_key=f"wd:{h.assertion_id}", source_type="PHYSICIAN_INPUT", source_version="base02 WorkingDiagnosis v1",
               concept_id=h.concept_id, concept_type="Disease", mapping=h.mapping_status, info_state="UNCERTAIN",
               source_raw={"label": h.diagnosis_label, "status": h.status.value, "certainty": h.certainty, "subtype": h.subtype, "severity": h.severity,
                           "action": h.action, "supersedes": h.supersedes},
               usability="STANDARD_ONLY" if exact else "PRESERVED_ONLY", mapping_basis=h.provenance.get("lookup_basis", ""), observed_at=h.asserted_at,
               documented_at=h.asserted_at, available_at=h.asserted_at, diagnosis_status=ds if exact else DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED,
               disease_state=h.activity, permitted_use=U.PU.REFERENCE_ONLY,
               extra_provenance={"hypothesis_origin": h.asserted_by.value, "dx_status": h.status.value})
    if not (exact and h.is_physician_hypothesis and h.action != "WITHDRAW"):
        return e, None
    return e, HypothesisInput(h.assertion_id, h.concept_id, "PHYSICIAN_RECORDED", source_evidence_id=e.evidence_id)

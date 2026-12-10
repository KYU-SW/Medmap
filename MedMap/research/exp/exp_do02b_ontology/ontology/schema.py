"""EXP-DO-02B 공통 개념 스키마·관계 정의·출처 구조(산출물 3·4·5).

설계 원칙
- 일반 지식층(GENERAL)과 환자 기록층(PATIENT)을 유형 수준에서 분리한다. 일반 저장소는 PATIENT 유형 개념을 거부한다.
- 관계(predicate)마다 의미·허용 시작/도착 유형·방향·역관계·전이성·적용 조건·출처 요구·층·추론 사용 범위를 선언하고,
  검증기(validators.py)가 이 선언으로 모든 단언을 검사한다(선언 = 제약).
- 관계 단언(KnowledgeAssertion)은 출처·버전·위치·근거 유형·적용 조건·대상 인구·맥락·제한·검증 상태·사용 허용을 필수로 가진다.
- 이 파일은 의학 지식을 만들지 않는다(유형·제약만).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[2] / "exp_do02_common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from contract import MappingStatus, PermittedUse, ValidationStatus  # noqa: E402,F401  (공통 계약 재사용 — 수정 금지 파일)

# ── 개념 종류(사용자 사양 A~G) ─────────────────────────────────────────────────────────────
CONCEPT_TYPES: dict[str, tuple[str, ...]] = {
    "A_DISEASE": ("Disease", "DiseaseSubtype", "DiseaseState", "DiseaseStage", "DiseaseSeverity", "DiseaseComplication",
                  "DiseaseMechanism"),
    "B_FINDING": ("Symptom", "Sign", "Phenotype", "ClinicalFinding", "AnatomicalLocation", "Laterality", "Severity",
                  "TemporalPattern"),
    "C_TEST": ("LaboratoryTest", "ImagingProcedure", "PathologyProcedure", "GeneticTest", "PhysiologicalMeasurement", "TestResult",
               "MeasurementUnit", "ReferenceRange", "TestApplicabilityCondition",
               "AssessmentInstrument"),     # 확장: 임상 예측 점수(Wells·Geneva 등). 사양 목록에 없어 확장으로 명시
    "D_TREATMENT": ("Medication", "DrugClass", "Treatment", "Procedure", "Intervention", "TreatmentResponse", "AdverseEffect"),
    "E_PATIENT_CHARACTERISTIC": ("Demographic", "MedicalHistory", "FamilyHistory", "RiskFactor", "Exposure", "LifestyleFactor",
                                 "GeneticVariant",
                                 "Gene"),   # 확장: HGNC 유전자(변이 GeneticVariant 와 구분). 사양 목록에 없어 확장으로 명시
    "F_EVIDENCE": ("Guideline", "ResearchArticle", "EvidenceSource", "KnowledgeAssertion", "ApplicabilityCondition", "EvidenceQuality",
                   "KnowledgeVersion"),
    "G_PATIENT_PROCESS": ("Patient", "Encounter", "ClinicalObservation", "ClinicalHypothesis", "ConfirmedDiagnosis",
                          "DiagnosticAssessment", "EvidenceAttribution", "ClinicalDecision"),
}
EXTENSION_TYPES = ("AssessmentInstrument", "Gene")
TYPE2CAT = {t: c for c, ts in CONCEPT_TYPES.items() for t in ts}
ALL_TYPES = frozenset(TYPE2CAT)
PATIENT_LAYER_TYPES = frozenset(CONCEPT_TYPES["G_PATIENT_PROCESS"])
GENERAL_LAYER_TYPES = ALL_TYPES - PATIENT_LAYER_TYPES

DISEASE_LIKE = frozenset(CONCEPT_TYPES["A_DISEASE"]) - {"DiseaseMechanism"}
FINDING_LIKE = frozenset({"Symptom", "Sign", "Phenotype", "ClinicalFinding", "TestResult", "PhysiologicalMeasurement"})
TEST_LIKE = frozenset({"LaboratoryTest", "ImagingProcedure", "PathologyProcedure", "GeneticTest", "PhysiologicalMeasurement",
                       "AssessmentInstrument"})
PATIENT_CHAR = frozenset(CONCEPT_TYPES["E_PATIENT_CHARACTERISTIC"]) - {"Gene"}
CONDITION_LIKE = frozenset({"TestApplicabilityCondition", "ApplicabilityCondition"})
TREATMENT_LIKE = frozenset({"Medication", "DrugClass", "Treatment", "Procedure", "Intervention"})
SOURCE_LIKE = frozenset({"Guideline", "ResearchArticle", "EvidenceSource"})
GENERAL_ANY = GENERAL_LAYER_TYPES

# ── 관계 정의 ─────────────────────────────────────────────────────────────────────────────
LAYERS = ("GENERAL", "PATIENT", "MAPPING")
# reasoning_use: 이 관계가 어디에 쓰일 수 있는지(추론 사용 범위)
#   HIERARCHY_ONLY      형식 계층 탐색(하위 개념 ⇒ 상위 개념 유도만). 임상 인과·동일성 아님
#   STRUCTURE           질병 구조 표현(상태·병기·합병증). 그 자체로 환자 판정에 쓰지 않음
#   EXPLANATION_SCOPE   '이 상태가 이 소견을 보일 수 있다' — 배제·유일 원인 아님
#   REVIEW_CUE          추가 검토 단서 — 확진·배제 아님
#   NOT_DISCRIMINATING  구별에 쓰지 않음을 명시
#   RISK_CONTEXT        위험요인 — 사전 맥락, 확진 근거 아님
#   TEST_INTERPRETATION 검사 해석·적용 조건
#   HYPOTHESIS_DIRECTION 가설 지지/약화 방향(적용 조건 필수)
#   REFERENCE           정보 제공(판정 미사용)
#   PROVENANCE          출처·시간·파생 추적
#   MAPPING             용어 매핑(BROAD→EXACT 승격 금지)
#   PROHIBITION         금지 제약(이 매핑·해석을 쓰지 말 것)
#   PATIENT_RECORD      환자 기록 구조


@dataclass(frozen=True)
class PredicateSpec:
    name: str
    meaning: str
    domain: frozenset
    range: frozenset
    direction: str
    inverse: str | None
    transitive: bool
    applicability_required: bool
    source_required: bool
    layer: str
    reasoning_use: str
    forbidden_inference: str = ""
    extension: bool = False           # 사양 관계 목록에 없는 확장(01B v1 유형 보존용 등)


def _p(name, meaning, domain, rng, direction, inverse=None, transitive=False, appl=False, src=True, layer="GENERAL", use="REFERENCE",
       forbid="", ext=False) -> PredicateSpec:
    return PredicateSpec(name, meaning, frozenset(domain), frozenset(rng), direction, inverse, transitive, appl, src, layer, use, forbid,
                         ext)


_DIS = DISEASE_LIKE
_DIS_SUB = frozenset({"Disease", "DiseaseSubtype"})
PREDICATES: dict[str, PredicateSpec] = {p.name: p for p in [
    # 계층
    _p("IS_A", "하위 개념 → 상위 개념(출처 온톨로지의 형식 계층)", GENERAL_ANY, GENERAL_ANY, "child→parent", "HAS_SUBTYPE", True,
       use="HIERARCHY_ONLY", forbid="IS_A 계층 추론 ≠ 임상 인과. 상위 개념 양성 ⇒ 하위 개념 양성 금지. 같은 범주(A~F) 안에서만"),
    _p("HAS_SUBTYPE", "상위 질병 → 세부 유형(IS_A 의 역)", _DIS, _DIS, "parent→child", "IS_A", True, use="HIERARCHY_ONLY",
       forbid="IS_A 와 같은 제약"),
    # 질병 구조
    _p("HAS_STATE", "질병 → 질병 상태(보유·악화 등, 서로 배타 아님)", _DIS_SUB, {"DiseaseState"}, "disease→state", "STATE_OF",
       use="STRUCTURE", forbid="상태 존재 ≠ 환자에게 그 상태가 있음"),
    _p("HAS_STAGE", "질병 → 병기", _DIS_SUB, {"DiseaseStage"}, "disease→stage", None, use="STRUCTURE"),
    _p("HAS_SEVERITY", "질병 → 중증도 등급", _DIS, {"DiseaseSeverity"}, "disease→severity", None, use="STRUCTURE"),
    _p("HAS_COMPLICATION", "질병 → 합병증", _DIS, _DIS | {"DiseaseComplication"}, "disease→complication", None, use="STRUCTURE",
       forbid="합병증 가능 ≠ 합병증 발생"),
    _p("MAY_PROGRESS_TO", "질병(상태) → 진행 가능 상태", _DIS, _DIS, "earlier→later", None, use="STRUCTURE",
       forbid="진행 가능 ≠ 진행함"),
    # 질병-소견
    _p("ASSOCIATED_WITH", "통계·문헌상 연관(방향·인과 없음)", GENERAL_ANY, GENERAL_ANY, "symmetric", "ASSOCIATED_WITH", use="REFERENCE",
       forbid="ASSOCIATED_WITH ≠ CAUSES"),
    _p("CAN_EXPLAIN", "질병(상태)이 이 소견을 보일 수 있다", _DIS, FINDING_LIKE | {"MedicalHistory"}, "state→finding", "EXPLAINABLE_BY",
       appl=True, use="EXPLANATION_SCOPE", forbid="CAN_EXPLAIN ≠ 유일 원인, ≠ 다른 질병 배제"),
    _p("HAS_PHENOTYPE", "질병 → 표현형(출처 빈도 정보는 부가 속성)", _DIS, FINDING_LIKE, "disease→phenotype", "PHENOTYPE_OF",
       use="EXPLANATION_SCOPE", forbid="표현형 목록 ≠ 진단 기준"),
    _p("SHARED_NONSPECIFIC", "두 질병(상태) 모두에서 나타나 구별에 쓰지 않는 소견", FINDING_LIKE, _DIS, "finding→disease", None,
       appl=True, use="NOT_DISCRIMINATING", forbid="공유 소견을 구별 근거로 쓰지 않음"),
    _p("DISCRIMINATING_FOR_REVIEW", "별개 질병 추가 검토 단서(약~중간)", FINDING_LIKE | PATIENT_CHAR, _DIS, "finding→disease", None,
       appl=True, use="REVIEW_CUE", forbid="확진·배제 기준 아님, 확률 아님"),
    _p("HAS_RISK_FACTOR", "질병 → 위험요인", _DIS, PATIENT_CHAR | FINDING_LIKE | _DIS, "disease→risk factor", "RISK_FACTOR_FOR",
       appl=True, use="RISK_CONTEXT", forbid="HAS_RISK_FACTOR ≠ 확진 근거. 과거력 ≠ 활성 상태"),
    _p("COEXISTENCE_PLAUSIBLE", "두 질병(상태)이 함께 있거나 서로 흉내 낼 수 있다", _DIS | FINDING_LIKE | CONDITION_LIKE, _DIS,
       "symmetric", "COEXISTENCE_PLAUSIBLE", appl=True, use="REFERENCE", forbid="공존 가능 ≠ 공존함, 사전확률 아님"),
    # 검사
    _p("EVALUATED_BY", "질병(상태) → 평가 검사", _DIS, TEST_LIKE, "disease→test", "EVALUATES", use="REFERENCE",
       forbid="검사 존재 ≠ 검사 권고"),
    _p("MEASURES", "검사 → 측정 대상(분석물·유전자·생리량)", TEST_LIKE, GENERAL_ANY, "test→target", None, use="REFERENCE"),
    _p("HAS_RESULT", "검사 개념 → 결과 범주 개념(환자 결과 아님)", TEST_LIKE, {"TestResult"}, "test→result category", "RESULT_OF",
       use="TEST_INTERPRETATION", forbid="검사 개념 ≠ 환자 결과 인스턴스"),
    _p("HAS_UNIT", "검사 → 측정 단위", TEST_LIKE, {"MeasurementUnit"}, "test→unit", None, use="TEST_INTERPRETATION"),
    _p("HAS_REFERENCE_RANGE", "검사 → 기준 범위(대상 인구 필수)", TEST_LIKE, {"ReferenceRange"}, "test→range", None, appl=True,
       use="TEST_INTERPRETATION", forbid="기준 범위는 대상 인구·방법·단위가 맞을 때만"),
    _p("HAS_APPLICABILITY_CONDITION", "검사·점수·관계 → 적용 조건", TEST_LIKE | {"TestResult"} | TREATMENT_LIKE,
       CONDITION_LIKE, "test→condition", None, use="TEST_INTERPRETATION"),
    _p("SUPPORTS_HYPOTHESIS", "결과·소견이 가설을 지지(적용 조건 필수)", FINDING_LIKE, _DIS, "evidence→hypothesis", None, appl=True,
       use="HYPOTHESIS_DIRECTION", forbid="지지 ≠ 확진"),
    _p("WEAKENS_HYPOTHESIS", "결과·소견이 가설을 약화(적용 조건 필수)", FINDING_LIKE, _DIS, "evidence→hypothesis", None, appl=True,
       use="HYPOTHESIS_DIRECTION", forbid="약화 ≠ 배제 확정. 적용 조건 미충족이면 사용 금지"),
    # 치료
    _p("TREATED_WITH", "질병 → 치료(적용 조건 필수)", _DIS, TREATMENT_LIKE, "disease→treatment", None, appl=True, use="REFERENCE",
       forbid="치료 존재 ≠ 치료 권고"),
    _p("MAY_CAUSE_ADVERSE_EFFECT", "치료 → 부작용", TREATMENT_LIKE, {"AdverseEffect"} | FINDING_LIKE | _DIS, "treatment→effect", None,
       use="REFERENCE"),
    _p("HAS_TREATMENT_RESPONSE", "치료 → 반응 범주", TREATMENT_LIKE, {"TreatmentResponse"}, "treatment→response", None, use="REFERENCE"),
    # 출처·시간·파생
    _p("SUPPORTED_BY_SOURCE", "단언·관측 → 출처", GENERAL_ANY | PATIENT_LAYER_TYPES, SOURCE_LIKE | {"ClinicalObservation"},
       "claim→source", None, src=False, layer="GENERAL", use="PROVENANCE"),
    _p("OBSERVED_AT", "관측 → 관측 시각(리터럴)", PATIENT_LAYER_TYPES, frozenset(), "observation→time", None, src=False,
       layer="PATIENT", use="PROVENANCE"),
    _p("AVAILABLE_AT", "관측 → 이용 가능 시각(리터럴)", PATIENT_LAYER_TYPES, frozenset(), "observation→time", None, src=False,
       layer="PATIENT", use="PROVENANCE"),
    _p("DERIVED_FROM", "파생 개념·관측 → 원천", GENERAL_ANY | PATIENT_LAYER_TYPES, GENERAL_ANY | PATIENT_LAYER_TYPES,
       "derived→origin", None, src=False, use="PROVENANCE"),
    _p("DEPENDS_ON", "소견 A 가 소견 B 에 의존(독립 근거 아님)", FINDING_LIKE | PATIENT_CHAR, FINDING_LIKE | PATIENT_CHAR, "A→B",
       None, use="PROVENANCE", forbid="의존 소견을 독립 근거로 세지 않음"),
    # 매핑(SKOS 의미)
    _p("EXACT_MATCH", "같은 의미(교환 가능)", GENERAL_ANY, GENERAL_ANY, "symmetric", "EXACT_MATCH", True, layer="MAPPING",
       use="MAPPING"),
    _p("BROAD_MATCH", "대상이 더 넓다", GENERAL_ANY, GENERAL_ANY, "narrow→broad", "NARROW_MATCH", layer="MAPPING", use="MAPPING",
       forbid="BROAD→EXACT 승격 금지"),
    _p("NARROW_MATCH", "대상이 더 좁다", GENERAL_ANY, GENERAL_ANY, "broad→narrow", "BROAD_MATCH", layer="MAPPING", use="MAPPING",
       forbid="상위 표현을 하위 개념으로 자동 매핑 금지"),
    _p("RELATED_MATCH", "관련(동일 아님)", GENERAL_ANY, GENERAL_ANY, "symmetric", "RELATED_MATCH", layer="MAPPING", use="MAPPING",
       forbid="관련 ≠ 동일"),
    # 확장(01B v1 유형 의미 보존)
    _p("NOT_INFORMATIVE_FOR", "이 맥락에서 정보가 없거나 잘못 쓰기 쉬움(01B NOT_INFORMATIVE)", GENERAL_ANY, _DIS,
       "item→disease", None, appl=True, use="NOT_DISCRIMINATING", forbid="이 항목으로 판정 방향을 만들지 않음", ext=True),
    _p("MUST_NOT_MAP_TO", "용어 매핑 금지 제약(01B ONTOLOGY_CONSTRAINT)", GENERAL_ANY, GENERAL_ANY, "source→forbidden target", None,
       layer="MAPPING", use="PROHIBITION", forbid="이 방향 매핑·승격 금지", ext=True),
    # 환자 기록층
    _p("HAS_ENCOUNTER", "환자 → 방문", {"Patient"}, {"Encounter"}, "patient→encounter", None, src=False, layer="PATIENT",
       use="PATIENT_RECORD"),
    _p("HAS_OBSERVATION", "방문 → 관측", {"Encounter", "Patient"}, {"ClinicalObservation"}, "encounter→observation", None, src=False,
       layer="PATIENT", use="PATIENT_RECORD"),
    _p("INSTANCE_OF", "환자 인스턴스 → 일반 개념", PATIENT_LAYER_TYPES, GENERAL_ANY, "instance→concept", None, src=False,
       layer="PATIENT", use="PATIENT_RECORD", forbid="인스턴스 → 상위 개념은 계층 유도만, 하위 개념 유도 금지"),
    _p("HAS_HYPOTHESIS", "방문 → 잠정 가설", {"Encounter"}, {"ClinicalHypothesis"}, "encounter→hypothesis", None, src=False,
       layer="PATIENT", use="PATIENT_RECORD", forbid="가설 ≠ 확진"),
    _p("HAS_CONFIRMED_DIAGNOSIS", "방문 → 확진 기록(판단 시점 이전 이용 가능한 기록만)", {"Encounter"}, {"ConfirmedDiagnosis"},
       "encounter→diagnosis", None, src=False, layer="PATIENT", use="PATIENT_RECORD",
       forbid="확진 기록이 모든 증상을 설명한다고 자동 확정 금지"),
]}

# 사양 관계 목록(확장 제외) — 문서·테스트에서 누락 여부 확인용
SPEC_PREDICATES = ("IS_A", "HAS_SUBTYPE", "HAS_STATE", "HAS_STAGE", "HAS_SEVERITY", "HAS_COMPLICATION", "MAY_PROGRESS_TO", "ASSOCIATED_WITH",
                   "CAN_EXPLAIN", "HAS_PHENOTYPE", "SHARED_NONSPECIFIC", "DISCRIMINATING_FOR_REVIEW", "HAS_RISK_FACTOR",
                   "COEXISTENCE_PLAUSIBLE", "EVALUATED_BY", "MEASURES", "HAS_RESULT", "HAS_UNIT", "HAS_REFERENCE_RANGE",
                   "HAS_APPLICABILITY_CONDITION", "SUPPORTS_HYPOTHESIS", "WEAKENS_HYPOTHESIS", "TREATED_WITH", "MAY_CAUSE_ADVERSE_EFFECT",
                   "HAS_TREATMENT_RESPONSE", "SUPPORTED_BY_SOURCE", "OBSERVED_AT", "AVAILABLE_AT", "DERIVED_FROM", "DEPENDS_ON",
                   "EXACT_MATCH", "BROAD_MATCH", "NARROW_MATCH", "RELATED_MATCH")

EVIDENCE_TYPES = ("GUIDELINE", "INTERNATIONAL_STRATEGY_REPORT", "SYSTEMATIC_REVIEW_META_ANALYSIS", "SYSTEMATIC_REVIEW_SMALL", "RCT",
                  "PROSPECTIVE_COHORT", "CROSS_SECTIONAL_WITH_FOLLOWUP", "DERIVATION_EXTERNAL_VALIDATION", "VALIDATED_PREDICTION_RULE_ITEM",
                  "IPD_META_ANALYSIS", "SINGLE_CENTER_COHORT", "RCT_POST_HOC", "DERIVATION_VALIDATION", "PROSPECTIVE_MANAGEMENT_STUDY",
                  "AI_CURATED_KB", "ONTOLOGY","OFFICIAL_TERMINOLOGY_HIERARCHY", "MODEL_DESIGN", "SYNTHETIC_SCHEMA_TEST",
                  "SYNTHETIC_LOAD")
SYNTHETIC_EVIDENCE_TYPES = ("SYNTHETIC_SCHEMA_TEST", "SYNTHETIC_LOAD")


@dataclass(frozen=True)
class CodeMapping:
    """개념 → 표준 코드. match 는 SKOS 의미(contract.MappingStatus). provenance 는 어떻게 확인했는지."""
    system: str                       # HPO / SNOMEDCT / NCIT / MONDO / ICD10CM / LOINC / RXNORM / HGNC / UCUM / UMLS_CUI
    code: str
    match: str                        # EXACT_MATCH / BROAD_MATCH / NARROW_MATCH / RELATED_MATCH
    provenance: str                   # 예: 'SNOMED RF2 20260901 Concept active=1 + FSN 확인(로컬)'
    validation: str = "UNVALIDATED"   # contract.ValidationStatus 값

    def __post_init__(self):
        if self.match not in ("EXACT_MATCH", "BROAD_MATCH", "NARROW_MATCH", "RELATED_MATCH"):
            raise ValueError(f"mapping match {self.match}")
        if not self.provenance:
            raise ValueError("mapping provenance required")


@dataclass(frozen=True)
class Concept:
    concept_id: str
    concept_type: str
    label: str
    layer: str = "GENERAL"
    codes: tuple = ()                 # CodeMapping 들
    legacy_m3_id: str | None = None   # 01B M3/M4 입력 개념 이름(호환 어댑터용). 없으면 M3 입력과 연결되지 않음
    module: str = "core"
    synthetic: bool = False           # 합성 스키마 검증·부하용 개념
    definition_source: str = ""       # 이 개념을 만든 근거(공식 ID 확인 경로 또는 01B 항목)
    components: tuple = ()            # 후조합(post-coordination): (('focus', concept_id), ('laterality', 'UNILATERAL')) 등
    attrs: tuple = ()

    def attr(self, k, d=None):
        return dict(self.attrs).get(k, d)


@dataclass(frozen=True)
class SourceRef:
    """단언이 인용한 출처 1건(원 표기 그대로 보존)."""
    source_id: str
    citation: str
    url: str = ""
    location: str = ""
    verification: str = ""            # ORIGINAL / ORIGINAL_EXCERPT / ABSTRACT / MEMORY / LOCAL_FILE / NONE


@dataclass(frozen=True)
class EvidenceSource:
    source_id: str
    citation: str
    source_type: str                  # Guideline / ResearchArticle / EvidenceSource
    version: str = ""
    url: str = ""
    license: str = ""


ASSERTION_REQUIRED = ("assertion_id", "relation_id", "subject_id", "predicate", "object_id", "source_id", "source_version",
                      "source_location", "evidence_type", "applicability_conditions", "population_scope", "clinical_context",
                      "limitations", "validation_status", "permitted_use", "created_at", "updated_at")


@dataclass(frozen=True)
class KnowledgeAssertion:
    """일반 지식 관계 1건(산출물 5: 출처·버전·적용 조건 구조).
    relation_id 는 원 관계 ID(01B R0xx 등) — 한 원 관계가 여러 (주어, 목적어) 쌍이면 assertion_id 만 다르다."""
    assertion_id: str
    relation_id: str
    subject_id: str
    predicate: str
    object_id: str
    source_id: str                    # 대표 출처 id(여러 개면 source_refs 전체 보존)
    source_version: str
    source_location: str
    evidence_type: str
    applicability_conditions: str     # 원문 서술(자유 텍스트) — 그대로 보존
    population_scope: str
    clinical_context: str
    limitations: str
    validation_status: str            # contract.ValidationStatus
    permitted_use: str                # contract.PermittedUse
    created_at: str
    updated_at: str
    required_conditions: tuple = ()   # 구조화된 적용 조건: 개념 ID 들(모두 환자에서 확인돼야 관계 사용)
    result_polarity: str | None = None  # 결과 극성 조건(POSITIVE/NEGATIVE) — 검사 결과 관계
    qualifiers: tuple = ()            # (('threshold', ...),) 등 정량 조건(출처에 있을 때만)
    source_refs: tuple = ()           # SourceRef 전체(원 인용 문자열·위치·확인 수준)
    certainty: str = ""
    semantic_tags: tuple = ()         # 판단 의미 표지(예: 'SINGLE_SCORE_ITEM', 'FLAG:coexistence_plausible') — 근거 행 ID 와 함께 문서화
    legacy: tuple = ()                # 원본 보존 필드((key, value) 쌍; 01B relation_type·scope·finding·order 등)
    conflict_group: str | None = None  # 충돌 단언 묶음(덮어쓰기 금지, 함께 보존)
    module: str = "core"

    def leg(self, k, d=None):
        return dict(self.legacy).get(k, d)

    @property
    def is_synthetic(self) -> bool:
        return self.evidence_type in SYNTHETIC_EVIDENCE_TYPES


@dataclass
class KnowledgeVersionInfo:
    version_hash: str
    n_concepts: int
    n_assertions: int
    modules: tuple
    schema_version: str
    built_from: dict = field(default_factory=dict)

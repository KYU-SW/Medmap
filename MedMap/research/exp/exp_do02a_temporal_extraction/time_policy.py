"""EXP-DO-02A 문서별 시간 가용성 정책(산출물 2, STEP5). 파일 I/O 없음.

시각 구분(사양): 증상 발생(onset, 본문 속성) / 관측(observed_at) / 진술 / 검사 의뢰(ordered_at) / 시행(performed_at)
  / 결과 생성 / 문서 작성(charted_at) / 저장(stored_at) / 임상의 이용 가능(available_at).
핵심 규칙
  R0 참조 기준(색인 CTPA 판독문·Ext-PE 라벨)은 어떤 시점에도 입력 금지 → NOT_AVAILABLE_AS_OF + PROHIBITED_FOR_REASONING.
     의뢰 사유(INDICATION)가 적혀 있어도 마찬가지(사양: CTPA 판독문은 T1 입력 금지).
  R1 charttime(작성·차트 시각) = 이용 가능 시각으로 가정하지 않는다. 문서 유형별로 이용 가능 시각 근거를 정한다.
     (MIMIC Note 공식 문서: charttime 은 'not necessarily when the note was fully written', storetime 은
      'usually when the note was completed and signed')
  R2 이용 가능 시각을 정할 수 없으면 TIME_UNCERTAIN. 양성·음성으로 바꾸지 않는다.
  R3 이용 가능 시각 > T 이면 NOT_AVAILABLE_AS_OF. 단 사후 문서(퇴원 요약 등)가 T 이전 사건을 회고 서술한 섹션은
     RETROSPECTIVE_ONLY(결과를 알고 쓴 요약일 수 있음 — 입력 금지, 회고 분석에만).
  R4 시각 역전(저장 < 작성, 관측 > 이용 가능)은 TIME_UNCERTAIN(TIME_ORDER_INCONSISTENT).
  R5 연도만 있는 문서(ER-REASON)는 시각 정밀도가 부족 → TIME_UNCERTAIN.
  R6 영상 판독문 INDICATION 섹션은 의뢰 의사의 의심(가설) 기록이지 환자 관측이 아님 → 최대 REFERENCE_ONLY.
  R7 ED 진단 코드는 공식 README 상 퇴원 후 코더가 부여 → 같은 방문의 판단 시점에는 NOT_AVAILABLE_AS_OF.
  R8 triage 주호소는 시각 열이 없다. 공식 README('All patients who present to the ED are immediately triaged')에 근거해
     기본 정책은 도착 시각에 이용 가능(ASSUMED_AT_ARRIVAL, 가정임을 기록). strict=True 면 TIME_UNCERTAIN.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

POLICY_VERSION = "do02a-time-policy-0.1.0"

RETROSPECTIVE_TYPES = frozenset({"DISCHARGE_SUMMARY", "ER_REASON_DISCHARGE_SUMMARY"})
# 사후 문서에서 '입원 전 사건을 회고 서술'하는 섹션(머리말 정규화 이름)
RETROSPECTIVE_SECTIONS = frozenset({"CHIEF COMPLAINT", "HISTORY OF PRESENT ILLNESS", "HPI", "PAST MEDICAL HISTORY", "PMH",
                                    "SOCIAL HISTORY", "FAMILY HISTORY", "MAJOR SURGICAL OR INVASIVE PROCEDURE",
                                    "MEDICATIONS ON ADMISSION", "PHYSICAL EXAM", "ADMISSION PHYSICAL EXAM",
                                    "PERTINENT RESULTS", "ALLERGIES"})
INDICATION_SECTIONS = frozenset({"INDICATION", "CLINICAL INDICATION", "HISTORY", "REASON FOR EXAM", "CLINICAL HISTORY"})
REFERENCE_ROLES = frozenset({"INDEX_CTPA", "REFERENCE_LABEL"})

# 문서 유형 → 이용 가능 시각 근거(문서화용 + assess 분기용)
SOURCE_POLICIES: dict[str, dict] = {
    "ED_TRIAGE_CC": {"dataset": "MIMIC-IV-ED 2.2 triage.chiefcomplaint", "available_from": "arrival(ASSUMED)",
                     "basis": "README: triaged immediately; table has no time column"},
    "MCMED_TRIAGE_CC": {"dataset": "MC-MED visits.CC", "available_from": "Arrival_time(ASSUMED)",
                        "basis": "official page: 'Chief complaint(s) at triage'; no triage timestamp column"},
    "RADIOLOGY_REPORT": {"dataset": "MIMIC-IV-Note 2.2 radiology(note_type RR)", "available_from": "storetime",
                         "basis": "storetime = completed and signed (official docs)"},
    "RADIOLOGY_ADDENDUM": {"dataset": "MIMIC-IV-Note 2.2 radiology(note_type AR)", "available_from": "storetime",
                           "basis": "addendum has its own storetime"},
    "MCMED_RAD_IMPRESSION": {"dataset": "MC-MED rads.Impression", "available_from": "Result_time",
                             "basis": "official page: Result_time reflects when the attending's impression was posted"},
    "DISCHARGE_SUMMARY": {"dataset": "MIMIC-IV-Note 2.2 discharge", "available_from": "storetime",
                          "basis": "written at/after discharge; same-encounter content never available at ED decision"},
    "ED_DIAGNOSIS_CODE": {"dataset": "MIMIC-IV-ED diagnosis", "available_from": "never within same stay",
                          "basis": "README: determined by trained coders after hospital discharge"},
    "PRIOR_DX_CODE": {"dataset": "MIMIC-IV hosp diagnoses_icd (prior admissions)", "available_from": "prior dischtime",
                      "basis": "01A policy"},
    "ER_REASON_NOTE": {"dataset": "ER-REASON 1.1.0 er_reason.csv *_Text", "available_from": "unknown(year only)",
                       "basis": "only *_Year columns in header — no time of day"},
    "SYNTHETIC": {"dataset": "synthetic fixture", "available_from": "given available_at", "basis": "test"},
}


class TimePolicyError(ValueError):
    pass


@dataclass(frozen=True)
class DocumentMeta:
    source_id: str
    source_type: str
    patient_key: str
    encounter_key: str | None = None
    charted_at: datetime | None = None          # charttime(작성·차트) — 이용 가능 아님
    stored_at: datetime | None = None           # storetime(저장·서명)
    performed_at: datetime | None = None        # 검사 시행(영상 charttime 등)
    result_at: datetime | None = None           # 결과 게시(MC-MED Result_time)
    arrival_at: datetime | None = None          # 방문 도착(triage 가정용)
    available_at: datetime | None = None        # 명시적으로 주어진 이용 가능 시각(합성·사전 계산)
    time_precision: str = "EXACT"               # EXACT / YEAR_ONLY / NONE
    reference_role: str | None = None           # INDEX_CTPA / REFERENCE_LABEL / None
    same_encounter_as_decision: bool | None = None
    is_synthetic: bool = False

    def __post_init__(self):
        for n in ("charted_at", "stored_at", "performed_at", "result_at", "arrival_at", "available_at"):
            v = getattr(self, n)
            if v is not None and v.tzinfo is None:
                raise TimePolicyError(f"{n} must be timezone-aware")


@dataclass(frozen=True)
class TimeDecision:
    availability: str                           # contract.TimeAvailability 값
    available_at: datetime | None
    observed_at: datetime | None
    documented_at: datetime | None
    reasons: tuple[str, ...]
    permitted_use_cap: str                      # 이 시간 판정이 허용하는 최대 사용 수준
    time_basis: str
    policy_version: str = POLICY_VERSION
    extra: dict = field(default_factory=dict)


def resolve_available_at(doc: DocumentMeta, strict: bool = False) -> tuple[datetime | None, str, list[str]]:
    """문서 유형별 이용 가능 시각 근거. (시각, 근거, 사유) — 시각 None 은 '모름'."""
    reasons: list[str] = []
    st = doc.source_type
    if doc.time_precision == "YEAR_ONLY" or st == "ER_REASON_NOTE":
        return None, "YEAR_ONLY_PRECISION", ["YEAR_ONLY_PRECISION"]
    if st in ("ED_TRIAGE_CC", "MCMED_TRIAGE_CC"):
        if strict:
            return None, "STRICT_NO_TRIAGE_TIME", ["NO_TRIAGE_TIME_COLUMN"]
        if doc.arrival_at is None:
            return None, "NO_ARRIVAL_TIME", ["NO_ARRIVAL_TIME"]
        return doc.arrival_at, "ASSUMED_AT_ARRIVAL", ["ASSUMED_AT_ARRIVAL"]
    if st in ("RADIOLOGY_REPORT", "RADIOLOGY_ADDENDUM", "DISCHARGE_SUMMARY"):
        if doc.stored_at is None:
            if doc.charted_at is not None:
                reasons.append("CHARTTIME_ONLY_NOT_AVAILABILITY")
            return None, "NO_STORETIME", reasons + ["NO_STORETIME"]
        return doc.stored_at, "STORETIME", reasons
    if st == "MCMED_RAD_IMPRESSION":
        if doc.result_at is None:
            return None, "NO_RESULT_TIME", ["NO_RESULT_TIME"]
        return doc.result_at, "RESULT_TIME", reasons
    if st == "ED_DIAGNOSIS_CODE":
        return None, "CODED_AFTER_DISCHARGE", ["CODED_AFTER_DISCHARGE"]
    if doc.available_at is not None:
        return doc.available_at, "GIVEN_AVAILABLE_AT", reasons
    if doc.charted_at is not None:
        return None, "CHARTTIME_ONLY", ["CHARTTIME_ONLY_NOT_AVAILABILITY"]
    return None, "NO_TIME", ["NO_AVAILABILITY_TIME"]


def assess(doc: DocumentMeta, decision_time: datetime, section: str | None = None, strict: bool = False) -> TimeDecision:
    """한 문서(또는 그 섹션)의 시점 T 기준 가용성. 보수적: 모르면 TIME_UNCERTAIN."""
    if decision_time is None or decision_time.tzinfo is None:
        raise TimePolicyError("decision_time must be timezone-aware")
    T = decision_time
    sec = (section or "").strip().upper()
    observed = doc.performed_at or doc.charted_at
    if doc.reference_role in REFERENCE_ROLES:
        return TimeDecision("NOT_AVAILABLE_AS_OF", None, observed, doc.charted_at,
                            ("REFERENCE_STANDARD_NEVER_INPUT", f"role={doc.reference_role}"),
                            "PROHIBITED_FOR_REASONING", "REFERENCE_ROLE")
    if doc.source_type == "ED_DIAGNOSIS_CODE" and doc.same_encounter_as_decision is not False:
        return TimeDecision("NOT_AVAILABLE_AS_OF", None, None, None, ("CODED_AFTER_DISCHARGE",),
                            "PROHIBITED_FOR_REASONING", "CODED_AFTER_DISCHARGE")
    av, basis, reasons = resolve_available_at(doc, strict=strict)
    cap = "ACTIVE_FOR_REASONING"
    if sec in INDICATION_SECTIONS and doc.source_type in ("RADIOLOGY_REPORT", "RADIOLOGY_ADDENDUM"):
        cap = "REFERENCE_ONLY"
        reasons = reasons + ["INDICATION_SECTION_ORDERING_SUSPICION"]
    if doc.charted_at and doc.stored_at and doc.stored_at < doc.charted_at:
        return TimeDecision("TIME_UNCERTAIN", av, observed, doc.charted_at, tuple(reasons + ["TIME_ORDER_INCONSISTENT"]),
                            "REFERENCE_ONLY", basis)
    if av is None:
        return TimeDecision("TIME_UNCERTAIN", None, observed, doc.charted_at, tuple(reasons or ["NO_AVAILABILITY_TIME"]),
                            "REFERENCE_ONLY", basis)
    if observed is not None and observed > av:
        return TimeDecision("TIME_UNCERTAIN", av, observed, doc.charted_at, tuple(reasons + ["TIME_ORDER_INCONSISTENT"]),
                            "REFERENCE_ONLY", basis)
    if av > T:
        retro = doc.source_type in RETROSPECTIVE_TYPES and sec in RETROSPECTIVE_SECTIONS
        if retro:
            return TimeDecision("RETROSPECTIVE_ONLY", av, observed, doc.charted_at,
                                tuple(reasons + ["DOCUMENTED_AFTER_T", "RETROSPECTIVE_NARRATIVE"]), "REFERENCE_ONLY", basis)
        extra = ["DOCUMENTED_AFTER_T"]
        if observed is not None and observed <= T:
            extra.append("OBSERVED_BEFORE_T_STORED_AFTER_T")
        return TimeDecision("NOT_AVAILABLE_AS_OF", av, observed, doc.charted_at, tuple(reasons + extra),
                            "PROHIBITED_FOR_REASONING", basis)
    if doc.source_type in RETROSPECTIVE_TYPES and doc.same_encounter_as_decision:
        # 같은 방문의 퇴원 요약이 T 이전에 저장될 수 없음 — 데이터 오류로 보고 사용하지 않음
        return TimeDecision("TIME_UNCERTAIN", av, observed, doc.charted_at,
                            tuple(reasons + ["SAME_ENCOUNTER_DISCHARGE_BEFORE_T_IMPLAUSIBLE"]), "REFERENCE_ONLY", basis)
    return TimeDecision("AVAILABLE_AS_OF", av, observed, doc.charted_at, tuple(reasons), cap, basis)


_USE_ORDER = ("PROHIBITED_FOR_REASONING", "DEPRECATED", "REFERENCE_ONLY", "UNVALIDATED", "ACTIVE_FOR_REASONING")


def min_use(*uses: str) -> str:
    """가장 제한적인 사용 수준."""
    return min(uses, key=_USE_ORDER.index)

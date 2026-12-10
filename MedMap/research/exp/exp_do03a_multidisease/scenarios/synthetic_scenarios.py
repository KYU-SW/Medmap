"""EXP-DO-03A 합성 시나리오 12종(사양 §10) + 추가 실험용 변형. **구조 검증용 — 전문가 미검증, 임상 사례 아님.**

- 입력은 공통 계약(contract.ClinicalEvidence)만. 개념은 02B 온톨로지에 이미 있는 것(HPO·SNOMED·MM: 개념)만 쓴다.
- 새 기준·임계값 없음: 수치를 넣지 않고 원천 범주(PRESENT/ABSENT, 결과 범주 개념)만 쓴다.
- expected 는 '이 지식(01B 46관계)으로 구조상 나와야 하는 결과'를 실행 전에 적은 것(임상 정답 아님).
  designed: 시나리오를 만들 때 넣은 소견 묶음(COPD 기록 / PE 검토 단서). PE='CUE' = PE 검토 단서가 들어 있음,
  'CONSIDER' = 단서는 없으나 고려가 필요하도록 만든 사례(위험요인·검사 대기), 'NONE' = PE 단서 없음.
- 시각: 가상 연도 2100. T0 = 판단 시점.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from md03a import _paths  # noqa: E402,F401
from contract import (AssertionStatus, ClinicalEvidence, MappingStatus, PermittedUse, TimeAvailability,  # noqa: E402
                      ValidationStatus)
from ontology.patient_kg import HypothesisInput, MeasurementInput  # noqa: E402

T0 = datetime(2100, 1, 1, 12, 0, tzinfo=timezone.utc)
SYNTHETIC_NOTE = "SYNTHETIC_STRUCTURE_TEST_ONLY(전문가 미검증, 임상 사례 아님)"


def t(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def ev(eid, concept_id, ctype="Symptom", status="PRESENT", avail=-60, ta="AVAILABLE_AS_OF", source=None, source_type="ED_TRIAGE_CC",
       laterality=None, temporality="CURRENT", provenance=None, mapping="EXACT_MATCH"):
    a = t(avail) if avail is not None else None
    return ClinicalEvidence(
        evidence_id=eid, concept_id=concept_id, concept_type=ctype, concept_name=concept_id, original_concept=f"synthetic:{concept_id}",
        assertion_status=AssertionStatus(status), time_availability=TimeAvailability(ta), observed_at=a, documented_at=a, available_at=a,
        source_id=source or f"SYN-DOC-{eid}", source_type=source_type, ontology_version="do03a-synthetic",
        mapping_status=MappingStatus(mapping), validation_status=ValidationStatus.SYNTHETIC_TEST_ONLY,
        permitted_use=PermittedUse.ACTIVE_FOR_REASONING, provenance=dict(provenance or {"extraction_method": "SYNTHETIC_FIXTURE"}),
        temporality=temporality, experiencer="PATIENT", laterality=laterality)


def copd_hx(eid="copd_hx"):
    return ev(eid, "SNOMEDCT:13645005", "Disease", "PRESENT", -100000, source_type="PROBLEM_LIST",
              provenance={"extraction_method": "SYNTHETIC_FIXTURE", "diagnosis_status": "CONFIRMED"})


EXAC = HypothesisInput("h_exac", "MM:COPD_EXACERBATION", "EXPERIMENTAL_ASSIGNED")
UNILAT = "MM:UNILATERAL_LEG_PAIN_OR_SWELLING"


@dataclass
class Scenario:
    sid: str
    title: str
    evidences: list
    hypotheses: list = field(default_factory=list)
    measurements: list = field(default_factory=list)
    as_of: datetime = T0
    designed: dict = field(default_factory=dict)
    expected: dict = field(default_factory=dict)       # {"copd": status, "pe": status} 구조 기대(실행 전 기록)
    notes: str = ""
    designed_dependencies: list = field(default_factory=list)   # 같은 독립 묶음이어야 하는 개념 집합(설계)
    designed_conflicts: list = field(default_factory=list)      # 충돌로 기록돼야 하는 개념(설계)


def scenarios() -> list[Scenario]:
    S = []
    S.append(Scenario("S01", "COPD 만(PE 구별 단서 모두 확인 음성, D-dimer 음성 + 비고확률 기록)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("co", "HP:0012735"), ev("he", "HP:0002105", status="ABSENT"),
                       ev("pl", "HP:0033771", status="ABSENT"), ev("ul", UNILAT, "ClinicalFinding", "ABSENT"),
                       ev("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED", "ApplicabilityCondition", source_type="ED_NOTE"),
                       ev("dd", "MM:DDIMER_RESULT_NEGATIVE", "TestResult", source_type="LAB")],
                      designed={"COPD": True, "PE": "NONE"}, expected={"copd": "SUPPORTED", "pe": "WEAKENED"}))
    S.append(Scenario("S02", "PE 만(COPD 기록 없음, 흉막성 흉통·좌측 하지 증상·과거 VTE)",
                      [ev("dy", "HP:0002094"), ev("tc", "HP:0001649", "Sign"), ev("pl", "HP:0033771"),
                       ev("leg", "MM:CC_LEG_PAIN_OR_SWELLING", laterality="LEFT"),
                       ev("vte", "MM:HX_VTE", "MedicalHistory", "HISTORICAL", -50000, source_type="PROBLEM_LIST")],
                      designed={"COPD": False, "PE": "CUE"}, expected={"copd": "NOT_APPLICABLE", "pe": "SUPPORTED"}))
    S.append(Scenario("S03", "COPD + PE 동시(공유 소견 + 객혈 + 우측 하지 증상)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("tp", "HP:0002789", "Sign"), ev("hx", "HP:0012418", "Sign"),
                       ev("he", "HP:0002105"), ev("leg", "MM:CC_LEG_PAIN_OR_SWELLING", laterality="RIGHT")], [EXAC],
                      designed={"COPD": True, "PE": "CUE"}, expected={"copd": "SUPPORTED", "pe": "SUPPORTED"}))
    S.append(Scenario("S04", "공통 증상만(호흡곤란·빈호흡·빈맥·저산소, 구별 단서 기록 없음)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("tp", "HP:0002789", "Sign"), ev("tc", "HP:0001649", "Sign"),
                       ev("hx", "HP:0012418", "Sign")], [EXAC],
                      designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "UNKNOWN"},
                      notes="F1(공유 소견 흡수) 재현용"))
    s4 = S[-1]
    S.append(Scenario("S05", "새 검사 정보 추가(T0+60: D-dimer 양성 결과가 T0+30 에 이용 가능)",
                      s4.evidences + [ev("dd", "MM:DDIMER_RESULT_POSITIVE", "TestResult", avail=30, source_type="LAB")], [EXAC],
                      as_of=t(60), designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "UNKNOWN"},
                      notes="R051: D-dimer 양성은 PE 근거 아님 → 상태 불변이어야 함. T0 시점 실행은 S04 와 같아야 함(시점 이후 제외)"))
    S.append(Scenario("S06", "중요 검사 미실시(D-dimer 미시행, 객혈 언급 없음)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("tc", "HP:0001649", "Sign"), ev("he", "HP:0002105", status="NOT_MENTIONED"),
                       ev("ddo", "MM:DDIMER", "LaboratoryTest", source_type="LAB_ORDER")], [EXAC],
                      [MeasurementInput("m_dd", "ddo", "MM:DDIMER", "NOT_PERFORMED")],
                      designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "UNKNOWN"}))
    S.append(Scenario("S07", "기존 질병으로 설명되는/안 되는 근거 혼재(호흡곤란·빈호흡 + 흉막성 흉통)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("tp", "HP:0002789", "Sign"), ev("pl", "HP:0033771")], [EXAC],
                      designed={"COPD": True, "PE": "CUE"}, expected={"copd": "SUPPORTED", "pe": "SUPPORTED"}))
    S.append(Scenario("S08", "충돌 근거(객혈: 분류 기록 PRESENT, 의사 기록 ABSENT)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("he1", "HP:0002105", source="TRIAGE-8"),
                       ev("he2", "HP:0002105", status="ABSENT", source="MDNOTE-8", avail=-20, source_type="ED_NOTE")], [EXAC],
                      designed={"COPD": True, "PE": "CUE"}, expected={"copd": "SUPPORTED", "pe": "CONFLICT"},
                      designed_conflicts=["MM:CC_HEMOPTYSIS"]))
    S.append(Scenario("S09", "같은 원인 중복 근거(객혈 2문서 + 같은 원천 행에서 나온 흉막성 흉통의 파생 기록)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("he1", "HP:0002105", source="TRIAGE-9"),
                       ev("he2", "HP:0002105", source="MDNOTE-9", avail=-20, source_type="ED_NOTE"),
                       ev("pl", "HP:0033771", source="MDNOTE-9", avail=-20, source_type="ED_NOTE",
                          provenance={"extraction_method": "SYNTHETIC_FIXTURE", "same_record_as": "MDNOTE-9#line3"}),
                       ev("he3", "HP:0002105", source="MDNOTE-9", avail=-20, source_type="ED_NOTE",
                          provenance={"extraction_method": "SYNTHETIC_FIXTURE", "same_record_as": "MDNOTE-9#line3"})], [EXAC],
                      designed={"COPD": True, "PE": "CUE"}, expected={"copd": "SUPPORTED", "pe": "SUPPORTED"},
                      notes="객혈 3관측(2문서) = 1 개념 노드, 흉막성 흉통과 같은 원천 행 → 1 독립 묶음",
                      designed_dependencies=[["MM:CC_HEMOPTYSIS", "MM:PLEURITIC_CHEST_PAIN"]]))
    S.append(Scenario("S10", "비적용 지침 포함(D-dimer 음성인데 검사 전 확률 기록 없음, 활성 여부 모르는 악성 과거력, 객혈 있음)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("he", "HP:0002105"),
                       ev("dd", "MM:DDIMER_RESULT_NEGATIVE", "TestResult", source_type="LAB"),
                       ev("mal", "MM:HX_MALIGNANCY", "MedicalHistory", "HISTORICAL", -90000, source_type="PROBLEM_LIST")], [EXAC],
                      designed={"COPD": True, "PE": "CUE"}, expected={"copd": "SUPPORTED", "pe": "SUPPORTED"},
                      notes="R050(조건 PRETEST 미충족)·R041(활성 악성 조건 미충족) 비활성. 후보는 삭제되지 않아야 함"))
    S.append(Scenario("S11", "시간에 따라 기존·새 증상 변화(T0: 평소 호흡곤란·기침, T0+120: 흉막성 흉통·객혈 추가)",
                      [copd_hx(), ev("dy_old", "HP:0002094", avail=-20000, temporality="PAST", source_type="PRIOR_VISIT_NOTE"),
                       ev("dy", "HP:0002094"), ev("co", "HP:0012735"), ev("pl", "HP:0033771", avail=90, source_type="ED_NOTE"),
                       ev("he", "HP:0002105", avail=100, source_type="ED_NOTE")], [EXAC],
                      as_of=t(120), designed={"COPD": True, "PE": "CUE"}, expected={"copd": "SUPPORTED", "pe": "SUPPORTED"},
                      notes="T0 실행 시 PE = UNKNOWN(새 소견은 시점 이후), T0+120 = SUPPORTED"))
    S.append(Scenario("S12", "새 질병 고려 필요하나 확정 근거 부족(과거 VTE·최근 수술 + 공유 소견, 객혈 미확인, D-dimer 대기)",
                      [copd_hx(), ev("dy", "HP:0002094"), ev("hx", "HP:0012418", "Sign"),
                       ev("vte", "MM:HX_VTE", "MedicalHistory", "HISTORICAL", -50000, source_type="PROBLEM_LIST"),
                       ev("sx", "MM:HX_RECENT_SURGERY_OR_FRACTURE", "RiskFactor", source_type="PROBLEM_LIST"),
                       ev("ddo", "MM:DDIMER", "LaboratoryTest", source_type="LAB_ORDER")], [EXAC],
                      [MeasurementInput("m_dd", "ddo", "MM:DDIMER", "PENDING")],
                      designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "UNKNOWN"}))
    return S


def variants() -> dict:
    """추가 실험용 변형(F: 비적용 규칙 / S11 T0 시점 / S05 T0 시점)."""
    base = {s.sid: s for s in scenarios()}
    out = {}
    s10 = base["S10"]
    out["S10b"] = Scenario("S10b", "S10 에서 객혈 제거(D-dimer 음성 + 검사 전 확률 기록 없음만)",
                           [e for e in s10.evidences if e.evidence_id != "he"], s10.hypotheses, designed={"COPD": True, "PE": "CONSIDER"},
                           expected={"copd": "SUPPORTED", "pe": "UNKNOWN"}, notes="R050 비적용 → WEAKENED 가 되면 안 됨")
    out["S10c"] = Scenario("S10c", "S10b + 비고확률 기록(R050 적용 조건 충족)",
                           out["S10b"].evidences + [ev("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED", "ApplicabilityCondition", source_type="ED_NOTE")],
                           s10.hypotheses, designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "WEAKENED"})
    s11 = base["S11"]
    out["S11_T0"] = Scenario("S11_T0", "S11 의 T0 시점", s11.evidences, s11.hypotheses, as_of=T0, designed={"COPD": True, "PE": "CONSIDER"},
                             expected={"copd": "SUPPORTED", "pe": "UNKNOWN"})
    s5 = base["S05"]
    out["S05_T0"] = Scenario("S05_T0", "S05 의 T0 시점(D-dimer 결과 이용 불가)", s5.evidences, s5.hypotheses, as_of=T0,
                             designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "UNKNOWN"})
    out["LC1"] = Scenario("LC1", "폐암 기록(선암 확진) + COPD + 공유 소견 — 모듈 추가 실험 E",
                          [copd_hx(), ev("dy", "HP:0002094"),
                           ev("adc", "SNOMEDCT:254626006", "DiseaseSubtype", source_type="PATHOLOGY_REPORT",
                              provenance={"extraction_method": "SYNTHETIC_FIXTURE", "diagnosis_status": "CONFIRMED"})], [EXAC],
                          designed={"COPD": True, "PE": "CONSIDER"}, expected={"copd": "SUPPORTED", "pe": "UNKNOWN"})
    return out

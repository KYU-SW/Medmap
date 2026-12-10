"""R1 계약 v2: 사양 §5 필드 지원, 개념별 필수/선택, 임의 채움 금지, 열거값, 양방향 어댑터, 공개 뷰."""
import unittest
from dataclasses import fields
from datetime import timedelta

from _common import BASE
from contract import ClinicalEvidence, PermittedUse, ValidationStatus
from r1.contract_r1 import (SPEC_FIELDS, AssertionStatus, ContractError, DiagnosisStatus, DiseaseState, MappingStatus, R1EvidenceV2,
                            TestStatus, TimeAvailability, disease_category, from_legacy, roundtrip_equal, to_legacy)


def mk(**kw):
    d = dict(patient_key="p1", evidence_id="e1", source_record_key="r1", concept_id="MM:CC_DYSPNEA", concept_type="Symptom",
             mapping_status=MappingStatus.EXACT_MATCH, assertion_status=AssertionStatus.PRESENT, source_type="SYN", source_version="v",
             time_availability=TimeAvailability.AVAILABLE_AS_OF, available_at=BASE)
    d.update(kw)
    return R1EvidenceV2(**d)


class Fields(unittest.TestCase):
    def test_all_spec_fields_present(self):
        names = {f.name for f in fields(R1EvidenceV2)}
        self.assertEqual(set(SPEC_FIELDS) - names, set())
        self.assertEqual(len(SPEC_FIELDS), 22)

    def test_not_all_required(self):
        e = mk()                                          # 선택 필드 없이 생성 가능
        self.assertIsNone(e.encounter_key)
        self.assertIsNone(e.numeric_value)

    def test_common_required_no_autofill(self):
        for k in ("patient_key", "source_record_key", "source_version"):
            with self.assertRaises(ContractError, msg=k):
                mk(**{k: ""})

    def test_kind_required(self):
        with self.assertRaises(ContractError):
            mk(concept_id="MM:COPD", concept_type="Disease")                         # 진단 상태·질병 상태 필수
        with self.assertRaises(ContractError):
            mk(concept_id="MM:DDIMER", concept_type="LaboratoryTest", assertion_status=AssertionStatus.NOT_EVALUABLE)   # 검사 상태 필수
        mk(concept_id="MM:COPD", concept_type="Disease", assertion_status=AssertionStatus.HISTORICAL,
           diagnosis_status=DiagnosisStatus.DIAGNOSIS_RECORDED, disease_state=DiseaseState.ACTIVITY_UNKNOWN)

    def test_value_unit_and_test_status_rules(self):
        with self.assertRaises(ContractError):
            mk(concept_id="MM:HR", concept_type="Sign", numeric_value=120.0)       # 단위 없음 + UNIT_UNKNOWN 아님
        mk(concept_id="MM:HR", concept_type="Sign", numeric_value=120.0, test_status=TestStatus.UNIT_UNKNOWN)
        with self.assertRaises(ContractError):
            mk(concept_id="MM:DDIMER", concept_type="LaboratoryTest", test_status=TestStatus.RESULT_PENDING, numeric_value=1.0,
               measurement_unit="x", assertion_status=AssertionStatus.NOT_EVALUABLE)   # 대기인데 결과 있음
        with self.assertRaises(ContractError):
            mk(concept_id="MM:HR", concept_type="Sign", test_status=TestStatus.INTERPRETED, result_interpretation="ABNORMAL")  # 해석 근거 없음
        self.assertEqual(len(TestStatus), 8)

    def test_disease_categories_six(self):
        base = dict(concept_id="MM:COPD", concept_type="Disease")
        got = {
            disease_category(mk(**base, assertion_status=AssertionStatus.HISTORICAL, diagnosis_status=DiagnosisStatus.DIAGNOSIS_RECORDED,
                                disease_state=DiseaseState.PAST_ONLY)),
            disease_category(mk(**base, assertion_status=AssertionStatus.HISTORICAL, diagnosis_status=DiagnosisStatus.DIAGNOSIS_RECORDED,
                                disease_state=DiseaseState.ACTIVITY_UNKNOWN)),
            disease_category(mk(**base, assertion_status=AssertionStatus.UNCERTAIN, diagnosis_status=DiagnosisStatus.PHYSICIAN_SUSPECTED,
                                disease_state=DiseaseState.NOT_STATED)),
            disease_category(mk(**base, assertion_status=AssertionStatus.UNCERTAIN, diagnosis_status=DiagnosisStatus.RESEARCH_HYPOTHESIS,
                                disease_state=DiseaseState.NOT_STATED)),
            disease_category(mk(concept_id="UNMAPPED:x", concept_type="Disease", mapping_status=MappingStatus.UNMAPPED,
                                diagnosis_status=DiagnosisStatus.RELATED_SYMPTOM_ONLY, disease_state=DiseaseState.NOT_STATED)),
            disease_category(mk(concept_id="UNMAPPED:y", concept_type="Disease", mapping_status=MappingStatus.UNMAPPED,
                                diagnosis_status=DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED, disease_state=DiseaseState.NOT_STATED))}
        self.assertEqual(got, {"DIAGNOSIS_RECORD", "ACTIVITY_UNKNOWN", "PHYSICIAN_SUSPECTED", "RESEARCH_HYPOTHESIS",
                               "RELATED_SYMPTOM_ONLY", "EXACT_MAPPING_UNCONFIRMED"})

    def test_time_must_be_tz_aware(self):
        with self.assertRaises(ContractError):
            mk(available_at=BASE.replace(tzinfo=None))

    def test_public_view_drops_local_keys(self):
        v = mk(encounter_key="enc", clinical_event_key="ev").public_view()
        for k in ("patient_key", "encounter_key", "source_record_key", "clinical_event_key", "evidence_id", "provenance"):
            self.assertNotIn(k, v)


class Adapter(unittest.TestCase):
    def test_roundtrip_lossless_for_rich_evidence(self):
        e = mk(concept_id="MM:DDIMER_RESULT_POSITIVE", concept_type="TestResult", test_concept_id="MM:DDIMER", test_status=TestStatus.INTERPRETED,
               result_interpretation="ABNORMAL", numeric_value=1.3, measurement_unit="ug/mL FEU", measurement_method="SOURCE_CATEGORY:LAB_FLAG",
               reference_range="LAB", encounter_key="enc:p1", clinical_event_key="row7", evidence_dependencies=("e0",),
               observed_at=BASE - timedelta(minutes=50), decision_time=BASE)
        self.assertEqual(roundtrip_equal(e), [])
        b = to_legacy(e)
        self.assertEqual(b.measurement.status, "RESULTED")
        self.assertEqual(b.measurement.value, 1.3)
        self.assertEqual(b.evidence.provenance["same_record_as"], "row7")
        self.assertEqual(b.evidence.source_id, "row7".replace("row7", e.source_record_key))

    def test_research_hypothesis_becomes_hypothesis_not_evidence(self):
        e = mk(concept_id="MM:COPD_EXACERBATION", concept_type="DiseaseState", assertion_status=AssertionStatus.UNCERTAIN,
               diagnosis_status=DiagnosisStatus.RESEARCH_HYPOTHESIS, disease_state=DiseaseState.NOT_STATED)
        b = to_legacy(e)
        self.assertIsNone(b.evidence)
        self.assertEqual(b.hypothesis.origin, "EXPERIMENTAL_ASSIGNED")

    def test_from_plain_legacy_requires_patient_key_and_diagnosis_status(self):
        ce = ClinicalEvidence("e9", "MM:COPD", "Disease", "COPD", "copd", AssertionStatus.PRESENT, TimeAvailability.AVAILABLE_AS_OF,
                              BASE, BASE, BASE, "doc", "PROBLEM_LIST", "v", MappingStatus.EXACT_MATCH, ValidationStatus.UNVALIDATED,
                              PermittedUse.ACTIVE_FOR_REASONING, {})
        with self.assertRaises(ContractError):
            from_legacy(ce)                                                       # 환자 키 없음
        with self.assertRaises(ContractError):
            from_legacy(ce, patient_key="p")                                      # 진단 상태 없음 — 임의 채움 금지
        ce2 = ClinicalEvidence("e9", "MM:COPD", "Disease", "COPD", "copd", AssertionStatus.PRESENT, TimeAvailability.AVAILABLE_AS_OF,
                               BASE, BASE, BASE, "doc", "PROBLEM_LIST", "v", MappingStatus.EXACT_MATCH, ValidationStatus.UNVALIDATED,
                               PermittedUse.ACTIVE_FOR_REASONING, {"patient_key": "p", "diagnosis_status": "CONFIRMED"})
        r = from_legacy(ce2)
        self.assertEqual(r.diagnosis_status, DiagnosisStatus.DIAGNOSIS_RECORDED)
        self.assertEqual(r.disease_state, DiseaseState.NOT_STATED)

    def test_legacy_synthetic_scenarios_convert(self):
        """03A 합성 시나리오(기존 계약)가 R1 로 변환되는지 — 환자 키를 명시 인자로만 넣는다(임의 채움 아님)."""
        from r1._paths import load_03a_scenarios
        scenarios = load_03a_scenarios().scenarios
        n_ok, n_err = 0, []
        for s in scenarios():
            ms = {m.evidence_id: m for m in s.measurements}
            for ce in s.evidences:
                try:
                    from_legacy(ce, ms.get(ce.evidence_id), patient_key=f"SYN-{s.sid}")
                    n_ok += 1
                except ContractError as ex:
                    n_err.append((s.sid, ce.evidence_id, str(ex)[:60]))
        self.assertGreater(n_ok, 40)
        for _sid, _eid, msg in n_err:                                             # 거부는 '필수 누락'일 때만
            self.assertIn("MISSING_REQUIRED", msg)


if __name__ == "__main__":
    unittest.main()

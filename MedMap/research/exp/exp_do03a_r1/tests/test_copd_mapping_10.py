"""사양 §6 COPD 합성 테스트 10종 + 매핑 표 성질. 합성 입력만(실데이터 가드 설치됨)."""
import unittest
from datetime import timedelta

from _common import BASE, case, core, dx, pipeline, roles, row, table, active_states
from r1.contract_r1 import (AssertionStatus, DiagnosisStatus, DiseaseState, MappingStatus, R1EvidenceV2, TimeAvailability, to_legacy)
from r1.copd_mapping import PatientMixError, project_record
from r1.structural import OtherEncounterLink, convert_case, research_hypothesis

K = "syn_copd"


def ev(concept, ctype, status, ds=None, dstate=None, mapping=MappingStatus.EXACT_MATCH, minutes=-30, key=K, eid=None, enc=None, **kw):
    t = BASE + timedelta(minutes=minutes)
    return R1EvidenceV2(patient_key=key, evidence_id=eid or f"{key}:{concept}:{minutes}", source_record_key=f"SYN:{concept}:{minutes}",
                        concept_id=concept, concept_type=ctype, mapping_status=mapping, assertion_status=status, source_type="SYNTHETIC",
                        source_version="syn", time_availability=TimeAvailability.AVAILABLE_AS_OF, encounter_key=enc or f"enc:{key}",
                        diagnosis_status=ds, disease_state=dstate, observed_at=t, available_at=t, **kw)


class T01RecordedDiagnosis(unittest.TestCase):
    def test_exact_record_reaches_module_with_original_code_time_source(self):
        c = case(K, records=[dx(K, "J449")])
        cv, kg, a, m3 = pipeline(c)
        self.assertEqual(cv.copd_projection, [("PROJECTED_EXACT", "EXACT_SAME_CONCEPT")])
        self.assertIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertIn("MM:COPD_PRESENT", active_states(a["copd"]))
        self.assertNotIn("MM:COPD_EXACERBATION", active_states(a["copd"]))          # 진단 기록 ≠ 현재 악화
        self.assertTrue(m3.chronic.present)
        e = [x for x in cv.evidences if x.concept_id == "MM:COPD"][0]
        self.assertEqual((e.code_system, e.original_code, e.source_type), ("ICD10CM", "J449", "HOSP_DIAGNOSES_ICD"))
        self.assertEqual(e.available_at, BASE - timedelta(days=400))
        self.assertEqual(e.diagnosis_status, DiagnosisStatus.DIAGNOSIS_RECORDED)
        self.assertEqual(e.disease_state, DiseaseState.ACTIVITY_UNKNOWN)
        leg = to_legacy(e).evidence
        self.assertEqual(leg.provenance["r1"]["original_code"], "J449")
        self.assertEqual(leg.provenance["diagnosis_status"], "RECORDED")             # 'CONFIRMED' 로 의미 확대 금지
        self.assertFalse(kg.confirmed)                                                # 청구 코드 기록으로 ConfirmedDiagnosis 노드 만들지 않음

    def test_subtype_record_projects_upward_only(self):
        c = case(K, records=[dx(K, "J441")])
        cv, _kg, a, m3 = pipeline(c)
        self.assertEqual(cv.copd_projection, [("PROJECTED_SUBTYPE", "SUBTYPE_LOCAL_ISA")])
        self.assertIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertNotIn("MM:COPD_EXACERBATION", active_states(a["copd"]))          # J44.1(악화 동반) 과거 기록 ≠ 현재 악화 상태


class T02SymptomsOnly(unittest.TestCase):
    def test_symptoms_and_phenotype_do_not_make_copd(self):
        rows = [row(K, 1, "CC_DYSPNEA", 0, value_category="PRESENT"), row(K, 2, "CC_COUGH", 0, value_category="PRESENT")]
        pheno = ev("UNMAPPED:HP:0006510", "Disease", AssertionStatus.PRESENT, DiagnosisStatus.RELATED_SYMPTOM_ONLY, DiseaseState.NOT_STATED,
                   MappingStatus.UNMAPPED)
        cv, _kg, a, m3 = pipeline(case(K, rows), extra_r1=[pheno])
        self.assertNotIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertNotIn("MM:COPD_PRESENT", active_states(a["copd"]))
        self.assertFalse(m3.chronic.present)
        with self.assertRaises(Exception):     # 표현형을 EXACT 질병으로 올리는 것 자체를 계약이 거부
            ev("MM:COPD", "Disease", AssertionStatus.PRESENT, DiagnosisStatus.RELATED_SYMPTOM_ONLY, DiseaseState.NOT_STATED)

    def test_02a_style_related_hpo_is_not_changed_to_exact(self):
        from r1.contract_r1 import from_legacy
        from contract import ClinicalEvidence, PermittedUse, ValidationStatus
        ce = ClinicalEvidence("e1", "HP:0006510", "Disease", "COPD", "copd", AssertionStatus.PRESENT, TimeAvailability.AVAILABLE_AS_OF,
                              BASE, BASE, BASE, "doc1", "ED_NOTE", "hpo", MappingStatus.RELATED_MATCH, ValidationStatus.UNVALIDATED,
                              PermittedUse.ACTIVE_FOR_REASONING, {"patient_key": K})
        r = from_legacy(ce)
        self.assertEqual(r.mapping_status, MappingStatus.RELATED_MATCH)
        self.assertEqual(r.diagnosis_status, DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED)


class T03Suspected(unittest.TestCase):
    def test_suspected_is_not_record(self):
        sus = ev("MM:COPD", "Disease", AssertionStatus.UNCERTAIN, DiagnosisStatus.PHYSICIAN_SUSPECTED, DiseaseState.NOT_STATED)
        _cv, _kg, a, m3 = pipeline(case(K), extra_r1=[sus])
        self.assertNotIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertFalse(m3.chronic.present)


class T04PastOnly(unittest.TestCase):
    def test_past_only_record_kept_as_record_not_current_exacerbation(self):
        r = dx(K, "J441", days_before=900, disease_state=DiseaseState.PAST_ONLY)
        cv, _kg, a, _m3 = pipeline(case(K, records=[r]))
        e = [x for x in cv.evidences if x.concept_id == "MM:COPD"][0]
        self.assertEqual(e.disease_state, DiseaseState.PAST_ONLY)
        self.assertIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertNotIn("MM:COPD_EXACERBATION", active_states(a["copd"]))


class T05ExacerbationHypothesisOnly(unittest.TestCase):
    def test_hypothesis_without_record(self):
        cv, kg, a, m3 = pipeline(case(K), with_hypothesis=True)
        self.assertEqual([h.origin for h in kg.hypotheses], ["EXPERIMENTAL_ASSIGNED"])
        self.assertIn("MM:COPD_EXACERBATION", active_states(a["copd"]))      # 가설 상태만 활성(모듈 데이터 규칙)
        self.assertNotIn("MM:COPD_PRESENT", active_states(a["copd"]))
        self.assertNotIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertFalse(m3.chronic.present)
        self.assertIsNone(m3.chronic.exacerbation_origin)                     # 01B: 보유 근거 없으면 악화 출처도 없음
        self.assertFalse([e for e in cv.legacy if e.concept_id == "MM:COPD_EXACERBATION"])   # 가설은 환자 근거로 들어가지 않음


class T06WrongMapping(unittest.TestCase):
    def test_claimed_mapping_conflicting_with_table_rejected(self):
        bad = dx(K, "J45909", claimed_concept="MM:COPD")                     # 천식 코드를 COPD 로 주장
        p = project_record(bad, K, BASE, table())
        self.assertEqual(p.status, "REJECTED_MAPPING_CONFLICT")
        self.assertIsNone(p.evidence)
        cv, _kg, a, _m3 = pipeline(case(K, records=[bad]))
        self.assertNotIn("DIAGNOSIS_RECORD", roles(a["copd"]))

    def test_contract_rejects_record_with_non_exact_mapping(self):
        with self.assertRaises(Exception):
            ev("MM:COPD", "Disease", AssertionStatus.HISTORICAL, DiagnosisStatus.DIAGNOSIS_RECORDED, DiseaseState.ACTIVITY_UNKNOWN,
               MappingStatus.RELATED_MATCH)


class T07MappingUnverifiable(unittest.TestCase):
    def test_icd9_496_preserved_not_projected(self):
        cv, kg, a, m3 = pipeline(case(K, records=[dx(K, "496", "ICD9CM")]))
        self.assertEqual(cv.copd_projection, [("PRESERVED_UNVERIFIED", "UNVERIFIED")])
        e = cv.evidences[0]
        self.assertEqual(e.diagnosis_status, DiagnosisStatus.EXACT_MAPPING_UNCONFIRMED)
        self.assertTrue(e.concept_id.startswith("UNMAPPED:ICD9CM:496"))
        self.assertIn(f"obs:{e.evidence_id}", kg.observations)                # 삭제하지 않고 보존
        self.assertFalse(kg.observations[f"obs:{e.evidence_id}"].usable)
        self.assertNotIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertFalse(m3.chronic.present)

    def test_sensitivity_variant_is_labeled_researcher_defined(self):
        cv, _kg, a, _m3 = pipeline(case(K, records=[dx(K, "496", "ICD9CM")]), variant="COHORT_DEFINITION")
        self.assertEqual(cv.copd_projection, [("PROJECTED_RESEARCHER_DEFINED", "RESEARCHER_DEFINED")])
        e = [x for x in cv.evidences if x.concept_id == "MM:COPD"][0]
        self.assertEqual(e.provenance["mapping_link"], "RESEARCHER_DEFINED")
        self.assertIn("DIAGNOSIS_RECORD", roles(a["copd"]))

    def test_table_facts(self):
        t = table()
        self.assertEqual(t.lookup("ICD10CM", "J449").link, "EXACT_SAME_CONCEPT")
        self.assertEqual(t.lookup("ICD10CM", "J440").link, "SUBTYPE_LOCAL_ISA")
        for code, sysn in (("J448", "ICD10CM"), ("J4489", "ICD10CM"), ("496", "ICD9CM"), ("49121", "ICD9CM"), ("49120", "ICD9CM")):
            self.assertEqual(t.lookup(sysn, code).link, "UNVERIFIED", code)
        self.assertEqual(t.doc["mondo"]["local_source"], "NOT_AVAILABLE_LOCALLY")


class T08AfterDecisionTime(unittest.TestCase):
    def test_record_after_T_excluded(self):
        late = dx(K, "J449", days_before=-1)                                   # 판단 시점 다음 날 기록
        cv, kg, a, m3 = pipeline(case(K, records=[late]))
        self.assertEqual(cv.copd_projection[0][0], "EXCLUDED_AFTER_AS_OF")
        self.assertTrue(any(w == "NOT_AVAILABLE_AS_OF" for _e, w, _o in kg.excluded))
        self.assertNotIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertFalse(m3.chronic.present)


class T09OtherPatient(unittest.TestCase):
    def test_other_patient_record_blocked(self):
        with self.assertRaises(PatientMixError):
            case(K, records=[dx("other_patient", "J449")])
        with self.assertRaises(PatientMixError):
            project_record(dx("other_patient", "J449"), K, BASE, table())
        with self.assertRaises(PatientMixError):
            pipeline(case(K), extra_r1=[ev("MM:CC_DYSPNEA", "Symptom", AssertionStatus.PRESENT, key="other_patient")])


class T10SameHumanOtherVisit(unittest.TestCase):
    def test_prior_visit_diagnosis_is_history_but_prior_visit_result_not_current(self):
        rec = dx(K, "J449", enc="prior_ed_3")
        lab = ev("MM:DDIMER_RESULT_POSITIVE", "TestResult", AssertionStatus.PRESENT, enc="prior_ed_3", temporality="CURRENT")
        cv, _kg, a, _m3 = pipeline(case(K, records=[rec]), extra_r1=[lab])
        self.assertEqual(cv.blocked_other_encounter, 1)
        self.assertIn("DIAGNOSIS_RECORD", roles(a["copd"]))
        self.assertFalse([e for e in cv.legacy if e.concept_id == "MM:DDIMER_RESULT_POSITIVE"])


if __name__ == "__main__":
    unittest.main()

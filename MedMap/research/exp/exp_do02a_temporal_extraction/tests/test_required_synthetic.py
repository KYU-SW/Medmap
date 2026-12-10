"""사양 '필수 합성 테스트' 27종. 합성 문장만 사용. 각 테스트 docstring = 기대 동작."""
from _base import AFTER, ARRIVAL, BEFORE, T1, extract, keys, only, syn_doc  # noqa: I001  (가드 먼저)

import unittest
from datetime import timedelta

import evidence_adapter as A
import extractor as X
import time_policy as TP


class A_ChestPain(unittest.TestCase):
    def test_01_general_chest_pain(self):
        """일반 흉통 → HP:0100749 EXACT, PRESENT. 흉막성(HP:0033771)으로 승격하지 않는다."""
        e = only(extract("Patient reports chest pain."), "CHEST_PAIN")
        self.assertEqual((e.concept_id, e.mapping_status.value, e.assertion_status.value),
                         ("HP:0100749", "EXACT_MATCH", "PRESENT"))
        self.assertNotIn("candidate_narrower_concept", e.provenance["attributes"])
        self.assertNotIn("PLEURITIC_CHEST_PAIN", keys(extract("Patient reports chest pain.")))

    def test_02_pleuritic_chest_pain(self):
        """'pleuritic chest pain' 명시 → HP:0033771 EXACT, PRESENT(일반 흉통 개념이 따로 생기지 않음)."""
        evs = extract("She has pleuritic chest pain.")
        e = only(evs, "PLEURITIC_CHEST_PAIN")
        self.assertEqual((e.concept_id, e.assertion_status.value), ("HP:0033771", "PRESENT"))
        self.assertNotIn("CHEST_PAIN", keys(evs))

    def test_03_chest_pain_worse_on_deep_inspiration(self):
        """깊은 흡기 시 악화 흉통 → 개념은 일반 흉통(HP:0100749) 유지, 속성 aggravation=DEEP_INSPIRATION,
        흉막성은 RELATED_MATCH 후보로만(전문가 검토 필요). 어댑터 출력 노드도 HP:0100749."""
        e = only(extract("Chest pain worse with deep inspiration."), "CHEST_PAIN")
        at = e.provenance["attributes"]
        self.assertEqual(e.concept_id, "HP:0100749")
        self.assertEqual(at["aggravation"], "DEEP_INSPIRATION")
        self.assertEqual((at["candidate_narrower_concept"], at["candidate_mapping"]), ("HP:0033771", "RELATED_MATCH"))
        pr, _ = A.to_patient_record([e], "SYN-P1", T1)
        self.assertEqual([r.node_id for r in pr.all_records()], ["HP:0100749"])

    def test_04_pleuritic_explicitly_negated(self):
        """'denies pleuritic chest pain' → HP:0033771 ABSENT(명시적 부정). 일반 흉통 PRESENT 를 만들지 않음."""
        evs = extract("He denies pleuritic chest pain.")
        self.assertEqual(only(evs, "PLEURITIC_CHEST_PAIN").assertion_status.value, "ABSENT")
        self.assertNotIn("CHEST_PAIN", keys(evs))


class C_Hemoptysis(unittest.TestCase):
    def test_05_current_hemoptysis(self):
        """현재 객혈('coughing up blood since this morning') → HP:0002105 PRESENT, CURRENT, PATIENT."""
        e = only(extract("Coughing up blood since this morning."), "HEMOPTYSIS")
        self.assertEqual((e.concept_id, e.assertion_status.value, e.temporality, e.experiencer),
                         ("HP:0002105", "PRESENT", "CURRENT", "PATIENT"))

    def test_06_hemoptysis_negated(self):
        """'Denies hemoptysis' → ABSENT. 나열 속 부정('denies fever, cough, or hemoptysis')도 ABSENT."""
        self.assertEqual(only(extract("Denies hemoptysis."), "HEMOPTYSIS").assertion_status.value, "ABSENT")
        self.assertEqual(only(extract("Denies fever, chills, cough, or hemoptysis."), "HEMOPTYSIS").assertion_status.value,
                         "ABSENT")

    def test_07_past_hemoptysis(self):
        """과거 객혈('history of hemoptysis in 2010') → HISTORICAL/PAST. 어댑터는 현재 노드로 넣지 않음."""
        e = only(extract("History of hemoptysis in 2010."), "HEMOPTYSIS")
        self.assertEqual((e.assertion_status.value, e.temporality), ("HISTORICAL", "PAST"))
        pr, rep = A.to_patient_record([e], "SYN-P1", T1)
        self.assertEqual(pr.all_records(), [])
        self.assertIn("HISTORICAL_NOT_CURRENT_NODE", rep.reasons())

    def test_08_hemoptysis_uncertain(self):
        """'possible hemoptysis' → UNCERTAIN(양성·음성 아님)."""
        self.assertEqual(only(extract("Possible hemoptysis."), "HEMOPTYSIS").assertion_status.value, "UNCERTAIN")

    def test_09_family_member_hemoptysis(self):
        """'Her mother had hemoptysis' → NOT_PATIENT, experiencer=FAMILY, 사용 수준 REFERENCE_ONLY 이하."""
        e = only(extract("Her mother had hemoptysis."), "HEMOPTYSIS")
        self.assertEqual((e.assertion_status.value, e.experiencer), ("NOT_PATIENT", "FAMILY"))
        self.assertIn(e.permitted_use.value, ("REFERENCE_ONLY", "PROHIBITED_FOR_REASONING"))

    def test_10_hematemesis_vs_hemoptysis(self):
        """토혈('vomiting blood')은 HP:0002248 로, 객혈로 매핑하지 않는다. 같은 문장의 'no hemoptysis' 는 ABSENT.
        '피를 뱉음'(spitting blood)은 출처 불명 → UNMAPPED(객혈 아님). 교육 문구('if you cough up blood')는 CONDITIONAL."""
        evs = extract("Vomiting blood, no hemoptysis.")
        self.assertEqual(only(evs, "HEMATEMESIS").concept_id, "HP:0002248")
        self.assertEqual(only(evs, "HEMOPTYSIS").assertion_status.value, "ABSENT")
        e = only(extract("He was spitting blood."), "BLOOD_FROM_MOUTH_AMBIGUOUS")
        self.assertTrue(e.concept_id.startswith("UNMAPPED:"))
        self.assertEqual(e.mapping_status.value, "UNMAPPED")
        c = only(extract("Return to the ED if you cough up blood."), "HEMOPTYSIS")
        self.assertEqual(c.assertion_status.value, "CONDITIONAL")


class D_Leg(unittest.TestCase):
    def test_11_leg_edema_laterality(self):
        """좌측/우측/양측/방향 없는 하지 부종 → laterality LEFT/RIGHT/BILATERAL/UNSPECIFIED.
        방향 없는 일반 부종을 일측으로 바꾸지 않는다. 부위 없는 'edema' 는 Peripheral edema(BROAD), 하지 부종 아님."""
        cases = {"Left leg swelling.": "LEFT", "Right calf swelling.": "RIGHT",
                 "Bilateral lower extremity edema.": "BILATERAL", "Leg swelling noted.": "UNSPECIFIED",
                 "LLE edema.": "LEFT"}
        for text, lat in cases.items():
            e = only(extract(text), "LOWER_LIMB_EDEMA")
            self.assertEqual((e.concept_id, e.laterality), ("HP:0010741", lat), text)
        g = only(extract("Mild edema."), "PERIPHERAL_EDEMA")
        self.assertEqual((g.concept_id, g.mapping_status.value, g.laterality), ("HP:0012398", "BROAD_MATCH", "UNSPECIFIED"))
        self.assertEqual(keys(extract("Pulmonary edema on imaging.")), [])


class F_Malignancy(unittest.TestCase):
    def test_12_malignancy_history(self):
        """'history of breast cancer s/p mastectomy 2015' → HISTORICAL, cancer_status=TREATMENT_COMPLETED,
        Neoplasm(HP:0002664) BROAD_MATCH. 어댑터: 현재 노드 아님."""
        e = only(extract("History of breast cancer s/p mastectomy 2015."), "MALIGNANCY")
        self.assertEqual((e.assertion_status.value, e.provenance["attributes"]["cancer_status"], e.mapping_status.value),
                         ("HISTORICAL", "TREATMENT_COMPLETED", "BROAD_MATCH"))

    def test_13_active_malignancy(self):
        """'metastatic lung cancer on chemotherapy' → PRESENT/CURRENT, cancer_status=METASTATIC. 어댑터는 BROAD 를
        허용할 때만 POSITIVE(기본 EXACT 만 → 제외)."""
        e = only(extract("Metastatic lung cancer on chemotherapy."), "MALIGNANCY")
        self.assertEqual((e.assertion_status.value, e.temporality, e.provenance["attributes"]["cancer_status"]),
                         ("PRESENT", "CURRENT", "METASTATIC"))
        pr, rep = A.to_patient_record([e], "SYN-P1", T1)
        self.assertEqual(pr.all_records(), [])
        pr2, _ = A.to_patient_record([e], "SYN-P1", T1, allowed_mappings=("EXACT_MATCH", "BROAD_MATCH"))
        self.assertEqual([r.status.value for r in pr2.all_records()], ["POSITIVE"])

    def test_14_malignancy_status_unknown(self):
        """'Lung cancer.'(상태 단서 없음) → PRESENT 이지만 temporality UNKNOWN, cancer_status UNKNOWN,
        extraction_uncertainty=CANCER_ACTIVITY_UNKNOWN. 어댑터(BROAD 허용 시)는 UNCERTAIN — 활성으로 판단하지 않음."""
        e = only(extract("PMH notable for lung cancer."), "MALIGNANCY")
        self.assertEqual(e.provenance["attributes"]["cancer_status"], "UNKNOWN")
        self.assertEqual(e.extraction_uncertainty, "CANCER_ACTIVITY_UNKNOWN")
        pr, _ = A.to_patient_record([e], "SYN-P1", T1, allowed_mappings=("EXACT_MATCH", "BROAD_MATCH"))
        self.assertEqual([r.status.value for r in pr.all_records()], ["UNCERTAIN"])


class E_Pretest(unittest.TestCase):
    def test_15_documented_wells(self):
        """'Wells score 4.5 for PE' → WELLS_SCORE PRESENT, documented_value='4.5', variant=PE, UNMAPPED,
        REFERENCE_ONLY. 점수를 계산하지 않고 적힌 값만."""
        e = only(extract("Wells score 4.5 for PE."), "WELLS_SCORE")
        at = e.provenance["attributes"]
        self.assertEqual((e.assertion_status.value, at["documented_value"], at["score_variant"]), ("PRESENT", "4.5", "PE"))
        self.assertEqual(e.mapping_status.value, "UNMAPPED")
        self.assertEqual(e.permitted_use.value, "REFERENCE_ONLY")

    def test_16_wells_not_documented(self):
        """Wells 미기록 문서 → 언급 근거 없음. emit_not_mentioned=True 면 NOT_MENTIONED(ABSENT 아님)로만 표시."""
        evs = extract("Dyspnea and tachycardia.", emit_not_mentioned=True)
        w = only(evs, "WELLS_SCORE")
        self.assertEqual(w.assertion_status.value, "NOT_MENTIONED")
        self.assertIsNone(w.source_span)
        self.assertNotIn("WELLS_SCORE", keys(extract("Dyspnea and tachycardia.")))

    def test_17_pretest_probability_unknown(self):
        """'pretest probability unclear' → NOT_EVALUABLE(값 없음). 범주를 만들어 내지 않음."""
        e = only(extract("Pretest probability unclear."), "PRETEST_PROBABILITY")
        self.assertEqual(e.assertion_status.value, "NOT_EVALUABLE")
        self.assertIsNone(e.provenance["attributes"]["documented_value"])


class Time(unittest.TestCase):
    def test_18_document_written_after_T1(self):
        """T1 이후에 작성·저장된 문서의 소견 → NOT_AVAILABLE_AS_OF, PROHIBITED. 어댑터 제외."""
        e = only(extract("Patient reports dyspnea.", syn_doc(available_at=AFTER)), "DYSPNEA")
        self.assertEqual((e.time_availability.value, e.permitted_use.value), ("NOT_AVAILABLE_AS_OF", "PROHIBITED_FOR_REASONING"))
        pr, rep = A.to_patient_record([e], "SYN-P1", T1)
        self.assertEqual(pr.all_records(), [])

    def test_19_observed_before_T1_stored_after(self):
        """판독문: 검사 시행(charttime) < T1 < 저장(storetime) → NOT_AVAILABLE_AS_OF + OBSERVED_BEFORE_T_STORED_AFTER_T.
        관측 시각이 T 이전이어도 이용 가능 시각은 storetime."""
        doc = TP.DocumentMeta("SYN-RAD-1", "RADIOLOGY_REPORT", "SYN-P1", charted_at=BEFORE, performed_at=BEFORE,
                              stored_at=AFTER, is_synthetic=True)
        e = only(extract("FINDINGS: Small left pleural effusion. Left leg swelling.", doc), "LOWER_LIMB_EDEMA")
        self.assertEqual(e.time_availability.value, "NOT_AVAILABLE_AS_OF")
        self.assertIn("OBSERVED_BEFORE_T_STORED_AFTER_T", e.provenance["time_reasons"])
        self.assertEqual(e.observed_at, BEFORE)

    def test_20_time_unverifiable(self):
        """이용 가능 시각을 알 수 없음(charttime 만 있음 / 연도만 있음) → TIME_UNCERTAIN. 양성으로 쓰지 않음."""
        d1 = TP.DocumentMeta("SYN-X", "SYNTHETIC", "SYN-P1", charted_at=BEFORE, is_synthetic=True)
        e1 = only(extract("Chest pain.", d1), "CHEST_PAIN")
        self.assertEqual(e1.time_availability.value, "TIME_UNCERTAIN")
        self.assertIn("CHARTTIME_ONLY_NOT_AVAILABILITY", e1.provenance["time_reasons"])
        d2 = TP.DocumentMeta("SYN-ER", "ER_REASON_NOTE", "SYN-P1", time_precision="YEAR_ONLY", is_synthetic=True)
        self.assertEqual(only(extract("Chest pain.", d2), "CHEST_PAIN").time_availability.value, "TIME_UNCERTAIN")
        pr, rep = A.to_patient_record([e1], "SYN-P1", T1)
        self.assertEqual(pr.all_records(), [])
        self.assertIn("TIME_TIME_UNCERTAIN", rep.reasons())

    def test_21_discharge_summary_retrospective(self):
        """퇴원 요약(같은 방문, T 이후 저장)의 HPI 속 과거 증상 서술 → RETROSPECTIVE_ONLY(입력 금지),
        Hospital Course·진단 섹션 → NOT_AVAILABLE_AS_OF. 원 근거는 삭제되지 않고 보존."""
        doc = TP.DocumentMeta("SYN-DS-1", "DISCHARGE_SUMMARY", "SYN-P1", charted_at=AFTER, stored_at=AFTER + timedelta(days=3),
                              same_encounter_as_decision=True, is_synthetic=True)
        text = ("History of Present Illness:\nPatient had hemoptysis for 2 days before arrival.\n"
                "Brief Hospital Course:\nDyspnea improved.\n")
        evs = extract(text, doc)
        self.assertEqual(only(evs, "HEMOPTYSIS").time_availability.value, "RETROSPECTIVE_ONLY")
        self.assertEqual(only(evs, "DYSPNEA").time_availability.value, "NOT_AVAILABLE_AS_OF")
        pr, _ = A.to_patient_record(evs, "SYN-P1", T1)
        self.assertEqual(pr.all_records(), [])

    def test_22_ctpa_result_leak(self):
        """색인 CTPA 판독문(reference_role=INDEX_CTPA)의 'acute pulmonary embolism' → NOT_AVAILABLE_AS_OF,
        PROHIBITED. 저장 시각이 T 이전으로 잘못 들어와도 마찬가지. 결과 개념(PE)은 어떤 문서에서든 PROHIBITED."""
        doc = TP.DocumentMeta("SYN-CTPA", "RADIOLOGY_REPORT", "SYN-P1", charted_at=BEFORE, stored_at=BEFORE,
                              reference_role="INDEX_CTPA", is_synthetic=True)
        evs = extract("IMPRESSION: Acute pulmonary embolism in the right lower lobe.", doc)
        e = only(evs, "PULMONARY_EMBOLISM")
        self.assertEqual((e.time_availability.value, e.permitted_use.value), ("NOT_AVAILABLE_AS_OF", "PROHIBITED_FOR_REASONING"))
        self.assertIn("REFERENCE_STANDARD_NEVER_INPUT", e.provenance["time_reasons"])
        other = only(extract("Concern for PE."), "PULMONARY_EMBOLISM")
        self.assertEqual(other.permitted_use.value, "PROHIBITED_FOR_REASONING")
        self.assertIn("TARGET_OUTCOME_CONCEPT", other.provenance["permitted_use_reasons"])

    def test_23_radiology_indication_section(self):
        """판독문 의뢰 사유(INDICATION) 섹션 속 증상은 의뢰 의사의 의심 기록 → REFERENCE_ONLY(판정 입력 아님).
        색인 CTPA 의 의뢰 사유는 NOT_AVAILABLE_AS_OF + PROHIBITED(사양: 의뢰 사유가 적혀 있어도 T1 입력 금지)."""
        prior = TP.DocumentMeta("SYN-CXR", "RADIOLOGY_REPORT", "SYN-P1", charted_at=ARRIVAL, stored_at=ARRIVAL + timedelta(minutes=30),
                                is_synthetic=True)
        e = only(extract("INDICATION: Hemoptysis and dyspnea, eval.\nFINDINGS: Clear lungs.", prior), "HEMOPTYSIS")
        self.assertEqual(e.time_availability.value, "AVAILABLE_AS_OF")
        self.assertEqual(e.permitted_use.value, "REFERENCE_ONLY")
        self.assertIn("INDICATION_SECTION_ORDERING_SUSPICION", e.provenance["time_reasons"])
        ctpa = TP.DocumentMeta("SYN-CTPA2", "RADIOLOGY_REPORT", "SYN-P1", charted_at=BEFORE, stored_at=AFTER,
                               reference_role="INDEX_CTPA", is_synthetic=True)
        e2 = only(extract("INDICATION: Pleuritic chest pain, r/o PE.", ctpa), "PLEURITIC_CHEST_PAIN")
        self.assertEqual((e2.time_availability.value, e2.permitted_use.value), ("NOT_AVAILABLE_AS_OF", "PROHIBITED_FOR_REASONING"))


class Robustness(unittest.TestCase):
    def _docs(self):
        return [(syn_doc("SYN-D1", available_at=BEFORE), "Left leg swelling."),
                (syn_doc("SYN-D2", available_at=BEFORE - timedelta(minutes=20)), "Swelling of the left leg."),
                (syn_doc("SYN-D3", available_at=BEFORE), "Denies hemoptysis.")]

    def test_24_repeated_same_finding(self):
        """두 문서의 같은 소견(좌측 하지 부종) → 각 원본 근거 보존(2건), 같은 repeat_group·repeat_count=2 표시,
        어댑터는 노드당 1개 기록(독립 근거 수 증가 금지), source_id = 반복 묶음 ID."""
        evs = X.extract_many(self._docs(), T1)
        leg = [e for e in evs if e.provenance["concept_key"] == "LOWER_LIMB_EDEMA"]
        self.assertEqual(len(leg), 2)
        self.assertEqual(len({e.provenance["repeat_group"] for e in leg}), 1)
        self.assertEqual({e.provenance["repeat_count"] for e in leg}, {2})
        pr, rep = A.to_patient_record(evs, "SYN-P1", T1)
        recs = [r for r in pr.all_records() if r.node_id == "HP:0010741"]
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].source_id, leg[0].provenance["repeat_group"])
        self.assertEqual(len(rep.collapsed["HP:0010741"]), 2)

    def test_25_contradictory_records(self):
        """한 문서 '객혈 있음', 다른 문서 '객혈 부정' → 둘 다 보존, repeat_conflict=True, 어댑터 UNCERTAIN(덮어쓰기 금지)."""
        evs = X.extract_many([(syn_doc("SYN-C1"), "Hemoptysis today."), (syn_doc("SYN-C2"), "Denies hemoptysis.")], T1)
        h = [e for e in evs if e.provenance["concept_key"] == "HEMOPTYSIS"]
        self.assertEqual(sorted(e.assertion_status.value for e in h), ["ABSENT", "PRESENT"])
        self.assertTrue(all(e.provenance["repeat_conflict"] for e in h))
        pr, rep = A.to_patient_record(evs, "SYN-P1", T1)
        self.assertEqual([r.status.value for r in pr.all_records()], ["UNCERTAIN"])
        self.assertIn("HP:0002105", rep.conflicts)

    def test_26_input_order_changed(self):
        """문서 입력 순서를 바꿔도 출력(근거 ID·순서·속성)과 어댑터 결과가 같다."""
        a = X.extract_many(self._docs(), T1)
        b = X.extract_many(list(reversed(self._docs())), T1)
        self.assertEqual(a, b)
        ra = [(r.node_id, r.status, r.source_id) for r in A.to_patient_record(a, "SYN-P1", T1)[0].all_records()]
        rb = [(r.node_id, r.status, r.source_id) for r in A.to_patient_record(b, "SYN-P1", T1)[0].all_records()]
        self.assertEqual(ra, rb)

    def test_27_same_input_repeated(self):
        """같은 입력을 두 번 처리 → 완전히 같은 결과(결정론적 evidence_id 포함)."""
        self.assertEqual(X.extract_many(self._docs(), T1), X.extract_many(self._docs(), T1))
        self.assertEqual(extract("Chest pain, left leg swelling."), extract("Chest pain, left leg swelling."))


if __name__ == "__main__":
    unittest.main()

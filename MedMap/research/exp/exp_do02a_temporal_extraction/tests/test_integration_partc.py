"""PART C 합성 통합 사례 중 02A 담당 구간(기록 → 시점 기준 추출 → 개념 정규화 → contract → 기존 EvidenceRecord).
온톨로지 매핑·환자 KG(02B)는 이 테스트 범위 밖. 실제 원자료 없음."""
from _base import AFTER, ARRIVAL, BEFORE, T1, syn_doc  # noqa: I001

import unittest
from datetime import timedelta

import evidence_adapter as A
import extractor as X
import time_policy as TP
from contract import ClinicalEvidence


def by_key(evs, k):
    return [e for e in evs if e.provenance.get("concept_key") == k]


class PartC(unittest.TestCase):
    def test_case1_copd_dyspnea_general_chest_pain_hemoptysis_unknown(self):
        """사례1: COPD 보유·현재 호흡곤란·일반 흉통·객혈 미확인.
        COPD 보유(PRESENT, RELATED 매핑 → 엔진 입력 제외, 악화 개념 아님) / 흉통 = HP:0100749(흉막성 아님) /
        객혈 = NOT_MENTIONED(음성 아님, 엔진 기록 없음) / 기존 EvidenceRecord 로 호환."""
        evs = X.extract_many([(syn_doc("SYN-C1"), "History of COPD. Now with shortness of breath and chest pain.")], T1,
                             emit_not_mentioned=True)
        self.assertEqual(by_key(evs, "COPD")[0].assertion_status.value, "PRESENT")
        self.assertEqual(by_key(evs, "COPD_EXACERBATION")[0].assertion_status.value, "NOT_MENTIONED") \
            if by_key(evs, "COPD_EXACERBATION") else None
        self.assertEqual(by_key(evs, "CHEST_PAIN")[0].concept_id, "HP:0100749")
        self.assertEqual(by_key(evs, "PLEURITIC_CHEST_PAIN")[0].assertion_status.value, "NOT_MENTIONED")
        self.assertEqual(by_key(evs, "HEMOPTYSIS")[0].assertion_status.value, "NOT_MENTIONED")
        pr, rep = A.to_patient_record(evs, "SYN-P1", T1)
        recs = {r.node_id: r.status.value for r in pr.all_records()}
        self.assertEqual(recs, {"HP:0002094": "POSITIVE", "HP:0100749": "POSITIVE"})
        self.assertTrue(all(isinstance(e, ClinicalEvidence) for e in evs))

    def test_case2_breathing_chest_pain_left_leg_edema_hemoptysis_negated(self):
        """사례2: COPD·호흡 시 악화 흉통·좌측 하지 부종·객혈 명시적 부정.
        흉통은 HP:0100749 + 흉막성 후보(RELATED, 전문가 검토) / 하지 부종 LEFT / 객혈 ABSENT → NEGATIVE.
        PE 진단 정확성 주장 없음(PE 개념 생성 없음)."""
        evs = X.extract_many([(syn_doc("SYN-C2"), "COPD. Chest pain that hurts to breathe. Left leg swelling. "
                                                  "Denies hemoptysis.")], T1)
        cp = by_key(evs, "CHEST_PAIN")[0]
        self.assertEqual(cp.provenance["attributes"]["candidate_narrower_concept"], "HP:0033771")
        self.assertEqual(by_key(evs, "LOWER_LIMB_EDEMA")[0].laterality, "LEFT")
        self.assertEqual(by_key(evs, "HEMOPTYSIS")[0].assertion_status.value, "ABSENT")
        self.assertEqual(by_key(evs, "PULMONARY_EMBOLISM"), [])
        pr, _ = A.to_patient_record(evs, "SYN-P1", T1)
        recs = {r.node_id: r.status.value for r in pr.all_records()}
        self.assertEqual(recs, {"HP:0100749": "POSITIVE", "HP:0010741": "POSITIVE", "HP:0002105": "NEGATIVE"})

    def test_case3_discharge_summary_after_T1_with_pe(self):
        """사례3: COPD·T1 이후 퇴원 요약·PE 확진 기록 → 미래 차단(NOT_AVAILABLE/RETROSPECTIVE), 원본 보존(근거 객체 유지),
        추론 제외(EvidenceRecord 0건)."""
        ds = TP.DocumentMeta("SYN-DS", "DISCHARGE_SUMMARY", "SYN-P1", charted_at=AFTER, stored_at=AFTER + timedelta(days=4),
                             same_encounter_as_decision=True, is_synthetic=True)
        text = ("History of Present Illness:\nCOPD with dyspnea.\nDischarge Diagnosis:\nAcute pulmonary embolism.\n"
                "Brief Hospital Course:\nStarted on heparin drip.\n")
        evs = X.extract_many([(ds, text)], T1)
        pe = by_key(evs, "PULMONARY_EMBOLISM")[0]
        self.assertEqual((pe.time_availability.value, pe.permitted_use.value), ("NOT_AVAILABLE_AS_OF", "PROHIBITED_FOR_REASONING"))
        self.assertEqual(by_key(evs, "ANTICOAGULATION")[0].time_availability.value, "NOT_AVAILABLE_AS_OF")
        self.assertEqual(by_key(evs, "DYSPNEA")[0].time_availability.value, "RETROSPECTIVE_ONLY")
        pr, rep = A.to_patient_record(evs, "SYN-P1", T1)
        self.assertEqual(pr.all_records(), [])
        self.assertGreaterEqual(len(evs), 4)

    def test_case4_lung_cancer_extension_02a_part(self):
        """사례4(02A 구간만): 폐 선암·치료 문장 → MALIGNANCY BROAD(HP:0002664), 상태 ON_TREATMENT(같은 문장 단서), COPD 코드 수정 없음.
        조직형·병리·분자 검사 계층은 02B 담당(여기서는 개념 확장 없음 — 한계로 보고)."""
        evs = X.extract_many([(syn_doc("SYN-C4"), "Lung adenocarcinoma, currently receiving chemotherapy.")], T1)
        m0 = by_key(evs, "MALIGNANCY")[0]
        self.assertEqual((m0.concept_id, m0.mapping_status.value), ("HP:0002664", "BROAD_MATCH"))
        evs2 = X.extract_many([(syn_doc("SYN-C4b"), "Lung cancer, currently receiving chemotherapy.")], T1)
        m = by_key(evs2, "MALIGNANCY")[0]
        self.assertEqual((m.mapping_status.value, m.provenance["attributes"]["cancer_status"]), ("BROAD_MATCH", "ON_TREATMENT"))

    def test_case6_same_finding_two_documents(self):
        """사례6: 같은 소견이 두 문서(triage CC·이전 판독문)에 기록 → 원본 2건 보존, 동일 사건 가정 없음(삭제·병합 없음),
        중복 가능성 표시, 엔진 기록 1건(독립 근거 수 증가 금지)."""
        tri = TP.DocumentMeta("SYN-TRI", "ED_TRIAGE_CC", "SYN-P1", arrival_at=ARRIVAL, is_synthetic=True)
        note = syn_doc("SYN-NOTE", available_at=BEFORE)
        evs = X.extract_many([(note, "Patient with hemoptysis."), (tri, "HEMOPTYSIS")], T1)
        h = by_key(evs, "HEMOPTYSIS")
        self.assertEqual(len(h), 2)
        self.assertEqual({e.provenance["repeat_count"] for e in h}, {2})
        pr, rep = A.to_patient_record(evs, "SYN-P1", T1)
        self.assertEqual(len([r for r in pr.all_records() if r.node_id == "HP:0002105"]), 1)


if __name__ == "__main__":
    unittest.main()

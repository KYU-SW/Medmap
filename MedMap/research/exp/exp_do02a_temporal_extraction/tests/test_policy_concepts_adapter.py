"""시간 정책·개념 사전·어댑터·연구 계산 단위 테스트(합성)."""
from _base import AFTER, ARRIVAL, BEFORE, T1, UTC, extract, only, syn_doc  # noqa: I001

import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import concepts as C
import evidence_adapter as A
import extractor as X
import pretest_research as PR
import time_policy as TP
from contract import ClinicalEvidence

HPO = Path.home() / "medmap/data/hpo/hp.obo"


class Concepts(unittest.TestCase):
    def test_dictionary_valid(self):
        """사전 자체 검사 오류 0(미확인 HPO ID 없음, UNMAPPED 정합)."""
        self.assertEqual(C.validate_dictionary(), [])

    @unittest.skipUnless(HPO.exists(), "local hp.obo not present")
    def test_hpo_ids_exist_with_names(self):
        """HPO_VERIFIED 의 모든 id·name 이 로컬 hp.obo(2026-09-01)와 정확히 일치(공개 온톨로지 파일만 읽음)."""
        txt = HPO.read_text(encoding="utf-8")
        self.assertIn(f"data-version: {C.HPO_VERSION}", txt[:500])
        for hid, name in C.HPO_VERIFIED.items():
            self.assertRegex(txt, re.compile(rf"^id: {re.escape(hid)}\nname: {re.escape(name)}$", re.M), hid)

    def test_unknown_concept_is_unmapped_not_dropped(self):
        """HPO 가 없는 개념(DVT 의심 징후)은 삭제하지 않고 UNMAPPED:<key> 로 남는다."""
        e = only(extract("Positive calf tenderness on the left."), "DVT_EXAM_SIGN")
        self.assertEqual(e.concept_id, "UNMAPPED:dvt_exam_sign")
        self.assertEqual(e.laterality, "LEFT")

    def test_normalization_preserves_offsets(self):
        """정규화는 길이 보존 → source_span 으로 원문 표현을 그대로 되찾을 수 있다(유니코드 따옴표·대시 포함)."""
        text = "Pt’s “SHORTNESS OF BREATH” — started 2 days ago."
        e = only(extract(text), "DYSPNEA")
        s, t = e.source_span
        self.assertEqual(text[s:t], "SHORTNESS OF BREATH")
        self.assertEqual(e.provenance["attributes"].get("onset_time_text"), "2 days ago")

    def test_scope_break(self):
        """'denies X but reports Y' → X ABSENT, Y PRESENT(부정 범위는 절 경계에서 끝남)."""
        evs = extract("Denies chest pain but reports shortness of breath at rest.")
        self.assertEqual(only(evs, "CHEST_PAIN").assertion_status.value, "ABSENT")
        d = only(evs, "DYSPNEA")
        self.assertEqual((d.assertion_status.value, d.provenance["attributes"].get("exertion_context")), ("PRESENT", "REST"))

    def test_exertional_and_acute_dyspnea(self):
        """'acute onset dyspnea on exertion, worse than baseline' → Exertional dyspnea(HP:0002875),
        onset_pattern=ACUTE(HP:0011009 수식어), change=WORSENING. 급성이라고 PE 판단을 하지 않음(진단 개념 없음)."""
        evs = extract("Acute onset dyspnea on exertion, worse than baseline.")
        e = only(evs, "EXERTIONAL_DYSPNEA")
        self.assertEqual(e.provenance["attributes"]["onset_pattern_code"], "HP:0011009")
        self.assertEqual(e.provenance["attributes"]["change"], "WORSENING")
        self.assertNotIn("PULMONARY_EMBOLISM", [x.provenance["concept_key"] for x in evs])

    def test_history_cues(self):
        """과거 단서 단독('h/o', 'history of', 'prior')만으로 HISTORICAL. 'prior to arrival'·'over the past 3 days'는
        과거로 읽지 않는다(현재 증상)."""
        self.assertEqual(only(extract("H/o hemoptysis."), "HEMOPTYSIS").assertion_status.value, "HISTORICAL")
        self.assertEqual(only(extract("History of DVT."), "DVT").assertion_status.value, "HISTORICAL")
        self.assertEqual(only(extract("Prior PE on apixaban."), "PULMONARY_EMBOLISM").assertion_status.value, "HISTORICAL")
        self.assertEqual(only(extract("Chest pain prior to arrival."), "CHEST_PAIN").assertion_status.value, "PRESENT")
        self.assertEqual(only(extract("Over the past 3 days, dyspnea."), "DYSPNEA").assertion_status.value, "PRESENT")

    def test_prior_pe_history_is_not_prohibited_as_outcome(self):
        """과거 PE(HISTORICAL)는 결과 개념 금지에서 제외(위험요인 G). 현재 PE 언급은 PROHIBITED."""
        e = only(extract("History of PE."), "PULMONARY_EMBOLISM")
        self.assertNotEqual(e.permitted_use.value, "PROHIBITED_FOR_REASONING")

    def test_cancer_status_variants(self):
        """암 상태: 관해·치료 완료 → HISTORICAL, 활성·신규·재발·전이 → PRESENT. 'currently' 같은 일반 단어로 활성 판정하지 않음."""
        cases = {"History of breast cancer, currently no evidence of disease.": ("HISTORICAL", "REMISSION"),
                 "Active lung cancer.": ("PRESENT", "ACTIVE"), "Newly diagnosed lymphoma.": ("PRESENT", "ACTIVE"),
                 "Prostate cancer in remission.": ("HISTORICAL", "REMISSION"),
                 "Recurrent ovarian cancer.": ("PRESENT", "RECURRENT")}
        for t, exp in cases.items():
            e = only(extract(t), "MALIGNANCY")
            self.assertEqual((e.assertion_status.value, e.provenance["attributes"]["cancer_status"]), exp, t)

    def test_pe_exam_header_not_pe(self):
        """신체검사 머리말 'PE:' 는 폐색전 개념으로 잡지 않는다."""
        self.assertEqual([e.provenance["concept_key"] for e in extract("PE: lungs clear bilaterally.")], [])

    def test_copd_history_vs_exacerbation(self):
        """'history of COPD' → COPD 보유(PRESENT/CURRENT, 만성), 'COPD exacerbation' 은 별도 개념(UNMAPPED)."""
        c = only(extract("History of COPD."), "COPD")
        self.assertEqual((c.assertion_status.value, c.temporality), ("PRESENT", "CURRENT"))
        x = only(extract("Admitted for COPD exacerbation."), "COPD_EXACERBATION")
        self.assertTrue(x.concept_id.startswith("UNMAPPED:"))


class TimePolicy(unittest.TestCase):
    def test_triage_assumed_vs_strict(self):
        """triage 주호소: 기본 = 도착 시각 이용 가능(ASSUMED_AT_ARRIVAL 표시), strict = TIME_UNCERTAIN."""
        d = TP.DocumentMeta("SYN-TRI", "ED_TRIAGE_CC", "SYN-P1", arrival_at=ARRIVAL, is_synthetic=True)
        a = TP.assess(d, T1)
        self.assertEqual((a.availability, a.time_basis), ("AVAILABLE_AS_OF", "ASSUMED_AT_ARRIVAL"))
        self.assertEqual(TP.assess(d, T1, strict=True).availability, "TIME_UNCERTAIN")
        self.assertEqual(TP.assess(d, ARRIVAL - timedelta(minutes=1)).availability, "NOT_AVAILABLE_AS_OF")

    def test_storetime_before_charttime_inconsistent(self):
        """저장 < 작성(시각 역전) → TIME_UNCERTAIN(TIME_ORDER_INCONSISTENT)."""
        d = TP.DocumentMeta("SYN-R", "RADIOLOGY_REPORT", "SYN-P1", charted_at=BEFORE, stored_at=BEFORE - timedelta(hours=2),
                            is_synthetic=True)
        a = TP.assess(d, T1)
        self.assertEqual(a.availability, "TIME_UNCERTAIN")
        self.assertIn("TIME_ORDER_INCONSISTENT", a.reasons)

    def test_ed_diagnosis_code_never_available_same_stay(self):
        """같은 방문의 ED 진단 코드(퇴원 후 코딩) → NOT_AVAILABLE_AS_OF + PROHIBITED."""
        d = TP.DocumentMeta("SYN-DX", "ED_DIAGNOSIS_CODE", "SYN-P1", is_synthetic=True)
        a = TP.assess(d, T1)
        self.assertEqual((a.availability, a.permitted_use_cap), ("NOT_AVAILABLE_AS_OF", "PROHIBITED_FOR_REASONING"))

    def test_prior_admission_discharge_available(self):
        """이전 입원 퇴원 요약(T 이전 저장, 다른 방문) → AVAILABLE_AS_OF. 과거 악성종양 등 과거력 근거로 사용 가능."""
        d = TP.DocumentMeta("SYN-OLD", "DISCHARGE_SUMMARY", "SYN-P1", charted_at=ARRIVAL - timedelta(days=200),
                            stored_at=ARRIVAL - timedelta(days=199), same_encounter_as_decision=False, is_synthetic=True)
        e = only(extract("Past Medical History:\nBreast cancer s/p mastectomy 2015.", d), "MALIGNANCY")
        self.assertEqual((e.time_availability.value, e.assertion_status.value), ("AVAILABLE_AS_OF", "HISTORICAL"))

    def test_naive_time_rejected(self):
        """시간대 없는 시각은 거부(0·도착 시각 등으로 대체하지 않음)."""
        with self.assertRaises(TP.TimePolicyError):
            TP.DocumentMeta("x", "SYNTHETIC", "p", available_at=datetime(2150, 1, 1))
        with self.assertRaises(TP.TimePolicyError):
            TP.assess(syn_doc(), datetime(2150, 1, 1))


class Adapter(unittest.TestCase):
    def test_not_mentioned_creates_no_record(self):
        """NOT_MENTIONED 은 EvidenceRecord 를 만들지 않음(graph_engine 의 NOT_RECORDED — 음성 아님)."""
        evs = extract("Chest pain.", emit_not_mentioned=True)
        pr, rep = A.to_patient_record(evs, "SYN-P1", T1)
        self.assertEqual([r.node_id for r in pr.all_records()], ["HP:0100749"])
        self.assertTrue(rep.reasons().get("ASSERTION_NOT_MENTIONED", 0) + rep.reasons().get("UNMAPPED_CONCEPT", 0) > 0)
        self.assertNotIn("NEGATIVE", [r.status.value for r in pr.all_records()])

    def test_available_at_double_check(self):
        """time_availability 가 AVAILABLE 이라고 적혀 있어도 available_at > as_of 면 제외(이중 확인)."""
        e = only(extract("Chest pain."), "CHEST_PAIN")
        pr, rep = A.to_patient_record([e], "SYN-P1", BEFORE - timedelta(minutes=1))
        self.assertEqual(pr.all_records(), [])
        self.assertIn("AVAILABLE_AT_AFTER_AS_OF", rep.reasons())

    def test_other_patient_rejected(self):
        """다른 환자 근거는 섞이지 않는다."""
        e = only(extract("Chest pain.", syn_doc(patient="SYN-P2")), "CHEST_PAIN")
        pr, rep = A.to_patient_record([e], "SYN-P1", T1)
        self.assertEqual(rep.reasons(), {"OTHER_PATIENT": 1})

    def test_record_fields(self):
        """EvidenceRecord: node=HPO, recorded_at=available_at, value 에 좌우 보존."""
        e = only(extract("Left leg swelling."), "LOWER_LIMB_EDEMA")
        pr, _ = A.to_patient_record([e], "SYN-P1", T1)
        r = pr.all_records()[0]
        self.assertEqual((r.node_id, r.recorded_at), ("HP:0010741", BEFORE.timestamp()))
        self.assertIn("laterality=LEFT", r.value)


class Research(unittest.TestCase):
    def test_geneva_range_with_missing(self):
        """Geneva 연구 계산: 변수 하나라도 모름 → 점수 대신 범위, computable=False. 모두 알면 점수·범주(출처 표시)."""
        r = PR.revised_geneva_research({"hemoptysis": True, "active_malignancy": None}, heart_rate=None)
        self.assertFalse(r["computable"])
        self.assertIsNone(r["score"])
        self.assertEqual(r["range"][0], 2)
        full = {k: False for k in PR.GENEVA_BINARY}
        full.update(hemoptysis=True, unilateral_lower_limb_pain=True)
        r2 = PR.revised_geneva_research(full, heart_rate=100)
        self.assertEqual((r2["computable"], r2["score"], r2["category"]), (True, 10, "INTERMEDIATE"))
        self.assertEqual(r2["permitted_use"], "REFERENCE_ONLY")
        self.assertFalse(PR.wells_research()["computable"])


if __name__ == "__main__":
    unittest.main()

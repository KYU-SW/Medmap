"""BASE-08 기본 CDSS 통합 서비스 시나리오 시험(합성 — 실제 환자 아님). 실제 엔진 실행(가상 출력 없음).
실행: cd base08_cdss && ~/ai_env/bin/python -I -B -W ignore -m unittest discover -s tests -p test_service_b08.py"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import service_b08 as S  # noqa: E402

AS_OF = "2150-03-10T10:00:00+00:00"


def lab(test, v, unit, t, avail=None, ref=None, pid=None):
    d = {"test": test, "value": v, "unit": unit, "collected_at": t}
    if avail:
        d["available_at"] = avail
    if ref:
        d["ref"] = ref
    if pid:
        d["patient_id"] = pid
    return d


def req(labs=(), wd=("급성 신손상",), as_of=AS_OF, **kw):
    return {"patient_id": "p1", "as_of": as_of, "demographics": {"age": 70, "sex": "M"}, "labs": list(labs),
            "working_diagnoses": [{"label": w, "entered_at": "2150-03-10T09:00:00+00:00"} for w in wd], **kw}


def rv(o, label):
    return next(b for b in o["reviews"] if b["label"] == label)


from datetime import datetime, timedelta, timezone  # noqa: E402
_E = datetime(2150, 3, 10, 10, tzinfo=timezone.utc)
UO26 = [{"start": (_E - timedelta(hours=26 - i)).isoformat(), "end": (_E - timedelta(hours=25 - i)).isoformat(), "ml": 50} for i in range(26)]
AKI_LABS = [lab("SCR", 1.0, "mg/dL", "2150-03-09T04:00:00+00:00"), lab("SCR", 1.6, "mg/dL", "2150-03-10T07:00:00+00:00")]
CKD_LABS = [lab("SCR", 1.6, "mg/dL", "2149-11-10T08:00:00+00:00"), lab("SCR", 1.7, "mg/dL", "2150-01-09T08:00:00+00:00"), lab("SCR", 1.65, "mg/dL", "2150-03-08T08:00:00+00:00"),
            lab("UACR", 45, "mg/g", "2149-12-01T08:00:00+00:00"), lab("UACR", 50, "mg/g", "2150-03-07T08:00:00+00:00")]


class Scenarios(unittest.TestCase):
    def test_01_normal_input(self):
        o = S.review(req([lab("SCR", 0.9, "mg/dL", "2150-03-09T04:00:00+00:00"), lab("SCR", 0.92, "mg/dL", "2150-03-10T07:00:00+00:00")]))
        self.assertEqual(o["status"], "OK")
        self.assertTrue(o["research_only"])
        self.assertNotEqual(rv(o, "급성 신손상")["existence"]["status"], "CRITERIA_MET")

    def test_02_insufficient_labs_not_negative(self):
        o = S.review(req([lab("SCR", 2.1, "mg/dL", "2150-03-10T07:00:00+00:00")]))
        b = rv(o, "급성 신손상")
        self.assertEqual(b["existence"]["status"], "INSUFFICIENT_DATA")
        self.assertIn(b["aki_state"]["current_stage"], (None,))               # 정보 부족 = 판정 불가(음성 아님)
        self.assertTrue(o["next_information"]["top"])

    def test_03_aki_suspected(self):
        o = S.review(req(AKI_LABS))
        b = rv(o, "급성 신손상")
        self.assertEqual(b["existence"]["status"], "CRITERIA_MET")
        self.assertTrue(b["supporting"])
        self.assertTrue(all(x["source_input"] for x in b["supporting"]))      # 원본 근거 연결

    def test_04_ckd_suspected(self):
        o = S.review(req(CKD_LABS, wd=("만성 신장병",)))
        b = rv(o, "만성 신장병")
        self.assertEqual(b["existence"]["status"], "CHRONICITY_CRITERIA_MET")
        self.assertEqual(b["ckd_criteria"]["overall"], "MET")

    def test_05_aki_ckd_coexistence(self):
        labs = CKD_LABS + [lab("SCR", 2.6, "mg/dL", "2150-03-10T07:00:00+00:00")]
        o = S.review(req(labs, wd=("만성 신장병", "급성 신손상")))
        self.assertEqual(rv(o, "급성 신손상")["existence"]["status"], "CRITERIA_MET")
        c = rv(o, "만성 신장병")
        self.assertEqual(c["existence"]["status"], "CHRONICITY_CRITERIA_MET")
        self.assertTrue(c["severity"]["staging_withheld"])                      # 급성 변화 중 G 범주 보류(KDIGO 2024) — 공존 시 병기 보류

    def test_06_wrong_working_diagnosis(self):
        o = S.review(req([lab("SCR", 0.9, "mg/dL", "2150-03-09T04:00:00+00:00"), lab("SCR", 0.95, "mg/dL", "2150-03-10T07:00:00+00:00")], wd=("만성 신장병",)))
        b = rv(o, "만성 신장병")
        self.assertNotIn(b["existence"]["status"], ("CHRONICITY_CRITERIA_MET",))
        self.assertIn(b["ckd_criteria"]["criteria"]["gfr_lt_60_ge_3mo"], ("OBSERVED_NOT_MET",))
        self.assertNotIn("EXCLUDED", b["ckd_criteria"]["overall"])

    def test_07_contradiction_claimed_stage(self):
        r = req([lab("SCR", 1.0, "mg/dL", "2150-03-09T04:00:00+00:00"), lab("SCR", 1.5, "mg/dL", "2150-03-10T07:00:00+00:00")], wd=("급성 신손상 3단계",),
                weight={"kg": 70, "measured_at": "2150-03-09T10:00:00+00:00"},
                urine_output=UO26,                                                    # 26시간 연속 50 mL/h(70kg → 0.71) — 1차 시험 자료는 23~0시 빈틈으로 24h 기준 미확인
                flags=[{"flag": "KRT_INITIATED", "at": "2150-03-10T08:00:00+00:00", "status": "ABSENT"}])
        o = S.review(r)
        b = rv(o, "급성 신손상 3단계")
        self.assertEqual(b["existence"]["status"], "CRITERIA_MET")
        self.assertTrue(b["contradicting"])                                     # 주장 3단계 대 관측 1단계·3단계 기준 관측 미충족
        self.assertEqual(o["status"], "OK")

    def test_08_additional_test_needed(self):
        o = S.review(req([lab("SCR", 1.8, "mg/dL", "2150-03-09T08:00:00+00:00")], wd=("만성 신장병",)))
        self.assertTrue(any(x["item"] in ("REPEAT_EGFR_ACR_3MO", "UACR", "PAST_EGFR", "PAST_SCR") for x in o["next_information"]["top"]))

    def test_09_reassessment_with_new_result(self):
        before = req([lab("SCR", 2.1, "mg/dL", "2150-03-10T07:00:00+00:00")], as_of="2150-03-10T08:00:00+00:00")
        after = req([lab("SCR", 1.0, "mg/dL", "2150-03-08T07:00:00+00:00"), lab("SCR", 2.1, "mg/dL", "2150-03-10T07:00:00+00:00")], previous=before)
        o = S.review(after)
        self.assertTrue(o["changes_from_previous"]["changes"])
        ch = {c["item"]: c for c in o["changes_from_previous"]["changes"]}
        self.assertEqual(ch["급성 신손상"]["after"]["existence"], "CRITERIA_MET")

    def test_10_unsupported_disease(self):
        o = S.review(req(AKI_LABS, wd=("폐렴",)))
        b = rv(o, "폐렴")
        self.assertEqual(b["support_level"], "NOT_SUPPORTED")
        self.assertNotEqual(b["existence"]["status"], "CRITERIA_MET")

    def test_11_wrong_unit_or_value(self):
        o = S.review(req([lab("SCR", 1.0, "mg/dL", "2150-03-09T04:00:00+00:00"), lab("SCR", 1.6, "g/L", "2150-03-10T07:00:00+00:00")]))
        b = rv(o, "급성 신손상")
        self.assertNotEqual(b["existence"]["status"], "CRITERIA_MET")             # 단위 불명 값으로 기준 충족 안 함
        with self.assertRaises(S.InputError):
            S.review(req([lab("SCR", 1.0, "mg/dL", "2150-03-09T04:00:00")]))      # 시간대 없는 시각 거부
        o2 = S.review(req([lab("XYZ", 1.0, "mg/dL", "2150-03-09T04:00:00+00:00")]))
        self.assertEqual(o2["input_dropped"][0]["reason"], "UNSUPPORTED_TEST_CODE")

    def test_12_patient_mix_blocked(self):
        o = S.review(req(AKI_LABS + [lab("SCR", 5.0, "mg/dL", "2150-03-10T08:00:00+00:00", pid="other-patient")]))
        self.assertEqual(o["status"], "BLOCKED_PATIENT_MIX")

    def test_13_future_data_blocked(self):
        o = S.review(req(AKI_LABS + [lab("SCR", 4.5, "mg/dL", "2150-03-10T09:00:00+00:00", avail="2150-03-10T11:00:00+00:00")],
                         weight={"kg": 40, "measured_at": "2150-03-11T00:00:00+00:00"},
                         urine_output=[{"start": "2150-03-10T08:00:00+00:00", "end": "2150-03-10T12:00:00+00:00", "ml": 0}]))
        reasons = {d["reason"].split("(")[0] for d in o["input_dropped"]}
        self.assertTrue({"AFTER_AS_OF", "WEIGHT_AFTER_AS_OF", "UO_INTERVAL_ENDS_AFTER_AS_OF"} <= reasons)
        self.assertEqual(rv(o, "급성 신손상")["aki_state"]["peak_stage_observed"], 1)

    def test_14_hypothesis_no_self_support_and_safety_not_evaluable(self):
        o = S.review(req([lab("SCR", 2.1, "mg/dL", "2150-03-10T07:00:00+00:00")]))
        self.assertEqual(o["hypothesis_leaks"], 0)
        self.assertFalse(rv(o, "급성 신손상")["supporting"])                    # 가설만으로 지지 근거가 생기지 않음
        self.assertFalse(o["safety_review"]["evaluable"])
        o2 = S.review(req(CKD_LABS, wd=("만성 신장병",), flags=[{"flag": "ON_METFORMIN", "at": "2150-03-09T00:00:00+00:00"}]))
        self.assertTrue(o2["safety_review"]["evaluable"])


if __name__ == "__main__":
    unittest.main()

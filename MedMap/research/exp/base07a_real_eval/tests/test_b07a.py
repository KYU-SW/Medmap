"""BASE-07A 시험(합성만 — 실데이터 접근 없음). 기대값은 KDIGO·각 논문 정의로 손 계산."""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07apaths  # noqa: E402,F401
import baselines_b07a as BL  # noqa: E402
import subject_b07a as SB  # noqa: E402

UTC = timezone.utc
ARR = datetime(2150, 5, 1, 8, 0, tzinfo=UTC)
T = ARR + timedelta(hours=24)


def row(v, h=0.0, d=0.0, unit="mg/dL", store_after_min=40, itemid="50912", store=None):
    ct = ARR + timedelta(hours=h, days=d)
    return {"itemid": itemid, "charttime": ct, "storetime": store or (ct + timedelta(minutes=store_after_min)), "value": str(v), "valuenum": str(v),
            "valueuom": unit, "ref_range_lower": "0.5", "ref_range_upper": "1.2", "fluid": "Blood"}


def scr(rows):
    return SB.scr_series(rows)


class TestBaselinesHandCalc(unittest.TestCase):
    def test_48h_rise_all_agree(self):
        s = scr([row(1.0, h=-10), row(1.5, h=5)])
        self.assertEqual(BL.simple_kdigo_aki([x for x in s if x[2]], T), {"status": "MET", "stage": 1})     # +0.5/15h, 비 1.5 → 1단계
        self.assertEqual(BL.nhs_variant(s, ARR, T)["status"], "MET")
        self.assertEqual(BL.ehmann_baselines(s, ARR, ARR + timedelta(hours=6), T)["M1"]["status"], "MET")
        self.assertEqual(BL.mimic_variant(s, ARR, T)["status"], "MET")

    def test_pending_not_available_except_mimic(self):
        s = scr([row(1.0, h=-10), row(1.6, h=5, store=T + timedelta(hours=2))])
        self.assertEqual(BL.simple_kdigo_aki(s, T)["status"], "UNDETERMINED")       # 지표 측정이 T 에 가용하지 않음(이전 값만, 비교 없음)
        self.assertTrue(SB.features(s, T, ARR)["pending_scr"])
        self.assertEqual(BL.mimic_variant(s, ARR, T)["status"], "MET")              # 원 코드는 storetime 을 보지 않음 → 차이 원인 '시간 기준'

    def test_ehmann_methods_differ(self):
        rows = [row(1.0, d=-170), row(1.0, d=-160), row(1.0, d=-150), row(2.0, d=-20), row(2.0, d=-10), row(2.2, h=2)]
        e = BL.ehmann_baselines(scr(rows), ARR, ARR + timedelta(hours=6), T)
        self.assertEqual((e["M1"]["status"], e["M1"]["baseline"]), ("MET", 1.0))    # 8일 안 없음 → 8–180일 중앙값 1.0 → 2.2/1.0 = 2.2
        self.assertEqual((e["M2"]["status"], e["M2"]["baseline"]), ("NOT_MET", 2.0))  # 최근 3개 [1.0, 2.0, 2.0] 중앙값 2.0 → +0.2, 1.1배
        self.assertEqual(e["M3"]["status"], "MET")                                   # 전체 중앙값 1.0

    def test_chen_assume_normal_vs_hold(self):
        s = scr([row(2.0, h=3)])
        self.assertEqual(BL.chen_partial(s, ARR, T, {"age": 60, "sex": "M"}, True)["AKI"]["status"], "MET")
        self.assertEqual(BL.chen_partial(s, ARR, T, {"age": 60, "sex": "M"}, False)["AKI"]["status"], "UNDETERMINED")
        self.assertEqual(BL.simple_kdigo_aki(s, T)["status"], "UNDETERMINED")

    def test_umol_conversion_independent(self):
        s = scr([row(88.4, h=-30, unit="umol/L"), row(1.5, h=2)])
        self.assertAlmostEqual(s[0][2], 1.0)
        self.assertEqual(BL.simple_kdigo_aki(s, T)["status"], "MET")

    def test_same_time_conflict(self):
        s = scr([row(1.0, h=-20), row(1.2, h=3), row(1.5, h=3)])                  # 같은 시각 1.2·1.5 → +0.2~+0.5(경계 부동소수 피함)
        self.assertEqual(BL.simple_kdigo_aki(s, T)["status"], "UNDETERMINED")
        self.assertEqual(BL.mimic_variant(s, ARR, T)["status"], "MET")              # 평균 1.35 → +0.35 → 원 코드 논리상 충족

    def test_ckd_chronicity_and_g(self):
        s = scr([row(1.6, d=-200), row(1.6, d=-100), row(1.6, d=-2)])
        r = BL.simple_kdigo_ckd([x for x in s if x[2]], [], T, {"age": 70, "sex": "M", "capped": False})
        self.assertEqual(r["status"], "MET")
        self.assertEqual(r["G"], "G3a")                                              # CKD-EPI 2021 70세 남 1.6 ≈ 46
        self.assertAlmostEqual(BL.ckd_epi_2021(1.6, 70, False), 45.97, delta=0.5)

    def test_ckd_age_capped_not_calculated(self):
        s = scr([row(1.6, d=-200), row(1.6, d=-2)])
        self.assertEqual(BL.simple_kdigo_ckd([x for x in s if x[2]], [], T, {"age": 95, "sex": "M", "capped": True})["status"], "UNDETERMINED")


class TestMedMapOnRows(unittest.TestCase):
    def test_case_from_rows_and_eval(self):
        import labresult_b04 as LR
        import runner_b06 as RN
        rows = [row(1.0, h=-10), row(1.5, h=5), row(4.8, h=5, itemid="50971", unit="mEq/L")]
        rows[2]["ref_range_lower"], rows[2]["ref_range_upper"] = "3.5", "5.1"
        case = SB.case_from_rows(rows, {"age": 60, "sex": "M", "capped": False}, T, LR.catalog())
        self.assertEqual(len(case["items"]), 3)
        self.assertTrue(case["hypothesis_origin"].startswith("RESEARCH_ASSIGNED"))
        F = SB.medmap_eval(case, T, RN)
        self.assertNotIn("error", F)
        self.assertEqual(F["F_AKI"], "MET")
        self.assertEqual(F["F_AKI_stage"], 1)
        self.assertEqual(F["G_leaks"], 0)
        self.assertEqual(F["G_dangling_ids"], 0)

    def test_info_eval_hypothesis_at_T_not_T2(self):
        import labresult_b04 as LR
        import runner_b06 as RN
        import info_select_b06 as IS
        rows = [row(1.0, h=-10), row(1.5, h=5), row(1.9, h=40)]
        T2 = T + timedelta(hours=48)
        case2 = SB.case_from_rows(rows, {"age": 60, "sex": "M"}, T2, LR.catalog(), wd_time=T)
        v, r = RN.run_case(case2, T)
        self.assertEqual(len(v["reviews"]), 2)                                       # 연구용 가설 2개가 T 에 활성
        H = SB.info_eval(case2, T, T2, IS, RN)
        self.assertNotIn("error", H)
        self.assertEqual(H["retro_performed"].get("REPEAT_SCR", ("",))[0], "PERFORMED")        # T 이후 실제 측정(1.9, +40h) 있음

    def test_D10_blank_unit_does_not_crash_patient(self):
        import labresult_b04 as LR
        import runner_b06 as RN
        rows = [row(1.0, h=-10), row(1.5, h=5), row(1.015, h=3, itemid="51498", unit=" ")]
        rows[2]["fluid"] = "Urine"
        case = SB.case_from_rows(rows, {"age": 60, "sex": "M"}, T, LR.catalog())
        F = SB.medmap_eval(case, T, RN)
        self.assertNotIn("error", F)
        import adapter_lab_b05 as A5
        d = {"test_code": "LOINC:5811-5", "state": "INDETERMINATE", "value": 1.015, "unit": " ", "collected_at": T.isoformat(), "result_available_at": T.isoformat(), "source": "EHR_LAB"}
        A5.convert(d, patient_key="P", encounter_key="E", record_id="sg1")              # 어댑터 단독 경로도 중단 없음

    def test_rows_without_storetime_or_future_dropped(self):
        import labresult_b04 as LR
        rows = [row(1.0, h=-10), row(1.5, h=30)]
        rows.append(dict(row(1.2, h=2), storetime=None))
        case = SB.case_from_rows(rows, {"age": 60, "sex": "M"}, T, LR.catalog())
        self.assertEqual(len(case["items"]), 1)


class TestEvalPublic(unittest.TestCase):
    def test_masking_and_rates(self):
        import eval_b07a as EV
        base = {"A_AKI": {"status": "MET", "stage": 1}, "A_CKD": {"status": "NOT_MET"}, "B_EHMANN": {"has_ed_scr": True, "has_prior_180d": True,
                **{m: {"status": "MET"} for m in ("M1", "M2", "M3")}}, "C_NHS": {"status": "MET", "stage": 1}, "D1_CHEN": {"AKI": {"status": "MET"}, "CKD": {"status": "NOT_MET"}},
                "D2_CHEN": {"AKI": {"status": "MET"}, "CKD": {"status": "UNDETERMINED"}}, "E_MIMIC": {"status": "MET", "stage": 1}}
        feat = {"pending_scr": False, "same_time_conflict": False, "scr_in_ed24": True, "prior_le_7d": True, "prior_le_180d": True, "umol_present": False}
        res = {}
        for i in range(40):
            b = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
            if i < 3:
                b["C_NHS"] = {"status": "NOT_MET"}
            res[f"s{i}"] = {"base": b, "feat": feat, "departed_before_T": False, "krt_before": False, "aki_code": i % 2 == 0, "age_capped": False, "sex_known": True, "age_gt20": True}
        sealed = {"flow": {"COHORT:first_ed_visit_after_exclusions:ALL:N": 40}, "v3_counts": {}, "n_cohort": 40, "n_sample_F": 0, "n_sample_H": 0, "_patient_level_sealed": res}
        agg = EV.aggregate(sealed)
        pub = EV.public(agg)
        self.assertEqual(EV.check(pub), [])
        self.assertEqual(pub["counts"]["XT:C_NHS:MET:NOT_MET:N"], "<10")              # 3명 → 가림
        self.assertEqual(pub["rates"]["C_NHS:agreement_determinate"], "<10")           # 불일치 3 < 10 → 비율 가림
        self.assertNotIn("_patient_level_sealed", str(pub.keys()))


class TestCrossTableProtection(unittest.TestCase):
    def test_masked_xt_cell_not_recoverable_from_icd_sums(self):
        import eval_b07a as EV
        raw = {"XT:C_NHS:MET:MET:N": 500, "XT:C_NHS:NOT_MET:MET:N": 3, "XT:C_NHS:UNDETERMINED:MET:N": 40, "XT:C_NHS:MET:NOT_MET:N": 20,
               "XT:C_NHS:NOT_MET:NOT_MET:N": 900, "XT:C_NHS:UNDETERMINED:NOT_MET:N": 60, "XT:C_NHS:MET:UNDETERMINED:N": 30, "XT:C_NHS:NOT_MET:UNDETERMINED:N": 70,
               "XT:C_NHS:UNDETERMINED:UNDETERMINED:N": 800, "ICD:C_NHS:MET:CODE:N": 300, "ICD:C_NHS:MET:NOCODE:N": 243}
        agg = {"counts": raw, "rate_cells": {}, "paired_bootstrap_ci_met_rate_diff": {}, "n_cohort": 2423, "n_sample_F": 0, "n_sample_H": 0}
        pub = EV.public(agg)
        col = ["XT:C_NHS:MET:MET:N", "XT:C_NHS:NOT_MET:MET:N", "XT:C_NHS:UNDETERMINED:MET:N"]
        icd = ["ICD:C_NHS:MET:CODE:N", "ICD:C_NHS:MET:NOCODE:N"]
        masked = [k for k in col + icd if pub["counts"][k] == "<10"]
        self.assertNotEqual(len(masked), 1)                                        # 관계식에서 가린 칸 1개만 남으면 역산 가능
        self.assertEqual(pub["counts"]["XT:C_NHS:NOT_MET:MET:N"], "<10")


class TestGuards(unittest.TestCase):
    def test_holdout_and_sample_keys_deterministic(self):
        import run_b07a as RB
        self.assertEqual(RB.holdout("10000032"), RB.holdout("10000032"))
        self.assertEqual(len(RB.f_key("1")), 64)
        n = sum(RB.holdout(str(i)) for i in range(4000))
        self.assertTrue(800 < n < 1200)                                              # ≈25%

    def test_runner_refuses_in_test_process(self):
        import io
        import contextlib
        import run_b07a as RB
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = RB.main(["--real", "RUN_TEST_X1", "--i-have-approval"])
        self.assertEqual(rc, 2)
        self.assertTrue(buf.getvalue().startswith("REFUSED:"))


if __name__ == "__main__":
    unittest.main()

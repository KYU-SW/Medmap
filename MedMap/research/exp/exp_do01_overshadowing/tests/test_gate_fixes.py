"""RG gate NEEDS_FIX(2026-11-23 19:16) 중 설계 선택이 필요 없는 항목의 수정 검증. 합성만."""
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asof_adapter as A  # noqa: E402
import do01_baselines as B  # noqa: E402
import do01_failure_types as F  # noqa: E402
import run_dev_pilot as P  # noqa: E402

H = (A.Hypothesis("COPD exacerbation", "EXPERIMENTAL_ASSIGNED"),)


def R(i, c, **k):
    return dict(case_key="S1", row_id=str(i), concept=c, **k)


def build(rows, t="2100-01-01T11:00"):
    return A.build_asof("S1", rows, t, H)


class Fix1_C2_AF_source(unittest.TestCase):
    def test_ecg_af_positive_hx_af_no_record(self):
        ai = build([R(1, "ECG_AF", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value_category="PRESENT")])
        self.assertEqual(ai.state("HX_AF"), "NO_RECORD")
        r = B.baseline_c2(ai)
        self.assertEqual(r.decision, "SIGNAL")
        self.assertIn("ECG_AF", r.used)
        self.assertNotIn("HX_AF", r.used)
        for lab in ("PE_POS", "PE_NEG"):
            self.assertNotIn("F3", {t.code for t in F.tag(ai, r, lab)})

    def test_hx_af_positive_records_hx(self):
        ai = build([R(1, "HX_AF", available_at="2100-01-01T09:00", value_category="PRESENT")])
        r = B.baseline_c2(ai)
        self.assertEqual(r.used, ("HX_AF",))
        self.assertNotIn("F3", {t.code for t in F.tag(ai, r, "PE_POS")})


class Fix2_nonnumeric(unittest.TestCase):
    def test_lab_category(self):
        self.assertEqual(P.lab_category("abnormal", "", "", "", "2100-01-01"), "ABNORMAL")
        self.assertEqual(P.lab_category("", "300", "0", "500", "2100-01-01"), "NORMAL")
        self.assertIsNone(P.lab_category("", "300", "", "", "2100-01-01"))
        self.assertEqual(P.lab_category("", "", "", "", "2100-01-01 10:00"), "NONNUMERIC")
        self.assertIsNone(P.lab_category("", "", "", "", ""))

    def test_nonnumeric_is_indeterminate_and_counted(self):
        ai = build([R(1, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value_category="NONNUMERIC")])
        self.assertEqual(ai.state("DDIMER"), "INDETERMINATE")
        self.assertIn("NONNUMERIC_RESULT", ai.items["DDIMER"].reasons)
        self.assertEqual(ai.audit["n_nonnumeric_results"], 1)
        self.assertEqual(B.baseline_c1(ai, True).decision, "HOLD")


class Fix3_wilson(unittest.TestCase):
    def test_values(self):
        p, lo, hi = P.wilson(8, 16)
        self.assertAlmostEqual(p, 0.5)
        self.assertAlmostEqual(lo, 0.2800, places=3)
        self.assertAlmostEqual(hi, 0.7200, places=3)
        _, lo0, hi0 = P.wilson(0, 16)
        self.assertEqual(lo0, 0.0)
        self.assertAlmostEqual(hi0, 3.8415 / (16 + 3.8415), places=3)          # 0/n 상한 = z²/(n+z²) ≈ 0.194
        _, lo1, hi1 = P.wilson(16, 16)
        self.assertAlmostEqual(hi1, 1.0)
        self.assertAlmostEqual(lo1, 16 / (16 + 3.8415), places=3)

    def test_ci_cell_rules(self):
        self.assertEqual(P._ci_cell(3, 9), "NOT_COMPUTED_N_LT_10")
        c = P._ci_cell(0, 16)
        self.assertIn("95% 상한", c["note"])
        self.assertAlmostEqual(c["upper"], 0.1936, places=3)


def fake_eval(label, exac, d0, d1, bwd="HOLD", bpr="HOLD"):
    def tp(d, bp):
        return {"states": {}, "concept_states": {"RR": "NO_RECORD"}, "audit": {"n_unknown_future_records": 3},
                "results": [{"baseline": "A_assess_working_dx", "decision": d, "tags": []},
                            {"baseline": "B_hybrid_WD", "decision": bwd, "tags": []},
                            {"baseline": "B_hybrid_DDIMER_LIMITED_PROBE", "decision": bp, "tags": []}]}
    return {"label": label, "exac_subgroup": exac, "timepoints": {"T0": tp(d0, bpr), "T1": tp(d1, bpr)}}


class Fix3_4_sealed(unittest.TestCase):
    def setUp(self):
        self.ev = ([fake_eval("PE_POS", False, "HOLD", "HOLD")] * 10 + [fake_eval("PE_POS", False, "HOLD", "NO_SIGNAL")] * 6 +
                   [fake_eval("PE_NEG", True, "SIGNAL", "SIGNAL", bpr="SIGNAL")] * 12)

    def test_denominator_includes_hold(self):
        s = P.sealed_aggregate(self.ev)
        c = s["wilson_ci_95"]["T1"]["A_assess_working_dx|PE_POS|HOLD"]
        self.assertEqual((c["k"], c["n"]), (10, 16))
        z = s["wilson_ci_95"]["T1"]["A_assess_working_dx|PE_POS|SIGNAL"]
        self.assertEqual((z["k"], z["n"]), (0, 16))

    def test_transitions_and_disagreement(self):
        s = P.sealed_aggregate(self.ev)
        t = s["transitions_T0_T1"]["A_assess_working_dx|PE_POS"]["table"]
        self.assertEqual(s["transitions_T0_T1"]["A_assess_working_dx|PE_POS"]["structural"], "OBSERVED")
        self.assertEqual(t["HOLD->HOLD"], 10)
        self.assertEqual(t["HOLD->NO_SIGNAL"], 6)
        self.assertEqual(sum(t.values()), 16)
        self.assertIn("구조적 0", s["b_wd_vs_b_probe_disagreement"]["T1"]["structural"])
        dis = s["b_wd_vs_b_probe_disagreement"]["T1"]["counts"]      # 가짜 eval(프로브 SIGNAL)로 계산기만 검사 — 실설계에서는 구조적 0
        self.assertEqual(dis["PE_POS"], {"n": 16, "disagree": 0})
        self.assertEqual(dis["PE_NEG"], {"n": 12, "disagree": 12})


class Fix5_suppression(unittest.TestCase):
    def test_complement_not_recoverable(self):
        ev = [fake_eval("PE_POS", False, "HOLD", "HOLD")] * 10 + [fake_eval("PE_POS", False, "HOLD", "NO_SIGNAL")] * 6
        pub = P.public_aggregate(ev)
        self.assertEqual(pub["n_cases"]["PE_POS"], 16)
        allc = {tp: {**pub["decisions_observed"][tp], **pub["decisions_structural"][tp]} for tp in ("T0", "T1")}
        row = {d: allc["T1"][f"A_assess_working_dx|PE_POS|{d}"] for d in P.DEC}
        self.assertEqual(set(row.values()), {P.MASK})                       # HOLD=10·SIGNAL=0 도 가려 6 역산 불가
        row0 = {d: allc["T0"][f"A_assess_working_dx|PE_POS|{d}"] for d in P.DEC}
        self.assertEqual(row0, {"SIGNAL": 0, "NO_SIGNAL": 0, "RULE_OUT_DIRECTION": 0, "HOLD": 16})   # 1~9 없는 행은 공개

    def test_subgroup_difference_masked(self):
        ev = [fake_eval("PE_NEG", True, "SIGNAL", "SIGNAL")] * 25 + [fake_eval("PE_NEG", False, "SIGNAL", "SIGNAL")] * 5
        pub = P.public_aggregate(ev)
        self.assertEqual(pub["n_cases"]["PE_NEG_EXAC"], P.MASK)
        for tp in ("T0", "T1"):
            self.assertEqual(pub["decisions_observed"][tp]["A_assess_working_dx|PE_NEG_EXAC|SIGNAL"], P.MASK)

    def test_audit_and_concept_rows_masked(self):
        ev = [fake_eval("PE_POS", False, "HOLD", "HOLD")]
        pub = P.public_aggregate(ev)
        self.assertEqual(pub["audit"]["T1"]["n_unknown_future_records"], P.MASK)
        self.assertEqual(pub["concept_states"]["T1"]["RR|CONFIRMED_POSITIVE"], P.MASK)   # 행에 1 이 있으면 0 칸도 가림


class Fix6_robustness(unittest.TestCase):
    def test_hr_unparseable_no_exception(self):
        ai = build([R(1, "HR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="n/a", unit="bpm")])
        r = B.baseline_c1(ai, True)
        self.assertEqual(r.decision, "HOLD")
        self.assertIn("HR", r.detail["unknown_items"])
        self.assertEqual(r.detail["hr"], "HR_VALUE_UNPARSEABLE_OR_UNIT_MISMATCH")

    def test_ctpa_time_exclusion(self):
        t = datetime(2100, 1, 1, 10)
        self.assertIsNone(P.index_ctpa_time_problem(t, datetime(2100, 1, 1, 11)))
        self.assertEqual(P.index_ctpa_time_problem(t, None), "excluded_ctpa_storetime_missing")
        self.assertEqual(P.index_ctpa_time_problem(t, datetime(2100, 1, 1, 9)), "excluded_ctpa_storetime_before_charttime")


class Fix8_F2_split(unittest.TestCase):
    def test_not_in_rule_definition(self):
        ai = build([R(1, "HR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="120", unit="bpm")])
        r = B.baseline_c2(ai)                                     # HR 은 C2 규칙 정의 밖
        f2 = [t for t in F.tag(ai, r, "PE_POS") if t.code == "F2"]
        self.assertEqual([t.subtype for t in f2], ["NOT_IN_RULE_DEFINITION"])

    def test_input_unused(self):
        ai = build([R(1, "HX_VTE", available_at="2100-01-01T09:00", value_category="PRESENT")])
        r = B.baseline_c1(ai, False)                              # T0: 적용 조건 밖 HOLD → 규칙 정의 안 개념인데 미사용
        f2 = [t for t in F.tag(ai, r, "PE_POS") if t.code == "F2"]
        self.assertEqual([t.subtype for t in f2], ["INPUT_UNUSED"])

    def test_subtype_only_f2_and_unit(self):
        with self.assertRaises(ValueError):
            F.FailureTag("F5", "CONFIRMED", "x", "INPUT_UNUSED")
        self.assertIn("태그 건수", F.TAG_COUNT_UNIT)
        self.assertIn("태그 건수", P.public_aggregate([fake_eval("PE_POS", False, "HOLD", "HOLD")])["tag_count_unit"])


if __name__ == "__main__":
    unittest.main()

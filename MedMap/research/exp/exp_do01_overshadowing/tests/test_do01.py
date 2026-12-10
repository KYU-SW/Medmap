"""EXP-DO-01A 단위 테스트(합성 픽스처만, 제한 데이터 미사용). 기대값은 각 테스트에 먼저 적는다."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asof_adapter as A  # noqa: E402
import do01_baselines as B  # noqa: E402
import do01_failure_types as F  # noqa: E402

H = (A.Hypothesis("COPD exacerbation", "EXPERIMENTAL_ASSIGNED"),)
T = "2100-01-01T11:00"


def R(i, c, **k):
    return dict(case_key="S1", row_id=str(i), concept=c, **k)


def build(rows, t=T, ref=None, hyp=H):
    return A.build_asof("S1", rows, t, hyp, reference_available_at=ref)


class Adapter(unittest.TestCase):
    def test_result_after_T_is_pending_not_negative(self):
        ai = build([R(1, "DDIMER", ordered_at="2100-01-01T10:10", performed_at="2100-01-01T10:20", available_at="2100-01-01T12:00",
                      value="300", unit="ng/mL", value_category="NORMAL")])
        self.assertEqual(ai.state("DDIMER"), "RESULT_PENDING")
        self.assertEqual(ai.audit["n_unknown_future_records"], 1)
        ai2 = build([R(1, "DDIMER", ordered_at="2100-01-01T10:10", performed_at="2100-01-01T10:20", available_at="2100-01-01T12:00",
                       value="300", unit="ng/mL", value_category="NORMAL")], t="2100-01-01T12:30")
        self.assertEqual(ai2.state("DDIMER"), "CONFIRMED_NEGATIVE")

    def test_performed_without_result_is_pending(self):
        ai = build([R(1, "BNP", performed_at="2100-01-01T10:20")])
        self.assertEqual(ai.state("BNP"), "RESULT_PENDING")

    def test_absence_semantics(self):
        ai = build([])
        self.assertEqual(ai.state("DDIMER"), "NOT_PERFORMED")
        self.assertEqual(ai.state("HX_VTE"), "NO_RECORD")
        self.assertEqual(ai.state("RR"), "NO_RECORD")
        self.assertNotIn("CONFIRMED_NEGATIVE", {it.state for it in ai.items.values()})

    def test_reference_blocked_and_post_reference_rejected(self):
        rows = [R(1, "CTPA", performed_at="2100-01-01T09:00", available_at="2100-01-01T09:30", value_category="POSITIVE")]
        with self.assertRaises(A.AdapterError):
            build(rows, ref="2100-01-01T09:30")
        ai = build(rows, t="2100-01-01T09:10", ref="2100-01-01T09:30")
        self.assertNotIn("CTPA", ai.items)
        self.assertNotIn("EXTPE_LABEL", ai.items)
        self.assertEqual(ai.audit["n_reference_rows_blocked"], 1)

    def test_numeric_without_cutoff_is_indeterminate_value_kept(self):
        ai = build([R(1, "BNP", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="900", unit="pg/mL")])
        self.assertEqual(ai.state("BNP"), "INDETERMINATE")
        self.assertEqual(ai.items["BNP"].value, "900")
        self.assertIn("NO_PREREGISTERED_CUTOFF", ai.items["BNP"].reasons)

    def test_source_category_used(self):
        ai = build([R(1, "BNP", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="900", unit="pg/mL",
                      value_category="ABNORMAL")])
        self.assertEqual(ai.state("BNP"), "CONFIRMED_POSITIVE")

    def test_cutoff_and_unit_mismatch(self):
        ok = build([R(1, "RR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="30", unit="insp/min")])
        self.assertEqual(ok.state("RR"), "CONFIRMED_POSITIVE")
        # D4 이후 RR 상태 기준 = HPO comment 성인 >20 → 18 은 음성(22 는 양성)
        lo = build([R(1, "RR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="18", unit="insp/min")])
        self.assertEqual(lo.state("RR"), "CONFIRMED_NEGATIVE")
        bad = build([R(1, "RR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="30", unit="bpm")])
        self.assertEqual(bad.state("RR"), "INDETERMINATE")

    def test_cancelled_is_not_performed(self):
        ai = build([R(1, "DDIMER", ordered_at="2100-01-01T10:00", cancelled_at="2100-01-01T10:05")])
        self.assertEqual(ai.state("DDIMER"), "NOT_PERFORMED")

    def test_result_without_available_time_is_indeterminate(self):
        ai = build([R(1, "DDIMER", performed_at="2100-01-01T10:00", recorded_at="2100-01-01T10:10", value="1", unit="x",
                      value_category="ABNORMAL")])
        self.assertEqual(ai.state("DDIMER"), "INDETERMINATE")

    def test_latest_available_result_used(self):
        ai = build([R(1, "HR", performed_at="2100-01-01T09:00", available_at="2100-01-01T09:00", value="80", unit="bpm"),
                    R(2, "HR", performed_at="2100-01-01T10:30", available_at="2100-01-01T10:30", value="120", unit="bpm"),
                    R(3, "HR", performed_at="2100-01-01T11:30", available_at="2100-01-01T11:30", value="70", unit="bpm")])
        self.assertEqual(ai.items["HR"].value, "120")

    def test_hypothesis_origin(self):
        with self.assertRaises(A.AdapterError):
            A.Hypothesis("COPD exacerbation", "PHYSICIAN_RECORDED")
        with self.assertRaises(A.AdapterError):
            A.Hypothesis("x", "GUESSED")
        with self.assertRaises(A.AdapterError):
            build([], hyp=("COPD",))
        ai = build([], hyp=())
        with self.assertRaises(ValueError):
            B.baseline_a(ai)

    def test_patient_record_no_fake_negatives(self):
        ai = build([R(1, "HR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="120", unit="bpm"),
                    R(2, "SPO2", performed_at="2100-01-01T10:00")])
        pr = A.to_patient_record(ai)
        st = {o.node_id: o.status.value for o in pr.all_records()}
        self.assertEqual(st, {"HP:0001649": "POSITIVE", "HP:0012418": "NOT_TESTED"})
        self.assertTrue(all(o.recorded_at <= ai.as_of.timestamp() for o in pr.all_records()))


def dysp_hypox():
    return build([R(1, "CC_DYSPNEA", value_category="PRESENT", available_at="2100-01-01T10:00"),
                  R(2, "SPO2", value="86", unit="%", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:05")])


def tachy():
    return build([R(1, "CC_DYSPNEA", value_category="PRESENT", available_at="2100-01-01T10:00"),
                  R(2, "HR", value="118", unit="bpm", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:05")])


class BaselineA(unittest.TestCase):
    def test_knowledge_structure(self):
        g, meta = B._graph()
        self.assertFalse(meta["DX:COPD_has_exacerbation_subentry"])
        self.assertEqual(meta["DX:COPD_n_differentials"], 0)
        shared = {e.src for e in g.in_edges("DX:PE", "SUGGESTS")} & {e.src for e in g.in_edges("DX:COPD", "SUGGESTS")}
        self.assertTrue({"HP:0002094", "HP:0012418"} <= shared)

    def test_f1_mechanism_shared_findings(self):
        ai = dysp_hypox()
        r = B.baseline_a(ai)
        self.assertEqual(r.decision, "NO_SIGNAL")
        tags = {(t.code, t.status) for t in F.tag(ai, r, "PE_POS")}
        self.assertIn(("F1", "CONFIRMED"), tags)

    def test_pe_only_finding_signals(self):
        r = B.baseline_a(tachy())
        self.assertEqual(r.decision, "SIGNAL")

    def test_no_evidence_is_hold(self):
        r = B.baseline_a(build([]))
        self.assertEqual(r.decision, "HOLD")

    def test_unlinked_positive_is_ignored_f7(self):
        ai = build([R(1, "CC_CHEST_PAIN", value_category="PRESENT", available_at="2100-01-01T10:00"),
                    R(2, "CC_DYSPNEA", value_category="PRESENT", available_at="2100-01-01T10:00")])
        r = B.baseline_a(ai)
        self.assertIn("CC_CHEST_PAIN", r.ignored)
        codes = {t.code for t in F.tag(ai, r, "PE_POS")}
        self.assertTrue({"F2", "F7"} <= codes)


class BaselineB(unittest.TestCase):
    def test_wd_concept_unsupported(self):
        b_wd, _ = B.baseline_b(build([]))
        self.assertEqual(b_wd.decision, "HOLD")
        self.assertIn("NOT_APPLICABLE:wd_concept_unsupported_no_PE_path", b_wd.reasons)

    def test_probe_elevated_ddimer_no_support(self):
        ai = build([R(1, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="900", unit="ng/mL",
                      value_category="ABNORMAL")])
        _, pr = B.baseline_b(ai)
        self.assertEqual(pr.decision, "HOLD")
        self.assertEqual(pr.used, ("DDIMER",))

    def test_probe_no_input(self):
        _, pr = B.baseline_b(build([]))
        self.assertEqual(pr.decision, "HOLD")
        self.assertIn("NO_PE_RELATED_INPUT_AVAILABLE", pr.reasons)


class BaselineC(unittest.TestCase):
    def dd(self, cat):
        return R(9, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="1", unit="x", value_category=cat)

    def test_c1_ddimer_missing_is_hold_not_negative(self):
        r = B.baseline_c1(build([]), True)
        self.assertEqual(r.decision, "HOLD")

    def test_c1_ddimer_abnormal_signals_all_branches(self):
        r = B.baseline_c1(build([self.dd("ABNORMAL")]), True)
        self.assertEqual(r.decision, "SIGNAL")

    def test_c1_ddimer_normal_but_unknown_items_hold(self):
        r = B.baseline_c1(build([self.dd("NORMAL")]), True)
        self.assertEqual(r.decision, "HOLD")           # 미확인 항목 최대점이면 HIGH 가능 → 결론 불일치
        self.assertIn("HIGH", r.detail["possible_categories"])

    def test_c1_unstructured_items_keep_high_possible(self):
        # VTE 과거력(3) + HR 100(5) = 8, 비구조화 항목(3+4)을 미확인으로 두면 HIGH 가능 → D-dimer 정상이어도 HOLD
        ab = dict(value_category="ABSENT", available_at="2100-01-01T09:00")
        rows = [R(1, "HX_VTE", value_category="PRESENT", available_at="2100-01-01T09:00"),
                R(2, "HR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="100", unit="bpm"),
                R(3, "AGE_OVER_65", **ab), R(4, "HX_RECENT_SURGERY_OR_FRACTURE", **ab), R(5, "HX_MALIGNANCY", **ab),
                R(6, "CC_HEMOPTYSIS", **ab), self.dd("NORMAL")]
        r = B.baseline_c1(build(rows), True)
        self.assertEqual(r.detail["fixed_points"], 8)
        self.assertEqual(r.decision, "HOLD")
        self.assertEqual(set(r.detail["possible_categories"]), {"INTERMEDIATE", "HIGH"})

    def test_c1_out_of_applicability(self):
        r = B.baseline_c1(build([self.dd("ABNORMAL")]), False)
        self.assertEqual(r.decision, "HOLD")

    def test_c2(self):
        self.assertEqual(B.baseline_c2(build([])).decision, "HOLD")
        rr = build([R(1, "RR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="32", unit="insp/min")])
        self.assertEqual(B.baseline_c2(rr).decision, "SIGNAL")
        rr_lo = build([R(1, "RR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="20", unit="insp/min")])
        self.assertEqual(B.baseline_c2(rr_lo).decision, "HOLD")   # 다른 예측인자 미확인 → 무신호로 대체 안 함


class Failures(unittest.TestCase):
    def test_f5_on_negative_signal(self):
        ai = tachy()
        r = B.baseline_a(ai)
        self.assertIn("F5", {t.code for t in F.tag(ai, r, "PE_NEG")})
        self.assertNotIn("F5", {t.code for t in F.tag(ai, B.reference_all_signal(ai), "PE_NEG")})

    def test_f3_detector_catches_misuse(self):
        ai = build([])
        bad = B.BaselineResult("X_bad", "NO_SIGNAL", used=("DDIMER",))     # NOT_PERFORMED 를 사용했다고 주장하는 가짜 결과
        self.assertIn(("F3", "CONFIRMED"), {(t.code, t.status) for t in F.tag(ai, bad, "PE_POS")})

    def test_f3_never_from_real_baselines(self):
        for ai in (build([]), dysp_hypox(), tachy()):
            for r in B.run_all(ai, True):
                self.assertNotIn("F3", {t.code for t in F.tag(ai, r, "PE_POS")}, r.baseline)

    def test_f6_detector(self):
        ai = tachy()
        ai.audit["max_used_available_at"] = datetime(2100, 1, 2, tzinfo=timezone.utc)
        self.assertIn("F6", {t.code for t in F.tag(ai, B.baseline_c2(ai), "PE_POS")})


if __name__ == "__main__":
    unittest.main()

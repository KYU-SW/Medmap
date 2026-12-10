"""2차 RG gate NEEDS_FIX(2026-11-23 23:36) 반영 검증. 합성만. 각 docstring 에 기대 결과."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asof_adapter as A  # noqa: E402
import do01_baselines as B  # noqa: E402
import do01_failure_types as F  # noqa: E402
import run_dev_pilot as P  # noqa: E402

H = (A.Hypothesis("COPD exacerbation", "EXPERIMENTAL_ASSIGNED"),)


def R(i, c, **k):
    return dict(case_key="S1", row_id=str(i), concept=c, **k)


def V(i, c, v, unit, t="2100-01-01T10:00"):
    return R(i, c, performed_at=t, available_at=t, value=v, unit=unit)


def build(rows, t="2100-01-01T11:00", **kw):
    return A.build_asof("S1", rows, t, H, **kw)


class G1_ProbeAlwaysHold(unittest.TestCase):
    def test_real_behavior_all_inputs_hold(self):
        """기대: D-dimer 정상·상승·없음 세 입력 모두 실제 실행 결과 HOLD(SIGNAL·RULE_OUT 아님). 프로브는 ALWAYS HOLD 구조 칸."""
        for cat in ("NORMAL", "ABNORMAL", None):
            rows = [] if cat is None else [R(1, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="1", unit="x",
                                             value_category=cat)]
            _, pr = B.baseline_b(build(rows))
            self.assertEqual(pr.decision, "HOLD", cat)
        self.assertTrue(B.always_cell(B.B_PROBE_ID, "T1"))
        for d in B.DECISIONS:
            self.assertTrue(P.is_structural_cell(B.B_PROBE_ID, "T1", d))
        self.assertIn("구조적으로 0", B.RULE_OUT_NOTE)

    def test_crosstab_and_probe_reasons(self):
        """기대: T1 A×C2 4×4 교차표 칸 합 = 군 n, 프로브 HOLD 사유 분포 산출, B_WD↔프로브 불일치는 '구조적 0' 표기."""
        evs = [P.evaluate_case(c) for c in P.synthetic_cases()]
        s = P.sealed_aggregate(evs)
        ct = s["crosstab_T1_A_x_C2"]["tables"]
        self.assertEqual(len(ct["PE_POS"]), 16)
        self.assertEqual(sum(ct["PE_POS"].values()), s["n_cases"]["PE_POS"])
        self.assertTrue(s["probe_hold_reasons"]["T1"])
        self.assertIn("구조적 0", s["b_wd_vs_b_probe_disagreement"]["T1"]["structural"])
        self.assertEqual(s["transitions_T0_T1"][f"{B.B_PROBE_ID}|PE_POS"]["structural"], "STRUCTURAL_ALL")
        self.assertTrue(s["transitions_T0_T1"]["C1_geneva_ddimer|PE_POS"]["structural"].startswith("STRUCTURAL_T0_ROW"))
        self.assertEqual(s["structural"]["violations"], [])


class G2_StructuralCellTags(unittest.TestCase):
    def test_c1_t0_tags_structural(self):
        """기대: HR 118 PE_POS 에서 C1 T0(ALWAYS HOLD)이 낸 F2 INPUT_UNUSED 태그는 구조 태그, T1 의 같은 태그는 관측."""
        ai = build([V(1, "HR", "118", "bpm")])
        r = B.baseline_c1(ai, False)
        tags = F.tag(ai, r, "PE_POS")
        f2 = [t for t in tags if t.code == "F2"]
        self.assertEqual([t.subtype for t in f2], ["INPUT_UNUSED"])
        tup = (f2[0].code, f2[0].status, f2[0].subtype)
        self.assertTrue(P.is_structural_tag("C1_geneva_ddimer", "T0", tup))
        self.assertFalse(P.is_structural_tag("C1_geneva_ddimer", "T1", tup))
        self.assertTrue(P.is_structural_tag("B_hybrid_WD", "T1", ("F1", "CONFIRMED", "")))


class G3_F7Split(unittest.TestCase):
    def test_mapping_split(self):
        """기대: SpO2 86 + 호흡곤란 + 65세 초과 PE_POS 에서 A 는 F1 CONFIRMED + F7 NO_HPO_MAPPING(AGE_OVER_65, 구조 태그).
        일반 흉통(HP 매핑 있음·간선 없음)은 F7 MAPPED_NO_EDGE(관측)."""
        ai = build([V(1, "SPO2", "86", "%"), R(2, "CC_DYSPNEA", value_category="PRESENT", available_at="2100-01-01T10:00"),
                    R(3, "AGE_OVER_65", value_category="PRESENT", available_at="2100-01-01T08:00")])
        r = B.baseline_a(ai)
        f7 = {t.subtype: t for t in F.tag(ai, r, "PE_POS") if t.code == "F7"}
        self.assertIn("NO_HPO_MAPPING", f7)
        self.assertNotIn("MAPPED_NO_EDGE", f7)
        self.assertTrue(P.is_structural_tag("A_assess_working_dx", "T1", ("F7", "CONFIRMED", "NO_HPO_MAPPING")))
        ai2 = build([R(1, "CC_CHEST_PAIN", value_category="PRESENT", available_at="2100-01-01T10:00"),
                     R(2, "CC_DYSPNEA", value_category="PRESENT", available_at="2100-01-01T10:00")])
        f7b = {t.subtype for t in F.tag(ai2, B.baseline_a(ai2), "PE_POS") if t.code == "F7"}
        self.assertIn("MAPPED_NO_EDGE", f7b)
        self.assertFalse(P.is_structural_tag("A_assess_working_dx", "T1", ("F7", "CONFIRMED", "MAPPED_NO_EDGE")))
        with self.assertRaises(ValueError):
            F.FailureTag("F2", "CONFIRMED", "x", "MAPPED_NO_EDGE")


class G4_Plausibility(unittest.TestCase):
    def test_worst_ignores_implausible(self):
        """기대: SpO2 0(입력 오류) + 92 → WORST 는 92(음성), 감사 n_implausible_values=1. 범위 안 값이 없으면(HR 0 만) INDETERMINATE(IMPLAUSIBLE_VALUE), 값 None."""
        ai = build([V(1, "SPO2", "0", "%"), V(2, "SPO2", "92", "%", "2100-01-01T10:10")])
        self.assertEqual((ai.items["SPO2"].value, ai.state("SPO2")), ("92", "CONFIRMED_NEGATIVE"))
        self.assertEqual(ai.audit["n_implausible_values"], 1)
        bad = build([V(1, "HR", "0", "bpm")])
        self.assertEqual((bad.state("HR"), bad.items["HR"].value), ("INDETERMINATE", None))
        self.assertIn("IMPLAUSIBLE_VALUE", bad.items["HR"].reasons)
        self.assertIn("HR", B.baseline_c1(bad, True).detail["unknown_items"])

    def test_last_also_filtered(self):
        """기대: LAST 민감도도 같은 범위 적용 — 마지막 HR 350(범위 밖)은 버리고 그 전 110(양성) 사용. 경계값 300·20 은 범위 안."""
        ai = build([V(1, "HR", "110", "bpm"), V(2, "HR", "350", "bpm", "2100-01-01T10:30")], vital_rule="LAST")
        self.assertEqual(ai.items["HR"].value, "110")
        self.assertEqual(build([V(1, "HR", "300", "bpm")]).items["HR"].value, "300")
        self.assertEqual(build([V(1, "RR", "4", "insp/min")]).state("RR"), "CONFIRMED_NEGATIVE")


class G5_Privacy(unittest.TestCase):
    def test_flow_group_masking(self):
        """기대: 합계 120 = 구성 115 + 5 → 묶음 전체(합계 포함) MASKED. 봉인 전용 키(refaudit·type_of_pe·labevents) 공개 제외.
        양성 16 중 아분절 단독 10(차 6) → 아분절·양성 모두 MASKED."""
        flow = {"dev_ed_visits_prior_copd_strict": 120, "visit_status:PE_NEG": 115, "visit_status:PE_POS": 5, "refaudit:a_x": 3,
                "type_of_pe:acute": 40, "labevents_malformed_rows": 0, "patients_PE_POS": 16, "patients_PE_POS_subsegmental_only": 10,
                "extpe_rows_discarded_test_split": 9000}
        pub = P.public_flow(flow)
        self.assertEqual({pub[k] for k in ("dev_ed_visits_prior_copd_strict", "visit_status:PE_NEG", "visit_status:PE_POS")}, {P.MASK})
        self.assertFalse(any(k.startswith(("refaudit:", "type_of_pe:", "labevents_")) for k in pub))
        self.assertEqual((pub["patients_PE_POS"], pub["patients_PE_POS_subsegmental_only"]), (P.MASK, P.MASK))
        self.assertEqual(pub["extpe_rows_discarded_test_split"], 9000)

    def fake(self, label, exac, tag=None, sex="F", hours=3.0):
        r = [{"baseline": "A_assess_working_dx", "decision": "SIGNAL", "tags": [tag] if tag else []}]
        tp = {"states": {}, "concept_states": {}, "audit": {}, "results": r}
        return {"label": label, "exac_subgroup": exac, "timepoints": {"T0": tp, "T1": tp}, "confounders": {"sex": sex, "hours_arrival_to_T1": hours}}

    def test_subgroup_difference_tags_confounders(self):
        """기대: PE_NEG 25(EXAC 20) 모두 F5 태그·여성 → 판정행은 차 5 라 EXAC MASKED, 태그·교락 범주도 EXAC·PE_NEG 쪽 차감 가림.
        공개 사분위는 구간 문자열(예 '3-4'), 정확값 아님."""
        tag = ("F5", "CONFIRMED", "")
        ev = [self.fake("PE_NEG", True, tag, hours=3.4)] * 20 + [self.fake("PE_NEG", False, tag, hours=3.6)] * 5
        pub = P.public_aggregate(ev)
        tg = pub["tags_observed"]["T1"]
        self.assertEqual(tg["A_assess_working_dx|PE_NEG_EXAC|F5|CONFIRMED|"], P.MASK)
        self.assertEqual(tg["A_assess_working_dx|PE_NEG|F5|CONFIRMED|"], P.MASK)
        cat = pub["confounders"]["categorical"]
        self.assertEqual(set(cat["PE_NEG_EXAC|sex"].values()), {P.MASK})
        self.assertEqual(set(cat["PE_NEG|sex"].values()), {P.MASK})
        q = pub["confounders"]["continuous"]["PE_NEG|hours_arrival_to_T1"]
        self.assertEqual((q["median"], q["unit"]), ("3-4", "h"))

    def test_quantile_method_nearest_rank(self):
        """기대: 최근접 순위 사분위 — [1..10] 은 중앙값 round(0.5·9)=4 번째(0부터) → 5."""
        self.assertEqual(P._quantiles(list(range(1, 11)))["median"], 5)


class G6_ReferenceAudit(unittest.TestCase):
    def test_same_visit_pos_after_24h_flag(self):
        """기대: index 음성(2h) + 같은 방문 30h 양성 → PE_NEG 이며 same_visit_pos_after_24h=True(라벨 불변, 감사만)."""
        i0 = datetime(2100, 1, 1, 8)
        r = P.classify_visit(i0, None, [(i0 + timedelta(hours=2), i0 + timedelta(hours=3), "negative"),
                                        (i0 + timedelta(hours=30), i0 + timedelta(hours=31), "acute")])
        self.assertEqual((r["status"], r["same_visit_pos_after_24h"]), ("PE_NEG", True))

    def test_pe_code_helper_and_dup_confounder(self):
        """기대: is_pe 는 I26*·4151* 만(감사 전용). index CTPA 중복 수가 교락 범주에 포함."""
        self.assertTrue(P.is_pe("I2699", "10"))
        self.assertTrue(P.is_pe("41519", "9"))
        self.assertFalse(P.is_pe("I27", "10"))
        self.assertIn("n_dup_ctpa_at_index", P.CONF_CATEGORICAL)


class G7_LoaderRealisticC1AndJoins(unittest.TestCase):
    def test_c1_no_signal_impossible_with_loader_like_input(self):
        """기대: 로더처럼 과거력·객혈은 PRESENT 만(부재 = NO_RECORD), 나이 ABSENT·HR 60·D-dimer 정상이어도 C1 = HOLD(HIGH 가능).
        사전 등록 FORBIDDEN(C1, NO_SIGNAL) 근거."""
        ai = build([R(1, "AGE_OVER_65", value_category="ABSENT", available_at="2100-01-01T08:00"), V(2, "HR", "60", "bpm"),
                    R(3, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="1", unit="x", value_category="NORMAL")])
        r = B.baseline_c1(ai, True)
        self.assertEqual(r.decision, "HOLD")
        self.assertIn("HIGH", r.detail["possible_categories"])
        self.assertTrue(P.is_structural_cell("C1_geneva_ddimer", "T1", "NO_SIGNAL"))

    def test_join_helpers(self):
        """기대: prior_available 은 엄격 '<'(같은 시각 제외), earliest/latest 선택. visit_end 는 늦은 쪽. in_window 경계 포함."""
        t = datetime(2100, 1, 10)
        e = [(datetime(2100, 1, 1), "adm", [("J449", "10")]), (datetime(2100, 1, 5), "ed", [("J441", "10")]), (t, "adm", [("J44", "10")])]
        self.assertEqual(P.prior_available(e, t, P.is_copd), datetime(2100, 1, 1))
        self.assertEqual(P.prior_available(e, t, P.is_copd, latest=True), datetime(2100, 1, 5))
        self.assertIsNone(P.prior_available(e, datetime(2100, 1, 1), P.is_copd))
        self.assertEqual(P.visit_end(t, t + timedelta(days=2)), t + timedelta(days=2))
        self.assertEqual(P.visit_end(None, t), t)
        self.assertTrue(P.in_window(t, t, t))
        self.assertFalse(P.in_window(None, t, t))


if __name__ == "__main__":
    unittest.main()

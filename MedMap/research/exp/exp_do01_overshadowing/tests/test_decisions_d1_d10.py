"""사용자 결정 D1~D10(2026-11-23) 반영 검증 15종. 합성 데이터만. 각 테스트 docstring 에 기대 결과를 먼저 적는다."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asof_adapter as A  # noqa: E402
import do01_baselines as B  # noqa: E402
import run_dev_pilot as P  # noqa: E402

H = (A.Hypothesis("COPD exacerbation", "EXPERIMENTAL_ASSIGNED"),)
I0 = datetime(2100, 1, 1, 8, 0)                       # 가명 이동 시각(시간대 없음, 로더와 같은 형식)
U = timezone.utc


def R(i, c, **k):
    return dict(case_key="S1", row_id=str(i), concept=c, **k)


def build(rows, t="2100-01-01T11:00", **kw):
    return A.build_asof("S1", rows, t, H, **kw)


def ct(hours, label, store_lag_min=30):
    t = I0 + timedelta(hours=hours)
    return (t, t + timedelta(minutes=store_lag_min), label)


class T01_Window24h(unittest.TestCase):
    def test_boundary(self):
        """기대: 도착 후 정확히 24h 시행 CTPA 는 포함(PE_POS), 24h+1초는 제외(excluded_first_ctpa_after_24h)."""
        on = P.classify_visit(I0, I0 + timedelta(hours=2), [ct(24, "acute")])
        self.assertEqual(on["status"], "PE_POS")
        late = (I0 + timedelta(hours=24, seconds=1), I0 + timedelta(hours=25), "acute")
        self.assertEqual(P.classify_visit(I0, I0 + timedelta(hours=2), [late])["status"], "excluded_first_ctpa_after_24h")
        self.assertEqual(P.classify_visit(I0, None, [])["status"], "no_ctpa_in_visit")

    def test_location_confounder(self):
        """기대: ED 퇴실 전 CTPA = ED_STAY, 퇴실 후(입원 중) = AFTER_ED_DEPARTURE. 위치는 기록만 하고 제외 사유 아님."""
        self.assertEqual(P.classify_visit(I0, I0 + timedelta(hours=5), [ct(3, "negative")])["ctpa_location"], "ED_STAY")
        r = P.classify_visit(I0, I0 + timedelta(hours=5), [ct(10, "negative")])
        self.assertEqual((r["status"], r["ctpa_location"]), ("PE_NEG", "AFTER_ED_DEPARTURE"))


class T02_FirstNegLaterPos(unittest.TestCase):
    def test_discordant(self):
        """기대: 첫 CTPA 음성 → 같은 24h 창 안 이후 양성 = DISCORDANT_FIRST_NEG_LATER_POS. 환자 선택에서 PE_POS·PE_NEG 어느 쪽도 아님.
        창 밖(30h) 이후 양성은 불일치가 아니라 PE_NEG."""
        d = P.classify_visit(I0, None, [ct(2, "negative"), ct(20, "acute")])
        self.assertEqual(d["status"], "DISCORDANT_FIRST_NEG_LATER_POS")
        self.assertEqual(P.classify_visit(I0, None, [ct(2, "negative"), ct(30, "acute")])["status"], "PE_NEG")
        chosen, stat = P.choose_visits([{"subject": "s", "intime": I0, **d}])
        self.assertEqual(chosen, [])
        self.assertEqual(stat.get("patients_only_discordant"), 1)


class T03_TimeBeforeAfter(unittest.TestCase):
    def test_available_exactly_at_T_vs_after(self):
        """기대: 이용 가능 시각 = T 인 결과는 사용(CONFIRMED_*), T+1초는 RESULT_PENDING(시행은 T 전)."""
        rows = [R(1, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T11:00", value="1", unit="x", value_category="ABNORMAL")]
        self.assertEqual(build(rows).state("DDIMER"), "CONFIRMED_POSITIVE")
        rows[0]["available_at"] = "2100-01-01T11:00:01"
        self.assertEqual(build(rows).state("DDIMER"), "RESULT_PENDING")

    def test_T0_T1_in_evaluate_case(self):
        """기대: T0(도착+60분)에는 90분에 나온 D-dimer 가 대기, T1(CTPA 직전)에는 사용 가능. T0_equals_T1=False."""
        c = P.synthetic_cases()[1]
        e = P.evaluate_case(c)
        self.assertEqual(e["timepoints"]["T0"]["concept_states"]["DDIMER"], "RESULT_PENDING")
        self.assertEqual(e["timepoints"]["T1"]["concept_states"]["DDIMER"], "CONFIRMED_POSITIVE")
        self.assertFalse(e["confounders"]["T0_equals_T1"])
        self.assertTrue(e["confounders"]["ddimer_result_available_at_T1"])


class T04_NotPerformed(unittest.TestCase):
    def test_not_performed_not_negative(self):
        """기대: D-dimer 기록 없음 = NOT_PERFORMED. C1 은 NO_SIGNAL 이 아니라 HOLD(DDIMER_NOT_AVAILABLE)."""
        ai = build([])
        self.assertEqual(ai.state("DDIMER"), "NOT_PERFORMED")
        r = B.baseline_c1(ai, True)
        self.assertEqual(r.decision, "HOLD")
        self.assertIn("DDIMER_NOT_AVAILABLE:NOT_PERFORMED", r.reasons)


class T05_Pending(unittest.TestCase):
    def test_pending(self):
        """기대: 오더만 있고 결과 없음 = RESULT_PENDING, graph_engine 입력에서는 NOT_TESTED(음성 아님)."""
        ai = build([R(1, "SPO2", ordered_at="2100-01-01T10:00")])
        self.assertEqual(ai.state("SPO2"), "RESULT_PENDING")
        st = {o.node_id: o.status.value for o in A.to_patient_record(ai).all_records()}
        self.assertEqual(st.get("HP:0012418"), "NOT_TESTED")


class T06_Unknown(unittest.TestCase):
    def test_unrecorded_symptom(self):
        """기대: 주호소 핵심어 없음 = NO_RECORD. graph_engine 기록을 만들지 않음(NOT_RECORDED 기본). A 는 근거 0 → HOLD."""
        ai = build([])
        self.assertEqual(ai.state("CC_HEMOPTYSIS"), "NO_RECORD")
        self.assertEqual(A.to_patient_record(ai).all_records(), [])
        self.assertEqual(B.baseline_a(ai).decision, "HOLD")


class T07_WeakenVsHold(unittest.TestCase):
    def test_probe_decision_mapping(self):
        """기대: WEAKEN → RULE_OUT_DIRECTION, INSUFFICIENT/NO_DIRECTION → HOLD(STRUCTURAL_NO_SUPPORT_PATH_BEFORE_CTPA), 입력 없음 → HOLD(NO_INPUT),
        SUPPORT → SIGNAL. 네 범주는 상호 배타."""
        self.assertEqual(B.probe_decision({"WEAKEN"}, True)[0], "RULE_OUT_DIRECTION")
        d, why = B.probe_decision({"INSUFFICIENT_EVIDENCE"}, True)
        self.assertEqual(d, "HOLD")
        self.assertIn("STRUCTURAL_NO_SUPPORT_PATH_BEFORE_CTPA", why)
        self.assertEqual(B.probe_decision(set(), False), ("HOLD", ("NO_PE_RELATED_INPUT_AVAILABLE",)))
        self.assertEqual(B.probe_decision({"SUPPORT", "WEAKEN"}, True)[0], "SIGNAL")
        self.assertEqual(B.DECISIONS, ("SIGNAL", "NO_SIGNAL", "RULE_OUT_DIRECTION", "HOLD"))

    def test_denominator_includes_hold_and_rule_out_structural(self):
        """기대(2차 gate 반영): 봉인 CI 분모 = 군 전체(HOLD 포함), 네 범주 합 = n. RULE_OUT_DIRECTION 칸은 모든 기준선에서 구조 칸(CI 미산출).
        D-dimer 프로브는 ALWAYS HOLD 구조 칸이라 관측표·CI 에 없음."""
        def ev(d):
            r = [{"baseline": "A_assess_working_dx", "decision": d, "tags": []}, {"baseline": B.B_PROBE_ID, "decision": "HOLD", "tags": []}]
            tp = {"states": {}, "concept_states": {}, "audit": {}, "results": r}
            return {"label": "PE_NEG", "exac_subgroup": False, "timepoints": {"T0": tp, "T1": tp}}
        evs = [ev("SIGNAL")] * 4 + [ev("HOLD")] * 8
        s = P.sealed_aggregate(evs)
        c = s["wilson_ci_95"]["T1"]["A_assess_working_dx|PE_NEG|SIGNAL"]
        self.assertEqual((c["k"], c["n"]), (4, 12))
        self.assertNotIn("A_assess_working_dx|PE_NEG|RULE_OUT_DIRECTION", s["wilson_ci_95"]["T1"])
        self.assertFalse(any(k.startswith(B.B_PROBE_ID) for k in s["wilson_ci_95"]["T1"]))
        self.assertFalse(any(k.startswith(B.B_PROBE_ID) for k in s["decisions_observed"]["T1"]))
        tot = sum(v for k, v in {**s["decisions_observed"]["T1"], **s["decisions_structural"]["T1"]}.items() if k.startswith("A_assess_working_dx|PE_NEG|"))
        self.assertEqual(tot, 12)
        for b in ("A_assess_working_dx", "C1_geneva_ddimer", "C2_copd_pe_predictors", B.B_PROBE_ID, "B_hybrid_WD"):
            self.assertTrue(P.is_structural_cell(b, "T1", "RULE_OUT_DIRECTION"), b)


class T08_HpoVsRR30(unittest.TestCase):
    def test_separation(self):
        """기대: RR 25 → 어댑터 RR = CONFIRMED_POSITIVE(HPO comment >20), A 빈호흡 입력 POSITIVE.
        C2 '호흡수 ≥30'은 음성(→ 다른 예측인자 미확인이라 HOLD). A 민감도(≥30)에서는 빈호흡 NEGATIVE."""
        ai = build([R(1, "RR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="25", unit="insp/min")])
        self.assertEqual(ai.state("RR"), "CONFIRMED_POSITIVE")
        main = {o.node_id: o.status.value for o in A.to_patient_record(ai).all_records()}
        sens = {o.node_id: o.status.value for o in A.to_patient_record(ai, A.SENS_TACHYPNEA_CUTOFF).all_records()}
        self.assertEqual(main["HP:0002789"], "POSITIVE")
        self.assertEqual(sens["HP:0002789"], "NEGATIVE")
        c2 = B.baseline_c2(ai)
        self.assertEqual(c2.detail["predictors"]["RR_GE_30"], "CONFIRMED_NEGATIVE")
        self.assertEqual(c2.decision, "HOLD")
        self.assertIn("HPO_HP:0002789", A.CUTOFF_SOURCE["RR"])


class T09_WorstVsLast(unittest.TestCase):
    def test_worst_and_last(self):
        """기대: HR 130(10:00)→90(10:30), SpO2 85→95 일 때 WORST(주) = HR 130 양성·SpO2 85 양성, LAST(민감도) = HR 90 음성·SpO2 95 음성.
        T 이후 관측(HR 150, 11:30)은 어느 규칙에서도 쓰지 않음."""
        rows = [R(1, "HR", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="130", unit="bpm"),
                R(2, "HR", performed_at="2100-01-01T10:30", available_at="2100-01-01T10:30", value="90", unit="bpm"),
                R(3, "HR", performed_at="2100-01-01T11:30", available_at="2100-01-01T11:30", value="150", unit="bpm"),
                R(4, "SPO2", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:00", value="85", unit="%"),
                R(5, "SPO2", performed_at="2100-01-01T10:30", available_at="2100-01-01T10:30", value="95", unit="%")]
        w, la = build(rows, vital_rule="WORST"), build(rows, vital_rule="LAST")
        self.assertEqual((w.items["HR"].value, w.state("HR"), w.items["SPO2"].value, w.state("SPO2")), ("130", "CONFIRMED_POSITIVE", "85", "CONFIRMED_POSITIVE"))
        self.assertEqual((la.items["HR"].value, la.state("HR"), la.items["SPO2"].value, la.state("SPO2")), ("90", "CONFIRMED_NEGATIVE", "95", "CONFIRMED_NEGATIVE"))
        with self.assertRaises(A.AdapterError):
            build(rows, vital_rule="MEAN")


class T10_RepeatVisits(unittest.TestCase):
    def test_choose(self):
        """기대: 같은 환자 음성(1월)·양성(3월)·음성(5월) 방문 → 첫 양성(3월) 선택, 이전 방문 1개, 양성·음성 둘 다 있음,
        양성 전 음성 CTPA 방문 있음. 양성 없는 환자는 첫 음성 선택."""
        base = {"status": "PE_NEG"}
        vs = [{"subject": "a", "intime": datetime(2100, 1, 1), **base}, {"subject": "a", "intime": datetime(2100, 3, 1), "status": "PE_POS"},
              {"subject": "a", "intime": datetime(2100, 5, 1), **base}, {"subject": "b", "intime": datetime(2100, 2, 1), **base},
              {"subject": "b", "intime": datetime(2100, 4, 1), **base}]
        chosen, stat = P.choose_visits(vs)
        a = next(c for c in chosen if c["subject"] == "a")
        b = next(c for c in chosen if c["subject"] == "b")
        self.assertEqual((a["status"], a["intime"].month), ("PE_POS", 3))
        self.assertEqual(a["selection"], {"patient_has_pos_and_neg_visits": True, "neg_ctpa_visit_before_chosen_pos": True,
                                          "patient_has_discordant_visit": False, "n_eligible_visits_before_chosen": 1})
        self.assertEqual((b["status"], b["intime"].month), ("PE_NEG", 2))
        self.assertEqual(stat["patients_with_pos_and_neg_visits"], 1)


class T11_DuplicateCTPA(unittest.TestCase):
    def test_duplicates(self):
        """기대: 같은 시각 같은 라벨 CTPA 2건 = 한 묶음(PE_POS, n_dup_at_index=1). 같은 시각 양성+음성 = 충돌 제외.
        acute+subsegmental 동시 = ACUTE_INCLUDED, subsegmental 단독 = SUBSEGMENTAL_ONLY(D10 하위 수·민감도용)."""
        d = P.classify_visit(I0, None, [ct(2, "acute"), ct(2, "acute")])
        self.assertEqual((d["status"], d["n_dup_at_index"]), ("PE_POS", 1))
        self.assertEqual(P.classify_visit(I0, None, [ct(2, "acute"), ct(2, "negative")])["status"], "excluded_index_ctpa_conflicting_duplicate")
        self.assertEqual(P.classify_visit(I0, None, [ct(2, "acute"), ct(2, "subsegmental")])["label_subtype"], "ACUTE_INCLUDED")
        self.assertEqual(P.classify_visit(I0, None, [ct(2, "subsegmental")])["label_subtype"], "SUBSEGMENTAL_ONLY")
        self.assertEqual(P.classify_visit(I0, None, [ct(2, "chronic")])["status"], "excluded_index_chronic_or_equivocal")

    def test_subsegmental_sensitivity(self):
        """기대: 봉인 민감도 sens_exclude_subsegmental 은 아분절 단독 양성 사례를 빼고 집계(제외 수 기록)."""
        cs = P.synthetic_cases()
        cs[0]["label_subtype"] = "SUBSEGMENTAL_ONLY"
        s = P.sealed_aggregate([P.evaluate_case(c) for c in cs])
        x = s["sensitivity"]["sens_exclude_subsegmental"]
        self.assertEqual((x["n_excluded_subsegmental_only"], x["n_cases"]["PE_POS"]), (1, 1))


class T12_ReferenceLeak(unittest.TestCase):
    def test_reference_rows_never_input(self):
        """기대: CTPA·EXTPE_LABEL 행이 들어와도 입력 개념에 없음. 참조 결과 이용 가능 시각 이후 T 는 거부.
        입력 개념에 이번 방문 퇴원 진단(악화 코드) 개념이 없음."""
        rows = [R(1, "CTPA", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:40", value_category="POSITIVE"),
                R(2, "EXTPE_LABEL", available_at="2100-01-01T10:40", value_category="POSITIVE")]
        ai = A.build_asof("S1", rows, "2100-01-01T09:59:59", H, reference_available_at="2100-01-01T10:40")
        self.assertFalse({"CTPA", "EXTPE_LABEL"} & set(ai.items))
        self.assertEqual(ai.audit["n_reference_rows_blocked"], 2)
        with self.assertRaises(A.AdapterError):
            A.build_asof("S1", rows, "2100-01-01T10:40", H, reference_available_at="2100-01-01T10:40")
        self.assertFalse(any("EXAC" in c or "DISCHARGE" in c for c in A.CONCEPTS))


class T13_StructuralSignal(unittest.TestCase):
    def test_probe_never_signal(self):
        """기대: D-dimer 제한 프로브는 D-dimer 상승·정상·미시행 어느 경우에도 SIGNAL 아님(구조적). structural_note 존재.
        사전 등록 구조 칸 검사기는 위반을 잡는다(가짜 B_WD SIGNAL 1건 → 위반 1)."""
        for cat in ("ABNORMAL", "NORMAL", None):
            rows = [] if cat is None else [R(1, "DDIMER", performed_at="2100-01-01T10:00", available_at="2100-01-01T10:30", value="1", unit="x",
                                             value_category=cat)]
            _, pr = B.baseline_b(build(rows))
            self.assertNotEqual(pr.decision, "SIGNAL")
            self.assertEqual(pr.baseline, B.B_PROBE_ID)
            self.assertIn("구조적", pr.detail["structural_note"])
        self.assertEqual(B.structural_violations({("B_hybrid_WD", "T1", "HOLD"): 5}), [])
        self.assertEqual(len(B.structural_violations({("B_hybrid_WD", "T1", "SIGNAL"): 1})), 1)
        self.assertEqual(len(B.structural_violations({("C1_geneva_ddimer", "T0", "SIGNAL"): 1})), 1)
        bad_c1 = B.BaselineResult("C1_geneva_ddimer", "NO_SIGNAL", detail={"ddimer_state": "NOT_PERFORMED", "possible_categories": ("HIGH",)})
        self.assertFalse(B.c1_no_signal_condition_ok(bad_c1))           # C1 조건 위반 검출
        self.assertTrue(B.c1_no_signal_condition_ok(B.BaselineResult("A_assess_working_dx", "NO_SIGNAL")))   # 다른 기준선은 대상 아님
        self.assertTrue(P.is_structural_cell(B.B_PROBE_ID, "T1", "SIGNAL"))
        self.assertFalse(P.is_structural_cell("A_assess_working_dx", "T1", "SIGNAL"))

    def test_dryrun_no_violations_and_split(self):
        """기대: 합성 dry-run 의 구조 칸 위반 0, C1 NO_SIGNAL 조건 위반 0, B_WD 칸은 관측표가 아니라 구조표에만 있음."""
        s = P.sealed_aggregate([P.evaluate_case(c) for c in P.synthetic_cases()])
        self.assertEqual(s["structural"]["violations"], [])
        self.assertEqual(s["structural"]["c1_no_signal_condition_violations"], 0)
        self.assertFalse(any(k.startswith("B_hybrid_WD|") for k in s["decisions_observed"]["T1"]))
        self.assertTrue(any(k.startswith("B_hybrid_WD|") for k in s["decisions_structural"]["T1"]))


class T14_CodeNotConfirmation(unittest.TestCase):
    def test_exac_code_only_subgroup(self):
        """기대: 악화 청구 코드(exac_subgroup)는 판정에 영향 없음 — 같은 행으로 exac True/False 를 돌리면 기준선 결과가 같고 군 표시만 다름.
        과거 진단 코드 부재는 NO_RECORD(음성 아님)."""
        c = P.synthetic_cases()[2]
        e1 = P.evaluate_case({**c, "exac_subgroup": True})
        e2 = P.evaluate_case({**c, "exac_subgroup": False})
        self.assertEqual(e1["timepoints"]["T1"]["results"], e2["timepoints"]["T1"]["results"])
        self.assertEqual(P._groups(e1), ["PE_NEG", "PE_NEG_EXAC"])
        self.assertEqual(P._groups(e2), ["PE_NEG"])
        self.assertEqual(build([]).state("HX_VTE"), "NO_RECORD")
        self.assertFalse(P.is_copd_exac("J449", "10"))          # J44.9(악화 아님) ≠ 악화 코드
        self.assertTrue(P.is_copd_exac("J441", "10"))


class T15_SmallCell(unittest.TestCase):
    def fake(self, label, d, exac=False):
        r = [{"baseline": "A_assess_working_dx", "decision": d, "tags": []}]
        tp = {"states": {}, "concept_states": {}, "audit": {}, "results": r}
        return {"label": label, "exac_subgroup": exac, "timepoints": {"T0": tp, "T1": tp},
                "confounders": {"sex": "F" if len(label) % 2 else "M", "hours_arrival_to_T1": 3.0}}

    def test_no_reconstruction(self):
        """기대: PE_POS 16명 = SIGNAL 7 + HOLD 9 → 행 전체 MASKED(n=16 이 공개돼도 역산 불가).
        PE_NEG 20 = SIGNAL 20, PE_NEG_EXAC 15 → 차 5 라 EXAC n·행 MASKED. 교락 범주 행도 1~9 있으면 전체 MASKED."""
        ev = [self.fake("PE_POS", "SIGNAL")] * 7 + [self.fake("PE_POS", "HOLD")] * 9 + [self.fake("PE_NEG", "SIGNAL", True)] * 15 + \
             [self.fake("PE_NEG", "SIGNAL")] * 5
        pub = P.public_aggregate(ev)
        allc = {**pub["decisions_observed"]["T1"], **pub["decisions_structural"]["T1"]}
        self.assertEqual({allc[f"A_assess_working_dx|PE_POS|{d}"] for d in P.DEC}, {P.MASK})
        self.assertEqual(pub["n_cases"]["PE_NEG_EXAC"], P.MASK)
        self.assertEqual({allc[f"A_assess_working_dx|PE_NEG_EXAC|{d}"] for d in P.DEC}, {P.MASK})
        self.assertEqual(allc["A_assess_working_dx|PE_NEG|SIGNAL"], 20)
        self.assertEqual(pub["confounders"]["continuous"]["PE_NEG_EXAC|hours_arrival_to_T1"], P.MASK)
        txt = str(pub)
        self.assertNotIn("case_", txt)                          # 사례 키·식별정보 없음


if __name__ == "__main__":
    unittest.main()

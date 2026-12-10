"""합성 단위 테스트(환자 자료 없음): 2단계 분류 규칙, 3단계 지표·분할·누수 점검."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import er2_coverage as C  # noqa: E402
import er3_eval as E  # noqa: E402
from er_common import mask_dist, mask_small, norm, pc  # noqa: E402


class TestCoverage(unittest.TestCase):
    def test_candidate_levels_are_separate(self):
        pe = C.classify_candidate("Pulmonary embolism")
        self.assertTrue(pe["recognized"] and pe["disease_concept"] and pe["has_relation_node"])
        mi = C.classify_candidate("NSTEMI")
        self.assertTrue(mi["disease_concept"])
        self.assertFalse(mi["has_relation_node"])                     # 개념은 있으나 방향 관계 없음
        pn = C.classify_candidate("Pneumonia")
        self.assertTrue(pn["recognized"])                              # 표현형 용어로는 알아봄
        self.assertFalse(pn["disease_concept"])                        # 질환 개념 아님 → 3수준으로 올리지 않음
        ab = C.classify_candidate("PE")
        self.assertFalse(ab["disease_concept"])                        # 맥락 없는 약어는 연결하지 않음
        self.assertTrue(ab["fail"].startswith("SUPPORTED_DISEASE_ABBREVIATION"))
        self.assertTrue(C.classify_candidate("CHF")["fail"].startswith("OTHER_ABBREVIATION"))          # 미지원 약어를 '지원 질환 약어'로 세지 않음
        self.assertEqual(C.classify_candidate("Cerebral infarction")["fail"], "UNSUPPORTED_DISEASE")     # 뇌경색 ≠ 지원 질환의 다른 표현
        self.assertNotIn("SUPPORTED_DISEASE", C.classify_candidate("Fat embolism")["fail"].replace("UNSUPPORTED_DISEASE", ""))   # 지방색전 ≠ 지원 질환의 다른 표현
        self.assertNotIn("OTHER_EXPRESSION", C.classify_candidate("Ludwig's angina")["fail"])               # 목 감염 ≠ 협심증
        st = C.classify_candidate("Acute myocardial injury")
        self.assertFalse(st["disease_concept"])                        # 상태 개념은 질환 개념으로 세지 않음
        self.assertTrue(st["fail"].startswith("STATE_CONCEPT_ONLY"))
        self.assertFalse(C.classify_candidate("zzqx syndrome")["recognized"])

    def test_evidence_does_not_turn_unknown_into_negative(self):
        pend = C.classify_evidence("CT pulmonary angiogram is pending.")
        self.assertNotIn("CTPA_NORMAL", pend["findings"])
        neg = C.classify_evidence("CT pulmonary angiogram shows no pulmonary embolism.")
        self.assertIn("CTPA_NORMAL", neg["findings"])
        num = C.classify_evidence("Troponin T 45 ng/L.")
        self.assertTrue(num["numeric"] and num["unit"])
        self.assertFalse(C.classify_evidence("Qwerty asdf zxcv.")["extracted"])

    def test_relation_never_verified_and_no_direction(self):
        c, e = C.classify_candidate("Pulmonary embolism"), C.classify_evidence("CT pulmonary angiogram shows no pulmonary embolism.")
        rel = C.relation_status(c, e)
        self.assertEqual(rel["status"], "UNVALIDATED_RELATION")       # 출처 문구 확인 ≠ 전문의 검증
        self.assertTrue(rel["graph_equals_flat"])
        r = C.row_result("LINKED", c, e, rel)
        self.assertFalse(r["E_clinician_verified_relation"] or r["G_direction_generated"])
        self.assertEqual(r["hold_reason"], "관계 미검증")
        self.assertIn("0점", r["medmap_output"])
        self.assertEqual(C.relation_status(C.classify_candidate("Pneumonia"), e)["status"], "UNMAPPED")
        self.assertEqual(C.relation_status(c, C.classify_evidence("Fever present."))["status"], "NO_RELATION")
        self.assertEqual(C.row_result("UNRESOLVED_DIFFERENTIAL", c, e, rel)["hold_reason"], "평가 행 연결 실패")
        num = C.relation_status(c, C.classify_evidence("Troponin T 45 ng/L."))
        self.assertEqual(num["status"], "NO_RESULT_STATE")            # 수치만 추출 → 관계 부재가 아니라 결과 상태 미추출
        self.assertTrue(C.row_result("LINKED", c, C.classify_evidence("Troponin T 45 ng/L."), num)["hold_reason"].startswith("결과 상태 미추출"))
        self.assertEqual(C.relation_status(c, C.classify_evidence("Qwerty asdf zxcv."))["status"], "UNMAPPED")
        cough = C.classify_evidence("Hemoptysis present.")
        rr = C.row_result("LINKED", c, cough, C.relation_status(c, cough))
        self.assertFalse(rr["D_directional_relation_exists"])         # 표시 전용 연관은 D 로 세지 않음(D′ 로 분리)

    def test_funnel_denominators(self):
        import polars as pl
        rows = [dict(zip(C.FUNNEL, v)) for v in ([1, 1, 1, 1, 1, 0, 0, 0], [1, 1, 1, 1, 0, 0, 0, 0], [1, 1, 0, 1, 0, 0, 0, 0], [0, 1, 1, 1, 1, 0, 0, 0])]
        f = C.funnel_table(pl.DataFrame(rows).cast(pl.Boolean))
        self.assertEqual([f[k]["rows_passing_all_previous_and_this"] for k in C.FUNNEL], [3, 3, 2, 2, 1, 0, 0, 0])
        self.assertEqual((f["B2_candidate_disease_concept"]["rows_passing_this_alone"], f["D_directional_relation_exists"]["rows_passing_this_alone"]), (3, 2))
        self.assertIsNone(f["G_direction_generated"]["pct_of_previous_stage"])
        self.assertEqual(C.bottleneck(f, 4)["stage"], "D_directional_relation_exists")                   # 2→1 (50%) 가 최저

    def test_bottleneck_uses_raw_counts(self):
        import polars as pl
        # 1000행: A 에서 5행만 탈락(가림 대상), B1 전부 통과, B2 에서 절반 탈락, D 통과 0
        rows = [dict(zip(C.FUNNEL, [i >= 5, True, i % 2 == 0, True, False, False, False, False])) for i in range(1000)]
        f = C.funnel_table(pl.DataFrame(rows))
        self.assertEqual(f["A_linked"]["pct_of_previous_stage"], "<10건")                                # 공개 비율은 가려지지만
        b = C.bottleneck(f, 1000)
        self.assertEqual(b["stage"], "D_directional_relation_exists")                                    # 판정은 원값: 통과 0 인 단계
        rows2 = [dict(zip(C.FUNNEL, [i >= 5, True, i % 2 == 0, True, True, False, False, False])) for i in range(1000)]
        self.assertEqual(C.bottleneck(C.funnel_table(pl.DataFrame(rows2)), 1000)["stage"], "B2_candidate_disease_concept")   # E 는 구조적 0 이라 비교 제외
        rows3 = [dict(zip(C.FUNNEL, [i >= 5, True, i % 2 == 0, True, True, True, False, False])) for i in range(1000)]
        self.assertEqual(C.bottleneck(C.funnel_table(pl.DataFrame(rows3)), 1000)["stage"], "B2_candidate_disease_concept")   # 탈락 5행인 A 가 아님

    def test_verification_wording(self):
        self.assertFalse(C.is_clinician_verified("SOURCE_TEXT_CHECKED"))
        self.assertFalse(C.is_clinician_verified("NOT_CLINICIAN_REVIEWED"))
        self.assertTrue(C.is_clinician_verified("CLINICIAN_VERIFIED"))


class TestEval(unittest.TestCase):
    def test_abstention_is_not_zero(self):
        gold = [0, 0, 2, -2]
        self.assertEqual(E.metrics(gold, [None] * 4)["exact_of_all(보류=오답)"], 0.0)
        self.assertEqual(E.metrics(gold, E.baseline_always_zero(4))["exact_of_all(보류=오답)"], 0.5)
        m = E.metrics(gold, [None, None, 2, -2])
        self.assertEqual((m["exact_among_answered"], m["exact_of_all(보류=오답)"], m["abstention_rate"]), (1.0, 0.5, 0.5))

    def test_metrics_values(self):
        m = E.metrics([2, 1, 0, -1, -2], [1, 1, 0, 1, -2])
        self.assertEqual((m["exact_among_answered"], m["direction_among_answered"], m["mae_among_answered"]), (0.6, 0.8, 0.6))
        self.assertAlmostEqual(E.weighted_kappa([2, 1, 0, -1, -2], [2, 1, 0, -1, -2]), 1.0)
        self.assertLess(E.weighted_kappa([2, 2, -2, -2], [-2, -2, 2, 2]), 0)
        self.assertIsNone(E.weighted_kappa([0, 0], [0, 0]))
        with self.assertRaises(ValueError):
            E.metrics([0], [3])

    def test_patient_folds_and_bootstrap(self):
        pats = [f"p{i // 3}" for i in range(60)]
        encs = [f"e{i // 3}" for i in range(60)]
        o = E.fold_overlap(pats, encs)
        self.assertEqual((o["patients_in_multiple_folds"], o["encounters_in_multiple_folds"], sum(o["rows_per_fold"])), (0, 0, 60))
        gold = [(-2, 0, 2)[i % 3] for i in range(60)]
        ci = E.cluster_bootstrap(gold, gold, pats, "exact_of_all(보류=오답)", n_boot=50)
        self.assertEqual((ci["ci95"], ci["n_valid"]), ([1.0, 1.0], 50))
        none = E.cluster_bootstrap(gold, [None] * 60, pats, "exact_among_answered", n_boot=20)
        self.assertIsNone(none["ci95"])                                # 정의 안 되는 반복뿐이면 구간 미보고
        worse = [0] * 60
        d = E.paired_cluster_bootstrap(gold, gold, worse, pats, "exact_of_all(보류=오답)", n_boot=50)
        self.assertTrue(d["diff"] > 0 and d["ci95"][0] > 0)

    def test_leak_audit(self):
        self.assertTrue(E.audit_inputs(["One_Sentence_Extracted", "differential_1", "evidence_1"])["ok"])
        for bad in ("dxupdate", "rationale", "dxtrajectory", "primaryeddiagnosisname", "ED_Provider_Notes_Text"):
            self.assertFalse(E.audit_inputs(["evidence_1", bad])["ok"])
        self.assertFalse(E.audit_inputs(["some_new_column"])["ok"])
        row = {"One_Sentence_Extracted": "s", **{f"differential_{i}": f"d{i}" for i in range(1, 6)}, **{f"evidence_{i}": f"e{i}" for i in range(1, 6)}}
        x = E.step_inputs(row, 2)
        self.assertEqual((x["candidate"], x["evidence_so_far"]), ("d2", ["e1", "e2"]))        # 3단계 이후 근거 없음

    def test_mode_baseline_uses_train_only(self):
        self.assertEqual(E.baseline_train_mode([1, 1, -2], 2), [1, 1])
        self.assertEqual(E.baseline_train_mode([2, -1], 1), [-1])
        self.assertEqual(E.baseline_train_mode([1, -1], 1), [-1])                                         # 절댓값 동률 → 음수(문서화된 규칙)

    def test_masking(self):
        self.assertEqual(mask_small({"a": 4, "b": [12, -3], "seed": 5}), {"a": "<10", "b": [12, "<10"], "seed": 5})
        self.assertEqual(mask_dist({"x": 3, "y": 20, "z": 40}), {"x": "<10", "y": "가림(역산 방지)", "z": 40})
        self.assertEqual((pc(3, 100), pc(95, 100), pc(50, 100)), ("<10건", "<10건", 50.0))
        self.assertEqual(norm("  Pulmonary  Embolism. "), "pulmonary embolism")
        from er_common import count_dist
        self.assertEqual(count_dist({"3": 65, "4": 50, "5": 78}), {"3": 65, "4": 50, "5": 78})
        self.assertNotIn("2", count_dist({"2": 1, "3": 65, "4": 50, "5": 78}))                             # 작은 칸이 있으면 분포 미공개


if __name__ == "__main__":
    unittest.main()

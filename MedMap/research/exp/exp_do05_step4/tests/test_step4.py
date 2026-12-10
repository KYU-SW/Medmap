"""STEP 4 합성 논리 시험 고정(기대는 cases.py 에서 실행 전 고정)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adi as A  # noqa: E402
import run_step4 as R  # noqa: E402
from cases import CASES, KB  # noqa: E402

RES = R.run()


class Step4(unittest.TestCase):
    def test_adi_matches_preregistered(self):
        self.assertEqual(RES["adi_expected_mismatch"], [])

    def test_adi_no_miss_no_excess(self):
        self.assertEqual(RES["summary"]["M_ADI"], {"OK": 17})

    def test_adi_invariant_to_chronic_hypothesis(self):
        self.assertEqual(RES["invariance"]["M_ADI"]["n_cases_decision_changes_with_chronic_hypothesis"], 0)

    def test_residual_overshadowing_reproduced(self):
        self.assertGreater(RES["summary"]["M_RESID"].get("MISSED", 0), 0)
        self.assertGreater(RES["invariance"]["M_RESID"]["n_cases_decision_changes_with_chronic_hypothesis"], 0)

    def test_pct_misses_case17(self):
        row = next(r for r in RES["cases"] if r["id"] == 17)
        self.assertEqual(row["methods"]["M_PCT"]["outcome"], "MISSED")

    def test_no_decision_novelty_vs_gen(self):
        """정직성 고정: 후보의 검토 결정 집합 = 질병별 독립 방식. 이 시험이 깨지면 보고서의 신규성 판정을 다시 써야 한다."""
        self.assertTrue(RES["sets"]["ADI_review_eq_GEN_review"])

    def test_flat_equals_gen(self):
        for r in RES["cases"]:
            self.assertEqual(r["methods"]["M_FLAT"]["review"], r["methods"]["M_GEN"]["review"])

    def test_dedup_and_dependency_labels(self):
        c9 = next(c for c in CASES if c[0] == 9)
        self.assertEqual(A.m_adi(c9[2], KB, c9[3]).n_disc_sources, 1)
        self.assertEqual(A.m_adi(c9[2], KB, c9[3], dedup=False).review, "REVIEW_DISCRIMINATING_MULTI_SOURCE")
        c16 = next(c for c in CASES if c[0] == 16)
        self.assertEqual(A.m_adi(c16[2], KB, c16[3]).independence, "UNKNOWN")
        self.assertEqual(A.m_adi(c16[2], KB, c16[3], dependency=False).independence, "ASSUMED_INDEPENDENT")

    def test_ablation_effects(self):
        ab = RES["ablation"]
        self.assertEqual(ab["no_shared_preservation"]["outcomes"].get("MISSED"), 7)
        self.assertEqual(ab["no_refutation"]["outcomes"].get("EXCESS"), 1)
        self.assertEqual(ab["no_coexistence"]["outcomes"], {"OK": 17})          # 결정 영향 없음(가설 집합만)

    def test_uncertain_not_negative(self):
        c8 = next(c for c in CASES if c[0] == 8)
        r = A.m_adi(c8[2], KB, c8[3])
        self.assertIn("PENDING:f_ref", r.info_requests)
        self.assertEqual(r.review, "REVIEW_SHARED_ONLY")


if __name__ == "__main__":
    unittest.main()

"""ext_pe_test_v3b 의 짝 부트스트랩 가상 데이터 테스트(실제 데이터 없음)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ext_pe_test_v3b as T  # noqa: E402


def rows(v3_fp_fix: bool):
    out = []
    for i in range(60):
        s = f"s{i}"
        out.append({"subject_id": s, "gold": "ACUTE", "v2_official": "PRED_ACUTE_POS", "v3b": "PRED_ACUTE_POS"})
        out.append({"subject_id": s, "gold": "NEGATIVE", "v2_official": "PRED_ACUTE_POS" if i % 3 == 0 else "PRED_NEGATIVE",
                    "v3b": "PRED_NEGATIVE" if (v3_fp_fix or i % 3) else "PRED_ACUTE_POS"})
        out.append({"subject_id": s, "gold": "NEGATIVE", "v2_official": "PRED_NEGATIVE", "v3b": "PRED_NEGATIVE"})
    return out


class TB(unittest.TestCase):
    def test_identical_predictions_zero_diff(self):
        r = T.paired_bootstrap(rows(False))
        self.assertEqual(r["P1_spec"], [0.0, 0.0])
        self.assertEqual(r["FP"], [0.0, 0.0])

    def test_fp_fix_positive_spec_diff(self):
        r = T.paired_bootstrap(rows(True))
        self.assertGreater(r["P1_spec"][0], 0)
        self.assertLess(r["FP"][1], 0)
        self.assertEqual(r["P1_sens"], [0.0, 0.0])
        self.assertEqual(r["n_subjects"], 60)


if __name__ == "__main__":
    unittest.main()

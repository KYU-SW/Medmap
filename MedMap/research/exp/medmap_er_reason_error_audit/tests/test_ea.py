"""합성 단위 테스트(환자 자료 없음)."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ea1_errors as E1  # noqa: E402,F401  (import 자체로 이름 오류가 없는지 확인)
from ea_common import FEATURES, ClusterBoot, err_type, small_or, words  # noqa: E402


def F(k_part, t):
    k = next(k for k in FEATURES if k_part in k)
    return FEATURES[k](t)


class TestEA(unittest.TestCase):
    def test_error_types_exclusive(self):
        self.assertEqual([err_type(*p) for p in ((2, 2), (2, -1), (-2, 1), (0, 1), (1, 0), (2, 1), (-1, -2))],
                         ["정답", "방향 반대", "방향 반대", "변화 없음 혼동", "변화 없음 혼동", "강도", "강도"])
        self.assertTrue(all(err_type(a, b) in ("정답", "방향 반대", "변화 없음 혼동", "강도") for a in range(-2, 3) for b in range(-2, 3)))
        self.assertEqual(err_type(np.int64(2), np.int64(-1)), "방향 반대")                             # numpy 정수(실제 예측 dtype)

    def test_feature_regex_fixes(self):
        self.assertTrue(F("숫자+단위", "SpO2 was 92% on room air"))              # % 누락 수정
        self.assertTrue(F("숫자+단위", "temperature 38.5 °C"))
        self.assertFalse(F("숫자+단위", "2 l stool"))                              # 단독 l 오탐 제거
        for t in ("Follow-up CT planned", "Work-up was negative.", "up to date", "high-risk patient", "low-grade fever", "Fallopian tube"):
            self.assertFalse(F("증감 동사", t), t)                                 # 과포착 제거
        self.assertTrue(F("증감 동사", "troponin increased from baseline"))
        self.assertFalse(F("현재 상태", "pain now resolved"))
        self.assertTrue(F("부정 표현", "No fever."))
        self.assertTrue(F("대기·주문", "CT pending"))
        self.assertEqual(words("a b, c."), 3)

    def test_cluster_boot(self):
        pats = [f"p{i // 4}" for i in range(200)]
        cb = ClusterBoot(pats, n_boot=200)
        num = np.array([i % 2 == 0 for i in range(200)])
        ci = cb.ratio(num, np.ones(200))
        self.assertTrue(ci[0] <= 0.5 <= ci[1])
        self.assertIsNone(cb.ratio(num, np.zeros(200)))                            # 분모 0 → 구간 없음
        d = cb.diff(num, np.ones(200), num, np.ones(200))
        self.assertEqual(d, [0.0, 0.0])

    def test_share_block(self):
        self.assertEqual(E1.share_block({"a": 50, "b": 30, "c": 20}, 100), {"a": 0.5, "b": 0.3, "c": 0.2})
        self.assertTrue(all(v.startswith("가림") for v in E1.share_block({"a": 85, "b": 10, "c": 5}, 100).values()))   # 하나라도 작으면 전부 가림
        self.assertEqual(E1.share_block({"a": 43, "b": 33, "c": 24}, 100)["a"], 0.45)                                  # 0.05 단위

    def test_masking(self):
        self.assertEqual((small_or(3, 100), small_or(97, 100), small_or(50, 100), small_or(0, 0)), ("<10건", "<10건", 0.5, None))


if __name__ == "__main__":
    unittest.main()

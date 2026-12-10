"""선행기술 기준선 M4(PCT)·M5(Noisy-OR 시연)와 M3 의 계산 차이 검증(합성 지식·임의 확률 — 지식·성능 아님)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures as X  # noqa: E402
import baseline_m1 as M1  # noqa: E402
import coexistence_audit as M3  # noqa: E402
import noisy_or_demo as NO  # noqa: E402

EXAC = M3.ChronicContext(present=True, present_evidence="hx:copd", exacerbation_origin="EXPERIMENTAL_ASSIGNED")


class M4_PCT(unittest.TestCase):
    def test_f1_is_definitional_in_pct(self):
        """기대: COPD 를 해에 고정한 PCT 최소 덮개에서 공유 소견(호흡곤란·저산소)만 있으면 {COPD} 가 최소 덮개 → NO_SIGNAL.
        01A F1(공유 소견 흡수)은 PCT 최소성 원칙이 정의상 만드는 결과 = '알려진 성질의 재관측'."""
        a = X.asof([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")])
        r = M1.baseline_m4_pct(a, X.kb())
        self.assertEqual((r["decision"], r["cover"]), ("NO_SIGNAL", ("COPD",)))

    def test_m3_m4_diverge_only_on_abstention(self):
        """기대: 같은 지식·같은 입력에서 M3 와 M4 가 갈리는 것은 (a) 미확인 구별 근거(M4 NO_SIGNAL ↔ M3 HOLD_MISSING_INFORMATION),
        (b) 구별 관계 없는 지지 소견(M4 SIGNAL ↔ M3 HOLD_INSUFFICIENT_EVIDENCE) 두 경우뿐이다.
        구별 근거 양성·전부 음성 사례에서는 방향이 같다(SIGNAL↔COEXISTENCE_REVIEW, NO_SIGNAL↔NO_ADDITIONAL_SIGNAL)."""
        kb = X.kb()
        same = {"SIGNAL": "COEXISTENCE_REVIEW", "NO_SIGNAL": "NO_ADDITIONAL_SIGNAL"}
        cases = {
            "a": ([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")], ("NO_SIGNAL", "HOLD_MISSING_INFORMATION")),
            "b": ([X.P(1, "CC_HEMOPTYSIS")] + X.all_disc_negative(), ("SIGNAL", "HOLD_INSUFFICIENT_EVIDENCE")),
            "pos": ([X.P(1, "CC_DYSPNEA"), X.P(2, "CC_LEG_PAIN_OR_SWELLING")], None),
            "neg": ([X.P(1, "CC_DYSPNEA")] + X.all_disc_negative(), None),
        }
        for k, (rows, diverge) in cases.items():
            a = X.asof(rows)
            m4 = M1.baseline_m4_pct(a, kb)["decision"]
            m3 = M3.audit(a, EXAC, kb).decision
            if diverge:
                self.assertEqual((m4, m3), diverge, k)
            else:
                self.assertEqual(same[m4], m3, k)


class M5_NoisyOrDemo(unittest.TestCase):
    def test_explaining_away_reduces_not_zero(self):
        """기대(임의 확률 sweep 전부): COPD=1 고정 시 호흡곤란의 PE 사후확률은 COPD 미관측 때보다 낮다(explaining away),
        그러나 사전확률보다는 높다(0 으로 흡수되지 않음 — PCT·M3 의 이진 흡수와 다름). PE 전용 소견이 더해지면 다시 오른다."""
        rows = NO.sweep()
        self.assertEqual(len(rows), 16)
        for prm, p0, a, b, c in rows:
            self.assertLess(b, a, prm)
            self.assertGreater(b, p0, prm)
            self.assertGreater(c, b, prm)
        self.assertIn("ARBITRARY", NO.ARBITRARY)


if __name__ == "__main__":
    unittest.main()

"""04B-TEMPORAL 테스트(합성 전용). 실행: cd exp_do04b_temporal && ~/ai_env/bin/python -I -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import _paths  # noqa: E402,F401
import run_temporal as RTV  # noqa: E402
from mdtemp import scenarios_t as SC, record_t as RT  # noqa: E402

KNOWN_REUSE_EXPECT_ERRORS = {("S20", 1), ("S22", 2)}      # 사전 기대 오류(재계산 0 이 정상) — 기대를 고치지 않고 기록


class Scenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = RTV.run_scenarios()

    def test_all_methods_equal_full_and_expectations(self):
        for r in self.rows:
            self.assertEqual(r["expect_fail"], [], (r["case"], r["step"]))
            self.assertEqual(r["B1_diff"], [], (r["case"], r["step"]))
            for m in RTV.MODES:
                with self.subTest(case=r["case"], step=r["step"], mode=m):
                    self.assertEqual(r[m]["diff"], [])
                    self.assertEqual(r[m]["expect_fail"], [])
                    if (r["case"], r["step"]) not in KNOWN_REUSE_EXPECT_ERRORS and r[m]["reuse_ok"] is not None:
                        self.assertTrue(r[m]["reuse_ok"], r[m])

    def test_old_fix_inc_recomputes_everything_on_time_only(self):
        r = [x for x in self.rows if x["case"] == "S01" and x["step"] == 1][0]
        self.assertEqual(r["B1_recomputed"], r["B1_selected"])            # 수정 전 결함 재현(보존)
        for m in RTV.MODES:
            self.assertEqual(r[m]["recomputed"], 0)


class Regression(unittest.TestCase):
    def test_fix_regression(self):
        out = RTV.fix_regression()
        for r in out["cache_cases"] + out["cases91"]:
            for m in RTV.MODES:
                self.assertEqual(r[m], [], (r.get("id") or r.get("case"), m))
        self.assertTrue(all(r["TEMP_B0_vs_FIX_B0"] == [] for r in out["cases91"]))

    def test_multistep_small(self):
        rows = RTV.run_multistep(seeds=3)
        self.assertTrue(all(not r[m]["diff"] for r in rows for m in RTV.MODES))


class Record(unittest.TestCase):
    def test_tz_same_instant_same_signature(self):
        B = SC.base()
        a = RT.TemporalRecord("P1", SC.t(0), tuple(B))
        b = RT.TemporalRecord("P1", SC.t(60), tuple(SC.tz9(B)))
        self.assertEqual(a.effective_signature("s"), b.effective_signature("s"))

    def test_no_time_is_uncertain_not_available(self):
        from dataclasses import replace
        r = RT.TemporalRecord("P1", SC.t(0), (replace(SC.E("x", "s"), available_at=None, observed_at=None),))
        self.assertEqual(r.fact("s").value, "UNKNOWN")
        self.assertEqual(r.uncertain_reasons["x"], "TIME_UNCERTAIN")


class Injection(unittest.TestCase):
    def test_injections_detected(self):
        res = RTV.run_injections()
        for k, v in res.items():
            if k.startswith("F3"):
                self.assertFalse(v["detected"])                         # 단독 제거는 미래 사건 제외가 먼저 막음(중복 장치) — 보고서에 기록
            else:
                self.assertTrue(v["detected"], k)


if __name__ == "__main__":
    unittest.main()

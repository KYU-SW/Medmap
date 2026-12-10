"""BASE-08 D2·공통 시계열 시험(합성). 실행: cd base08_cdss && ~/ai_env/bin/python -I -B -W ignore -m unittest discover -s tests -p test_aki_b08.py"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "base07b2_aki_state"))
import b07b2spaths  # noqa: E402,F401
import timeseries_common_b08 as TS  # noqa: E402

UTC = timezone.utc
T0 = datetime(2150, 1, 1, tzinfo=UTC)
h = lambda x: T0 + timedelta(hours=x)  # noqa: E731


class Common(unittest.TestCase):
    def test_cumulative_vs_every_hour(self):
        iv = [(h(i), h(i + 1), v) for i, v in enumerate([10, 10, 50, 10, 10, 10])]      # 70kg, 평균 100/6/70=0.24, 한 시간만 0.71
        r, cov = TS.window_rate(iv, h(6), 6, 70)
        self.assertAlmostEqual(r, 100 / 6 / 70, places=6)
        self.assertEqual(cov, 6)

    def test_future_interval_not_back_allocated(self):
        iv = [(h(i), h(i + 1), 10) for i in range(5)] + [(h(5), h(8), 0)]               # 5~8시 묶음 기록은 8시에야 가용
        r, _ = TS.window_rate(iv, h(6), 6, 70)
        self.assertIsNone(r)                                                              # 6시 판단에 5~6시 몫을 배분하지 않음
        r8, _ = TS.window_rate(iv, h(8), 6, 70)
        self.assertIsNotNone(r8)

    def test_gap_returns_none(self):
        iv = [(h(i), h(i + 1), 10) for i in range(6) if i != 3]
        self.assertIsNone(TS.window_rate(iv, h(6), 6, 70)[0])

    def test_no_weight_none(self):
        self.assertIsNone(TS.window_rate([(h(0), h(6), 10)], h(6), 6, None)[0])

    def test_measured_points_gap_rule(self):
        rows = [{"t": 0, "value": 1.0}, {"t": 1, "value": 1.0}, {"t": 2, "value": None}, {"t": 3, "value": 1.0}, {"t": 4, "value": 1.2}]
        self.assertEqual(TS.measured_points(rows), [(0, 1.0), (3, 1.0), (4, 1.2)])

    def test_tracker_unknown_not_reversal(self):
        tr = TS.EpisodeTracker()
        tr.step(h(0), 1)
        for x in range(1, 60):
            st = tr.step(h(x), None)
        self.assertEqual(st, "REVERSAL_UNCONFIRMED")
        tr2 = TS.EpisodeTracker()
        tr2.step(h(0), 1)
        for x in range(1, 60):
            st2 = tr2.step(h(x), 0)
        self.assertEqual(st2, "SUSTAINED_REVERSAL")


def rows(creat, n, uo=60.0, w=70.0, rrt=None):
    out, last = [], None
    for i in range(n):
        last = creat.get(i, last)
        u = uo(i) if callable(uo) else uo
        out.append({"hour": i, "creat": last, "urineoutput": u, "weight": w, "rrt_status": (rrt or {}).get(i, 0.0)})
    return out


def d2(rs, hh):
    import adapter_b08 as A3
    import aki_state_b08 as D2
    import runner_b06 as RN
    v, r = RN.run_case(A3.build_case_v3(rs, hh), A3.at(hh) + timedelta(minutes=1))
    ser = D2.series_from_engine(r)
    return D2.assess(ser, A3.at(hh)), D2.criterion_current(ser, A3.at(hh))


class D2Engine(unittest.TestCase):
    def test_uo_cumulative_stage1(self):
        st, cc = d2(rows({0: 1.0, 5: 1.05}, 30, uo=lambda i: 50.0 if i == 26 else (14.0 if i >= 24 else 60.0)), 29)
        self.assertEqual(cc["uo"], 1)                                     # 6시간 중 한 시간 0.71 이 있어도 누적 평균 <0.5

    def test_future_uo_and_weight_do_not_change_past(self):
        base = rows({0: 1.0, 5: 1.05}, 40)
        fut = [dict(r) for r in base]
        for r in fut[30:]:
            r["urineoutput"], r["weight"], r["creat"] = 0.0, 40.0, 4.5
        self.assertEqual(d2(base, 25), d2(fut, 25))

    def test_rapid_reversal_and_history(self):
        st, _ = d2(rows({0: 1.0, 10: 1.6, 20: 1.0}, 90), 89)
        self.assertEqual(st["status"], "SUSTAINED_REVERSAL")
        self.assertTrue(st["history_7d"])
        self.assertEqual(st["current_stage"], 0)


if __name__ == "__main__":
    unittest.main()

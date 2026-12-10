"""4단계 집계 로직 합성 테스트(실제 환자 행 없음). 조건별 플래그가 정의대로 나오는지 + 가림 규칙 + 정정 후보 규칙."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import s4_ablation as S4  # noqa: E402

T0 = datetime(2100, 1, 1, 0, 0)


def h(x):
    return None if x is None else T0 + timedelta(hours=x)


def frame(rows):
    """rows: (stay, item, flag, chart_h, store_h, row_hadm, specimen)"""
    return S4.prep_labs(pl.DataFrame([{"labevent_id": str(i), "subject_id": 100 + r[0], "hadm_id": r[5], "specimen_id": str(r[6]), "itemid": str(r[1]), "charttime": h(r[3]),
                                        "storetime": h(r[4]), "flag": r[2], "stay_id": r[0], "ed_hadm_id": 900 + r[0], "intime": T0, "outtime": h(4)}
                                       for i, r in enumerate(rows)],
                                      schema_overrides={"hadm_id": pl.String, "storetime": pl.Datetime, "flag": pl.String}))


ROWS = [
    (1, 50, None, 1, 2, "901", 11), (1, 50, "abnormal", 5, 7, "901", 12),          # 6h: 새 이상 결과가 저장 전 → A1 만 변화
    (2, 51, "abnormal", 1, 1.5, "902", 21), (2, 51, None, 3, 3.5, "902", 22),      # 최신은 flag 없음, 과거에 이상 → A5 만 변화
    (3, 52, "abnormal", 2, None, "903", 31), (3, 53, None, 1, 2, "903", 32),       # storetime 결측 → A1' 변화 없음, A1null 만 변화
    (4, 54, "abnormal", 1, 2, None, 41),                                           # 행 hadm_id 없음(ED 단계) → A4 만 변화
    (5, 55, "abnormal", 1, 2, "905", 51),                                          # 전부 저장됨·단일 → 변화 없음
    (6, 56, "abnormal", 1, 2, "999", 61), (6, 57, None, 1, 2, "906", 62),          # 다른 입원 번호 행 → FULL 에서 제외
    (7, 58, "abnormal", 1, 2, "907", 71), (7, 58, "abnormal", 1, 2, "907", 71),    # (검체,항목) 반복 행 → 중복 1
]


class TestS4(unittest.TestCase):
    def setUp(self):
        self.j = {r["stay_id"]: r for r in S4.lab_stay_table(frame(ROWS), "6h").iter_rows(named=True)}

    def flags(self, s):
        return {k for k in ("d_a1", "d_a1null", "d_a5", "d_a15", "d_a4") if self.j[s][k]}

    def test_each_condition_isolated(self):
        self.assertEqual(self.flags(1), {"d_a1", "d_a1null", "d_a15"})
        self.assertEqual(self.flags(2), {"d_a5", "d_a15"})
        self.assertEqual(self.flags(3), {"d_a1null"})
        self.assertEqual(self.flags(4), {"d_a4"})
        self.assertEqual(self.flags(5), set())

    def test_provenance_exclusion_and_duplicates(self):
        self.assertEqual((self.j[6]["n_other_hadm"], self.j[6]["n_done"], self.j[6]["abn_last_full"]), (1, 1, ""))
        self.assertEqual((self.j[7]["n_dup_rows"], self.j[7]["n_rows"], self.j[7]["n_spec"]), (1, 2, 1))
        self.assertEqual(self.flags(7), set())                                      # 반복 행은 S_lab 을 바꾸지 않음

    def test_unknown_storetime_not_negative(self):
        r = self.j[3]
        self.assertEqual((r["n_null"], r["abn_last_full"], r["items_full"]), (1, "", "53"))   # 결측 행은 FULL 에 안 들어가고 따로 셈

    def test_consistency_identities(self):
        for r in self.j.values():
            if r["n_future"] == 0:
                self.assertFalse(r["d_a1"])
            if not r["repeat"]:
                self.assertFalse(r["d_a5"])

    def test_sensitive_to_availability(self):
        """저장 시각을 채취 시각으로 바꾸면(가용 통제가 무의미해지면) A1 차이가 사라져야 한다 — 지표가 실제로 가용 시각을 본다는 확인."""
        rows = [(a, b, c, d, (d if e is not None else None), f, g) for a, b, c, d, e, f, g in ROWS]
        j = S4.lab_stay_table(frame(rows), "6h")
        self.assertEqual(int(j["d_a1"].sum()), 0)

    def test_timepoint_moves_state(self):
        j = {r["stay_id"]: r for r in S4.lab_stay_table(frame(ROWS), "12h").iter_rows(named=True)}
        self.assertFalse(j[1]["d_a1"])                                              # 12h 에는 저장 완료 → 차이 없음

    def test_partition_invariance(self):
        """체류 묶음으로 나눠 계산해도 결과가 같아야 한다."""
        L = frame(ROWS)
        whole = S4.lab_stay_table(L, "6h").sort("stay_id")
        parts = pl.concat([S4.lab_stay_table(L.filter(pl.col("stay_id") % 3 == k), "6h") for k in range(3)]).sort("stay_id")
        self.assertTrue(whole.equals(parts))

    def test_mask_small(self):
        m = S4.mask_small({"a": 3, "b": 10, "c": 0, "seed": 5, "d": [1, 20], "e": {"f": 9.0, "g": True}})
        self.assertEqual(m, {"a": "<10", "b": 10, "c": 0, "seed": 5, "d": ["<10", 20], "e": {"f": 9.0, "g": True}})
        self.assertEqual(S4.mask_small({"x": -3, "y": -12}), {"x": "<10", "y": -12})         # 음수 작은 값도 가림
        self.assertEqual(S4.pc(5, 1000), "<10건")
        self.assertEqual(S4.pc(995, 1000), "<10건")                                          # 보수(n−k)가 1~9 여도 가림
        self.assertEqual(S4.wilson(3, 322), "<10건")
        self.assertEqual(S4.wilson(85, 90), "<10건")
        self.assertIsInstance(S4.wilson(40, 322), list)

    def test_grade_rule(self):
        g = lambda lo, hi, n, t: S4.grade({"pct": (lo + hi) / 2, "ci95": [lo, hi], "stays_changed": n, "den": 100000}, t)["grade"][0]  # noqa: E731
        self.assertEqual((g(5, 6, 5000, 4), g(0.2, 0.4, 300, 4), g(0.8, 1.2, 1000, 4), g(0.1, 0.2, 100, 0.5), g(1.5, 2, 500, 4)), ("A", "B", "판", "판", "판"))

    def test_correction_rule(self):
        x = pl.DataFrame({"gold": ["NEG", "NEG", "POS", "NEG", "NEG"], "p_pred": ["NEG", "NEG", "POS", "POS", "NEG"], "c_pred": ["POS", "NO_MENTION", "NEG", "NEG", "NEG"],
                          "time_distinct": [False] * 5, "in_scope": [True] * 5})
        r = S4.correction_table(x)
        self.assertEqual(r["PRIMARY_candidates(원본 추출=정답 그리고 추가 판독 추출≠원본 추출)"], 2)     # 1·3번. 4번은 원본 추출이 정답과 달라 제외
        self.assertEqual(r["same_tool_candidates(추가 판독 추출≠원본 추출)"], 3)
        self.assertEqual(r["vs_gold_candidates(추가 판독 추출≠원본 정답, 추출기 오류 혼입)"], 2)
        self.assertEqual(r["events_FULL_ne_A3b(추가 판독 무시 시 상태 다름)"], 2)
        self.assertEqual(r["events_FULL_ne_A3a(독립 문서 최대 등급 시 상태 다름)"], 1)        # POS→NEG 는 최대 등급이면 POS 로 남음


if __name__ == "__main__":
    unittest.main()

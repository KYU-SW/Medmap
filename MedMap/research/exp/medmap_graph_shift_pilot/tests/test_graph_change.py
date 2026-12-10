"""2단계 기술 검증(합성 사례만 — 실제 환자 행 없음). 9개 검사 + 결함 주입(변이) 검출 + 변화 없음(음성) 사례."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import graph_change as GC  # noqa: E402
from graph_change import Ev  # noqa: E402


def case():
    """환자 P, 체류 E1(주), E2(다른 체류). 시각 단위 분."""
    return [
        Ev("L1", "P", "E1", "LAB", "SP1", "trop", "NOT_FLAGGED", 10, 60),
        Ev("L2", "P", "E1", "LAB", "SP1", "ck", "ABNORMAL", 10, 70),
        Ev("L3", "P", "E1", "LAB", "SP2", "trop", "ABNORMAL", 200, 260),            # 같은 항목 재검 → UPDATE
        Ev("L3d", "P", "E1", "LAB", "SP2", "trop", "ABNORMAL", 200, 265, duplicate_of="L3"),   # 같은 검체 반복 기록
        Ev("R1", "P", "E1", "RAD", "EX1", "ctpa", "TEXT:NEG", 100, 220),
        Ev("R1a", "P", "E1", "RAD", "EX1", "ctpa", "TEXT:POS", 100, 400, corrects="R1"),       # 정정
        Ev("L4", "P", "E1", "LAB", "SP3", "lact", "ABNORMAL", 300, None),            # 가용 시각 모름
        Ev("L5", "P", "E1", "LAB", None, "wbc", "NOT_FLAGGED", 310, 330),            # 출처 불명
        Ev("X1", "P", "E2", "LAB", "SP9", "trop", "ABNORMAL", 5, 20),                # 다른 체류
        Ev("C1", "P", "E1", "RAD", "EX2", "cxr", "TEXT:A", 150, 500),
        Ev("C2", "P", "E1", "RAD", "EX2", "cxr", "TEXT:B", 150, 500),                # 같은 사건·같은 시각·정정 관계 없음 → 충돌
    ]


TIMES = (0, 65, 100, 230, 262, 270, 350, 450, 600)


def checks(faults=()):
    ev = case()
    S = lambda t: GC.flat_state(ev, "E1", t, faults)  # noqa: E731
    out = {}
    out["no_future"] = "L3" not in S(230)["visible"] and S(230)["latest"].get("trop") == "NOT_FLAGGED"
    out["dup_not_independent"] = S(270)["features"]["n_events_independent"] == S(262)["features"]["n_events_independent"]
    out["pre_correction_restorable"] = S(350)["latest"].get("ctpa") == "TEXT:NEG" and "R1" in S(350)["active"]
    out["post_correction_state"] = S(450)["latest"].get("ctpa") == "TEXT:POS" and "R1" in S(450)["superseded"] and "R1" not in S(450)["active"]
    a = GC.flat_changes(ev, "E1", 450, 600, faults)
    b = GC.flat_changes(list(reversed(ev)), "E1", 450, 600, faults)
    out["tie_order_fixed"] = a == b and [x for x in a if x[0] == "AVAILABILITY"] == [("AVAILABILITY", "C1"), ("AVAILABILITY", "C2")]
    out["encounters_separate"] = "X1" not in S(600)["visible"]
    out["unknown_not_negative"] = "lact" not in S(600)["latest"] and S(600)["features"]["n_avail_unknown"] == 1
    out["graph_equals_table"] = GC.same(ev, "E1", TIMES, faults)
    kg = GC.kg_relation_status()
    out["no_unverified_direction"] = kg.get("direction_generated", 0) == 0 and kg["state"] in ("NO_VERIFIED_RELATION", "VERIFIED_RELATIONS_PRESENT", "KG_LOAD_FAILED")
    return out


class TestStage2(unittest.TestCase):
    def test_all_nine_checks_pass(self):
        r = checks()
        self.assertEqual([k for k, v in r.items() if not v], [], r)
        self.assertEqual(len(r), 9)

    def test_change_events(self):
        ev = case()
        self.assertEqual(GC.flat_changes(ev, "E1", 230, 262), [("AVAILABILITY", "L3"), ("ADD", "L3"), ("UPDATE", "trop")])
        self.assertEqual(GC.flat_changes(ev, "E1", 262, 270), [("AVAILABILITY", "L3d"), ("DUPLICATE", "L3d")])
        self.assertEqual(GC.flat_changes(ev, "E1", 350, 450), [("AVAILABILITY", "R1a"), ("CORRECT", "R1a"), ("SUPERSEDE", "R1"), ("UPDATE", "ctpa")])
        self.assertIn(("CONFLICT", "1"), GC.flat_changes(ev, "E1", 450, 600))

    def test_negative_cases_no_change(self):
        ev = case()
        # 새 정보가 아직 가용하지 않음 → 변화 없음
        self.assertEqual(GC.flat_changes(ev, "E1", 230, 250), [])
        # 같은 검체 반복 기록 → 독립 근거 수·최신 상태 그대로
        a, b = GC.flat_state(ev, "E1", 262), GC.flat_state(ev, "E1", 270)
        self.assertEqual(a["latest"], b["latest"])
        self.assertEqual(a["features"]["n_events_independent"], b["features"]["n_events_independent"])
        # 내용이 같은 추가 판독(설명 보완) → 문서는 늘지만 상태 값은 그대로(UPDATE 없음)
        ev2 = [e for e in ev if e.record_id != "R1a"] + [Ev("R1b", "P", "E1", "RAD", "EX1", "ctpa", "TEXT:NEG", 100, 400, corrects="R1")]
        ch = GC.flat_changes(ev2, "E1", 350, 450)
        self.assertIn(("CORRECT", "R1b"), ch)
        self.assertNotIn(("UPDATE", "ctpa"), ch)
        # 다른 체류의 과거 기록 → 영향 없음
        self.assertEqual(GC.flat_state(ev, "E1", 600), GC.flat_state([e for e in ev if e.encounter == "E1"], "E1", 600))

    def test_each_fault_is_detected(self):
        """결함 주입: 각 결함은 최소 하나의 검사를 깨야 한다(검사기가 실제로 잡는지 확인)."""
        want = {"LEAK_FUTURE": "no_future", "DUP_AS_INDEP": "dup_not_independent", "IGNORE_CORRECT": "post_correction_state",
                "MIX_ENCOUNTER": "encounters_separate", "UNKNOWN_AS_NEG": "unknown_not_negative"}
        for f, chk in want.items():
            r = checks((f,))
            self.assertFalse(r[chk], f"{f} 가 {chk} 를 깨지 못함: {r}")

    def test_tie_fault_detected(self):
        ev = case()
        a = GC.flat_changes(ev, "E1", 450, 600, ("TIE_UNSTABLE",))
        b = GC.flat_changes(list(reversed(ev)), "E1", 450, 600, ("TIE_UNSTABLE",))
        self.assertNotEqual(a, b)

    def test_graph_path_mutation_breaks_equality(self):
        """그래프 경로만 결함이 있으면 일치 검사가 깨져야 한다."""
        ev = case()
        orig = GC.graph_state
        try:
            GC.graph_state = lambda e, enc, t, faults=(): orig(e, enc, t, ("IGNORE_CORRECT",))
            self.assertFalse(GC.same(ev, "E1", TIMES))
        finally:
            GC.graph_state = orig
        self.assertTrue(GC.same(ev, "E1", TIMES))

    def test_correction_chain_and_cycle_safe(self):
        ev = [Ev("A", "P", "E", "RAD", "X", "r", "TEXT:1", 0, 10), Ev("B", "P", "E", "RAD", "X", "r", "TEXT:2", 0, 20, corrects="A"),
              Ev("C", "P", "E", "RAD", "X", "r", "TEXT:3", 0, 30, corrects="B")]
        s = GC.flat_state(ev, "E", 40)
        self.assertEqual((s["features"]["max_chain_len"], s["active"], s["latest"]["r"]), (2, ["C"], "TEXT:3"))
        self.assertTrue(GC.same(ev, "E", (5, 15, 25, 40)))


if __name__ == "__main__":
    unittest.main()

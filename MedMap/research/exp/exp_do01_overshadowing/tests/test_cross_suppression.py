"""3차 교차 보완 가림(검증 FAILED 2026-11-24 대응) 테스트. 합성 사례만. 각 docstring 에 기대 결과."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asof_adapter as A  # noqa: E402
import run_dev_pilot as P  # noqa: E402


def case(label, states: dict, conf: dict, a_dec="HOLD", exac=False):
    cs = {c: "NO_RECORD" for c in A.CONCEPTS if not A.CONCEPTS[c].get("reference")}
    cs.update(states)
    tp = {"states": {}, "concept_states": cs, "audit": {},
          "results": [{"baseline": "A_assess_working_dx", "decision": a_dec, "tags": []}]}
    return {"label": label, "exac_subgroup": exac, "timepoints": {"T0": tp, "T1": tp}, "confounders": conf}


def bnp_fixture():
    """검증 보고 경로 재현: BNP 결과(양성·음성) 전체 70 = PE_POS 7 + PE_NEG 63, confounders PE_NEG bnp True 63 → 차 7 = PE_POS 칸."""
    ev = []
    ev += [case("PE_POS", {"BNP": "CONFIRMED_POSITIVE"}, {"bnp_result_available_at_T1": True})] * 7
    ev += [case("PE_POS", {"BNP": "NOT_PERFORMED"}, {"bnp_result_available_at_T1": False})] * 3
    ev += [case("PE_NEG", {"BNP": "CONFIRMED_POSITIVE"}, {"bnp_result_available_at_T1": True})] * 40
    ev += [case("PE_NEG", {"BNP": "CONFIRMED_NEGATIVE"}, {"bnp_result_available_at_T1": True})] * 23
    ev += [case("PE_NEG", {"BNP": "NOT_PERFORMED"}, {"bnp_result_available_at_T1": False})] * 105
    return ev


def nums(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from nums(v)
    elif isinstance(o, list):
        for v in o:
            yield from nums(v)
    elif isinstance(o, int) and not isinstance(o, bool):
        yield o


class BnpPath(unittest.TestCase):
    def test_leak_existed_without_cross_and_closed_with_cross(self):
        """기대: 교차 가림을 끄면(2차까지만) 경로가 존재(find_cross_leaks ≥1, 차 7). 켜면 0 이고,
        BNP 개념 행 또는 PE_NEG bnp 교락 행이 가려져 '전체 − PE_NEG' 로 PE_POS 7 을 계산할 수 없다."""
        ev = bnp_fixture()
        orig = P.cross_suppress
        try:
            P.cross_suppress = lambda e, o: o
            pre = P.public_aggregate(ev)
        finally:
            P.cross_suppress = orig
        leaks = P.find_cross_leaks(ev, pre)
        self.assertTrue(any(d == 7 for _x, _y, d in leaks))
        pub = P.public_aggregate(ev)
        self.assertEqual(P.find_cross_leaks(ev, pub), [])
        cs = pub["concept_states"]["T1"]
        conf = pub["confounders"]["categorical"]["PE_NEG|bnp_result_available_at_T1"]
        pos_neg_visible = cs["BNP|CONFIRMED_POSITIVE"] != P.MASK and cs["BNP|CONFIRMED_NEGATIVE"] != P.MASK
        self.assertFalse(pos_neg_visible and conf.get("True") not in (None, P.MASK))
        self.assertTrue(pub["cross_suppression"]["masked_rows"])


class GeneralCrossPath(unittest.TestCase):
    def test_concept_vs_decision_path(self):
        """기대: 전체 HR 양성 55 = PE_POS 5 + PE_NEG 50, PE_NEG 의 A SIGNAL 50 이 정확히 HR 양성 PE_NEG 집합 → 차 5 역산 경로.
        교차 가림 후 경로 0. 가림 우선순위상 개념 행(cs)이 판정 행보다 먼저 가려진다."""
        ev = ([case("PE_POS", {"HR": "CONFIRMED_POSITIVE"}, {}, "SIGNAL")] * 5 + [case("PE_POS", {"HR": "CONFIRMED_NEGATIVE"}, {}, "SIGNAL")] * 5
              + [case("PE_NEG", {"HR": "CONFIRMED_POSITIVE"}, {}, "SIGNAL")] * 50 + [case("PE_NEG", {"HR": "CONFIRMED_NEGATIVE"}, {}, "NO_SIGNAL")] * 50)
        pub = P.public_aggregate(ev)
        self.assertEqual(P.find_cross_leaks(ev, pub), [])
        self.assertEqual(pub["concept_states"]["T1"]["HR|CONFIRMED_POSITIVE"], P.MASK)
        self.assertEqual(pub["decisions_observed"]["T1"]["A_assess_working_dx|PE_NEG|SIGNAL"], 50)

    def test_no_small_numbers_and_no_false_alarm(self):
        """기대: 1~9 숫자 직접 노출 0(사건 단위 audit 제외 전 영역). 역산 경로가 없는 자료(차가 모두 ≥10)는 교차 가림이 아무 행도 가리지 않는다."""
        ev = [case("PE_POS", {"HR": "CONFIRMED_POSITIVE"}, {}, "SIGNAL")] * 20 + [case("PE_NEG", {"HR": "CONFIRMED_POSITIVE"}, {}, "SIGNAL")] * 30 \
            + [case("PE_NEG", {"HR": "CONFIRMED_NEGATIVE"}, {}, "NO_SIGNAL")] * 30
        pub = P.public_aggregate(ev)
        self.assertEqual(pub["cross_suppression"]["masked_rows"], [])
        self.assertFalse([n for n in nums({k: v for k, v in pub.items() if k != "audit"}) if 0 < n < 10])
        self.assertFalse([n for n in nums(P.public_aggregate(bnp_fixture())) if 0 < n < 10])

    def test_subgroup_difference_path(self):
        """기대: PE_NEG 와 PE_NEG_EXAC 의 교락 범주 차가 1~9 인 경로도 일반 점검기가 0 으로 만든다(2차 규칙과 이중 방어)."""
        ev = [case("PE_NEG", {}, {"sex": "F"}, exac=True)] * 30 + [case("PE_NEG", {}, {"sex": "F"})] * 4 + [case("PE_NEG", {}, {"sex": "M"})] * 40
        pub = P.public_aggregate(ev)
        self.assertEqual(P.find_cross_leaks(ev, pub), [])


if __name__ == "__main__":
    unittest.main()

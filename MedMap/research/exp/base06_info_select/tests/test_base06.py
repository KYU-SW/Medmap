"""BASE-06 시험(합성만). 실행: cd exp/base06_info_select && ~/ai_env/bin/python -I -W ignore -m unittest discover -s tests -p test_base06.py"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import mut_b06  # noqa: E402
mut_b06.apply()                       # 변이 시험 때만(B06_MUTATION)
import yaml  # noqa: E402

import cases_b05 as C5  # noqa: E402
import cases_b06 as C6  # noqa: E402
import engine_b06 as E6  # noqa: E402
import info_select_b06 as IS  # noqa: E402
import runner_b06 as RN  # noqa: E402

EXP = yaml.safe_load((HERE / "tests" / "expected_b06.yaml").read_text(encoding="utf-8"))
SC = EXP["selection_criteria"]
_S = {}


def sel(cid):
    if cid not in _S:
        _S[cid] = IS.select(C6.CASES[cid], C6.T0)
    return _S[cid]


def items(s, key):
    return [x["item"] for x in s[key]]


class TestSelectionCriteria(unittest.TestCase):
    def check(self, cid):
        s, c = sel(cid), SC[cid]
        top, saf, cand = items(s, "top"), items(s, "safety"), items(s, "all_candidates")
        shown = set(top) | set(saf)
        for x in c.get("must_in_top", []):
            self.assertIn(x, top, f"{cid} top={top}")
        for x in c.get("must_not", []):
            self.assertNotIn(x, shown, f"{cid} {x} 권고됨")
        for x in c.get("safety", []):
            self.assertIn(x, saf, f"{cid} safety={saf}")
        for x in c.get("must_not_top", []):
            self.assertNotIn(x, top, cid)
        for x in c.get("must_not_safety", []):
            self.assertNotIn(x, saf, cid)
        for x in c.get("must_candidate", []):
            self.assertIn(x, cand, f"{cid} cand={cand}")
        for x in c.get("planned", []):
            self.assertIn(x, items(s, "planned_future"), cid)
        for x in c.get("pending", []):
            self.assertIn(x, items(s, "pending_results"), cid)
        for x in c.get("not_evaluable", []):
            row = next(y for y in s["all_candidates"] if y["item"] == x)
            self.assertEqual(row["conditional_value"]["status"], "NOT_EVALUABLE", f"{cid} {x}")
        for x in c.get("repeat_required", []):
            row = next(y for y in s["all_candidates"] if y["item"] == x)
            self.assertTrue(row["repeat_required"], cid)
            self.assertEqual(row["info_state"]["state"], "VALID_RESULT", cid)       # 기존 결과가 있어도 반복 권고 유지
        for x in c.get("must_excluded", []):
            self.assertNotIn(x, cand, f"{cid} {x} 후보에 있음")
            self.assertIn(x, items(s, "excluded"), cid)
        for x in c.get("value_changes", []):
            row = next(y for y in s["all_candidates"] if y["item"] == x)
            self.assertEqual(row["conditional_value"]["status"], "CHANGES_JUDGMENT", f"{cid} {x}")
        if c.get("order"):
            idx = [top.index(x) for x in c["order"]]
            self.assertEqual(idx, sorted(idx), f"{cid} 순서 {top}")
        if len(top) > 3:                                                   # BASE-07A E5: 첫 묶음이 동순위로 3개를 넘을 때만 허용
            self.assertTrue(s["top_groups"][0]["tied"] and len(s["top_groups"]) == 1, cid)
        return s

    def test_S01(self):
        self.check("S01")

    def test_S02(self):
        self.check("S02")

    def test_S03A(self):
        s = self.check("S03A")
        w = next(y for y in s["all_candidates"] if y["item"] == "BODY_WEIGHT")
        for sc in w["conditional_value"]["scenarios"]:
            kg = float(sc["scenario"].split("(")[-1].split(" kg")[0])
            self.assertTrue(20 <= kg <= 350, sc)

    def test_S03B(self):
        self.check("S03B")

    def test_S04(self):
        self.check("S04")

    def test_S05(self):
        self.check("S05")

    def test_S06(self):
        s = self.check("S06")
        self.assertEqual(s["top"], [])

    def test_S07_contradiction_needs_no_info(self):
        s = sel("S07")
        self.assertEqual(len(s["contradictions"]), 1)
        self.assertIn("없음", s["contradictions"][0]["info_needed"])

    def test_S08(self):
        self.check("S08")
        v, r = RN.run_case(C6.CASES["S08"], C6.T0)
        self.assertIn("MM:AKI", [d["candidate"] for d in v["reviews"][0]["differential"]["candidates"]])

    def test_S09_safety_not_limited(self):
        s = self.check("S09")
        self.assertTrue(all(x["tier"] == "S" for x in s["safety"]))

    def test_S10A_metformin_recorded(self):
        self.check("S10A")
        v, r = RN.run_case(C6.CASES["S10A"], C6.T0)
        acts = [x["action"] for x in v["safety"]["items"]]
        for a in EXP["S10A_safety_shown"]:
            self.assertIn(a, acts)

    def test_S10B_metformin_not_recorded(self):
        self.check("S10B")
        v, r = RN.run_case(C6.CASES["S10B"], C6.T0)
        self.assertNotIn("-do:CONTINUE:metformin", [x["action"] for x in v["safety"]["items"]])
        self.assertEqual([h["rule"] for h in v["safety"]["held_for_context"] if h["rule"] in EXP["S10B_safety_held"]], EXP["S10B_safety_held"])

    def test_S11_result_categories(self):
        s = sel("S01")
        row = next(y for y in s["all_candidates"] if y["item"] == EXP["S11"]["item"])
        ch = " ".join(c for sc in row["conditional_value"]["scenarios"] for c in sc["changes"])
        for st in EXP["S11"]["stages_seen"]:
            self.assertIn(f"aki_stage: None → {st}", ch)
        no = [sc for sc in row["conditional_value"]["scenarios"] if sc["scenario"].endswith("<1.5")][0]
        self.assertFalse(any(c.endswith("→ CRITERIA_MET") for c in no["changes"]), no)   # 비 <1.5 → 충족으로 바뀌지 않음(관측 미충족 쪽 변화만 허용)

    def test_S12_no_change(self):
        s = self.check("S12")
        row = next(y for y in s["all_candidates"] if y["item"] == "ELECTROLYTES_ACIDBASE")
        self.assertEqual(row["conditional_value"]["status"], "NO_CHANGE_ANY_SCENARIO")
        self.assertEqual(row["tier"], "S")                                     # 판단 변화 없음 ≠ 안전성 확인 불필요(BASE-07A E3)

    def test_S13_knowledge_lacking(self):
        self.check("S13")

    def test_no_probability_or_cost_fields(self):
        s = sel("S01")
        txt = str(s)
        for bad in ("probability", "expected_information_gain", "cost_krw", "weight_score"):
            self.assertNotIn(bad, txt)


class TestB07AFixes(unittest.TestCase):
    def test_E1_actual_weight_used(self):
        case = {"wd": [C6.wd("w1", "급성 신손상", 1)], "items": [C6.scr("c1", 1.0, h=30), C6.scr("c2", 1.2, h=4), C6.wt("wt", 50)]}
        v, r = RN.run_case(case, C6.T0)
        sc, _ = IS.scenarios("URINE_OUTPUT", v, r, C6.T0)
        for name, extra in sc:
            v2, r2 = RN.run_case(case, C6.T0, extra_items=extra)
            st = r2["extra_report"].literals["aki_uo_lt_0_5_6h"][0]
            self.assertEqual(st, "ABSENT" if name.startswith("≥0.5") else "PRESENT", name)

    def test_E2_ckd_not_using_aki_baseline_item(self):
        s = IS.select(C6.CASES["S02"], C6.T0)
        self.assertNotIn("PAST_SCR", [x["item"] for x in s["all_candidates"] if any(n["wd"] == "w1" and "3개월" in n["why"] for n in x["needs"])])
        self.assertNotIn("PAST_SCR", items(s, "all_candidates"))

    def test_E4_mixed_review_kept(self):
        c = dict(C6.CASES["S15"], items=[C5.scr("c1", 1.0, h=3)])
        v, r = RN.run_case(c, C6.T0)
        self.assertIn("do:CONSIDER:test_mixed_review_b07@HYP", r["final_actions"])
        self.assertNotIn("do:CONSIDER:test_mixed_review_b07", r["final_actions"])         # 원 이름(근거)으로는 아님 — 가설이 섞임

    def test_E5_ties_marked_not_cut_by_id(self):
        for cid in C6.CASES:
            s = IS.select(C6.CASES[cid], C6.T0)
            ranks = [((0 if x["tier"] == "S" else x["tier"]), 0 if x["kind"] in IS.REUSE_KINDS else 1) for x in s["all_candidates"] if x["tier"] in (1, 2, 3)]
            if not s["top"]:
                continue
            last = ((s["top_groups"][-1]["tier"]), 0 if s["top_groups"][-1]["reuse_existing"] else 1)
            n_same = sum(1 for k in ranks if k == last)
            self.assertEqual(n_same, len(s["top_groups"][-1]["items"]), f"{cid}: 마지막 묶음이 동순위 일부만 포함")


class TestHypothesis(unittest.TestCase):
    def test_S14_evidence_unchanged_by_hypothesis(self):
        case = C6.CASES["S05"]
        views = []
        for label in ("급성 신손상", "만성 신장병", None):
            c = dict(case, wd=[C6.wd("w1", label, 1)] if label else [])
            v, r = RN.run_case(c, C6.T0)
            views.append(E6.evidence_view(r))
        self.assertEqual(views[0], views[1])
        self.assertEqual(views[0], views[2])

    def test_S15_paths_blocked_and_detected(self):
        case = C6.CASES["S15"]
        for items_ in ([], [C5.scr("c1", 1.0, h=3)]):
            c = dict(case, items=items_)
            v6, r6 = RN.run_case(c, C6.T0, kb_key="K_B06")
            self.assertEqual(len(v6["hypothesis_leaks"]), EXP["S15"]["K_B06_leaks"], v6["hypothesis_leaks"])
            v5, r5 = RN.run_case(c, C6.T0, kb_key="K_B05")
            self.assertGreaterEqual(len(v5["hypothesis_leaks"]), EXP["S15"]["K_B05_leaks_min"])
        fired = {k[1] for k, e in r6["_result"].rule_evals.items() if e.firing == "FIRED" and k[0] == "test_paths"}
        self.assertIn("P2S", fired)                                     # 실제 크레아티닌이 있으면 근거 경로로 같은 상태·지지가 성립(근거 경로 유지)
        self.assertNotIn("P3S", fired)
        self.assertIn("do:CONSIDER:test_review_b06@HYP", r6["final_actions"])    # 가설로 선택된 검토 권고는 남음(근거 아님 표시)
        for k, e in r6["_result"].rule_evals.items():                          # 가설 경로로는 지지·설명·중증도·위험 결론이 (@HYP 이름으로도) 만들어지지 않음
            if e.firing == "FIRED" and k in r6["_rules"]:
                c = r6["_rules"][k].conclusion
                self.assertFalse(c.endswith("@HYP") and c.split(":")[0] in ("sup", "cue", "rec", "weak", "expl", "sev", "risk"), (k, c))

    def test_mixed_state_without_evidence_does_not_support(self):
        c = dict(C6.CASES["S15"], items=[])
        v6, r6 = RN.run_case(c, C6.T0)
        fired = {k[1] for k, e in r6["_result"].rule_evals.items() if e.firing == "FIRED" and k[0] == "test_paths"}
        self.assertNotIn("P2S", fired)


class TestResidualFixes(unittest.TestCase):
    def test_R4_unexplained_to_differential(self):
        v, r = RN.run_case(C5.CASES["C17"], C5.T0)
        b = v["reviews"][0]
        self.assertIn("MM:PE", [d["candidate"] for d in b["differential"]["candidates"]])

    def test_R6_repeat_not_dropped(self):
        case = {"demo": {"age": 70, "sex": "M"}, "wd": [C6.wd("w1", "만성 신장병", 1)], "items": [C6.scr("c1", 1.7, d=2), C6.lab("u1", "UACR", 45, "mg/g", d=2)]}
        s = IS.select(case, C6.T0)
        u = next(y for y in s["all_candidates"] if y["item"] == "UACR")
        self.assertTrue(u["repeat_required"])
        self.assertIn("REPEAT_EGFR_ACR_3MO", items(s, "planned_future"))

    def test_dipstick_positive_links_uacr(self):
        import run_full_flow_b06 as FF
        s = IS.select(FF.BEFORE, C6.T0)
        u = next((y for y in s["all_candidates"] if y["item"] == "UACR"), None)
        self.assertIsNotNone(u)
        self.assertTrue(any("딥스틱" in n["why"] for n in u["needs"]))

    def test_D9_constraint_rule_no_crash(self):
        c = dict(C6.CASES["S10A"])
        v, r = RN.run_case(c, C6.T0)
        self.assertEqual(v["status"], "OK")


class TestReevaluation(unittest.TestCase):
    def test_S16(self):
        e = EXP["S16"]
        a = IS.reevaluate(C6.S16_BEFORE, C6.T0, C6.S16_AFTER, C6.T0)
        self.assertIn("MM:AKI.existence: " + e["after"]["existence_change"], a["judgment_changes"])
        for x in e["after"]["no_longer_needed"]:
            self.assertIn(x, a["resolved_or_no_longer_needed"])
        self.assertTrue(set(e["after"]["newly_needed_any"]) & set(a["newly_needed"]))
        b = IS.reevaluate(C6.S16_AFTER, C6.T0, C6.S16_CORR, C6.T0)
        self.assertTrue(any(x.endswith("→ " + e["corrected"]["existence_after"]) for x in b["judgment_changes"]), b["judgment_changes"])
        for x in e["corrected"]["no_longer_needed"]:
            self.assertIn(x, b["resolved_or_no_longer_needed"])

    def test_no_future_leakage_in_selection(self):
        from datetime import timedelta
        c = C6.S16_CORR
        T = C6.T0 - timedelta(hours=1)                         # 정정 가용(T0-30분) 이전 시점
        trunc = dict(c, items=[x for x in c["items"] if x.get("available_at") is None or x["available_at"] <= T])
        s1, s2 = IS.select(c, T), IS.select(trunc, T)
        self.assertEqual(items(s1, "top"), items(s2, "top"))
        self.assertEqual(items(s1, "all_candidates"), items(s2, "all_candidates"))


if __name__ == "__main__":
    unittest.main()

"""knowledge/relations.yaml(지식 출처 감사 담당, 46관계) 반영 테스트. 실제 지식 파일을 읽는다(실데이터 아님, 합성 입력)."""
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures as X  # noqa: E402
import baseline_m1 as M1  # noqa: E402
import coexistence_audit as M3  # noqa: E402
import knowledge_loader as KL  # noqa: E402

EXAC = M3.ChronicContext(present=True, present_evidence="hx:copd", exacerbation_origin="EXPERIMENTAL_ASSIGNED")
PLEUR, UNI = "EXT:HP:0033771", "EXT:HP:0012514|HP:0012398 + HP:0012833(Unilateral)"


def kb():
    return KL.load_relations()


def cls(r):
    return {x.concept: (x.cls, x.state) for x in r.residual}


def all_neg_extra():
    e = {}
    for c in (PLEUR, UNI):
        e.update(X.extra(c, "CONFIRMED_NEGATIVE"))
    e.update(X.extra("PRETEST_NON_HIGH_DOCUMENTED", "CONFIRMED_POSITIVE"))
    return e


class Schema(unittest.TestCase):
    def test_counts_and_scopes(self):
        """기대: 46관계 → USE 23(판정 관계 17 + 변환표 플래그 3 + 추적 전용 3), CONTEXT 18, DO_NOT_USE 5. 정량 qualifier 0(구별 정량 기준 없음)."""
        k = kb()
        use_ids = {r.id for r in k.relations} | {v for v in k.flags.values() if isinstance(v, str)} | set(k.trace_only)
        self.assertEqual((len(use_ids), len(k.context), len(k.forbidden)), (23, 18, 5))
        self.assertEqual(set(k.forbidden), {"R057", "R058", "R060", "R061", "R062"})
        self.assertFalse([r for r in k.relations if r.qualifier])
        self.assertEqual({v for v in k.flags.values() if isinstance(v, str)}, {"R020", "R051", "R070"})
        self.assertEqual(k.flags["single_item_review"], ["R035"])


class KeyFacts(unittest.TestCase):
    def test_scope_qualitative_no_upper_bound(self):
        """기대: Rome 수치는 중증도 등급일 뿐 상한이 아니다 → RR 40·HR 140 도 악화 범위(정성)로 설명된다(수치 경계 없음, R062 DO_NOT_USE)."""
        r = M3.audit(X.asof([X.V(1, "RR", "40", "insp/min"), X.V(2, "HR", "140", "bpm")]), EXAC, kb())
        self.assertEqual({cls(r)["RR"][0], cls(r)["HR"][0]}, {"EXPLAINED_BY_EXACERBATION_SCOPE"})

    def test_general_chest_pain_not_pleuritic(self):
        """기대(R060): 일반 흉통은 흉막성 흉통 구별 관계(R033)로 매핑되지 않는다 → 검토 신호 없음. 흉막성은 확장 소견으로만 → 검토."""
        r = M3.audit(X.asof([X.P(1, "CC_CHEST_PAIN")]), EXAC, kb())
        self.assertNotEqual(cls(r)["CC_CHEST_PAIN"][0], "DISCRIMINATING_FOR_ALT")
        self.assertNotEqual(r.decision, "COEXISTENCE_REVIEW")
        r2 = M3.audit(X.asof([X.P(1, "CC_CHEST_PAIN")]), EXAC, kb(), extra_items=X.extra(PLEUR, "CONFIRMED_POSITIVE"))
        self.assertEqual(r2.decision, "COEXISTENCE_REVIEW")

    def test_ddimer_positive_not_counted(self):
        """기대(R051): D-dimer 양성은 PE 근거 묶음에 넣지 않는다 → 정보 부족 보류, 검토 신호 아님."""
        r = M3.audit(X.asof([X.LAB(1, "DDIMER", "ABNORMAL")]), EXAC, kb())
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        self.assertIn("NOT_COUNTED_AS_PE_EVIDENCE:R051", cls(r)["DDIMER"][1])

    def test_ddimer_negative_needs_pretest(self):
        """기대(R050·R070): D-dimer 음성은 비고확률이 기록될 때만 배제 근거. 기록 없으면 보류. 다른 구별 근거까지 모두 확인 음성이면 그때만 NO_ADDITIONAL_SIGNAL.
        (나이 보정 기준치는 쓰지 않는다 — 입원 COPD 에 이식 주의, R053 CONTEXT)"""
        base = [X.P(1, "CC_DYSPNEA"), X.LAB(2, "DDIMER", "NORMAL"), X.AB(3, "CC_HEMOPTYSIS")]
        r = M3.audit(X.asof(base), EXAC, kb(), extra_items={k: v for k, v in all_neg_extra().items() if k != "PRETEST_NON_HIGH_DOCUMENTED"})
        self.assertIn("EXCLUSION_TEST_APPLICABILITY_UNMET", cls(r)["DDIMER"][1])
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        ok = M3.audit(X.asof(base), EXAC, kb(), extra_items=all_neg_extra())
        self.assertEqual(ok.decision, "NO_ADDITIONAL_SIGNAL")

    def test_leg_without_laterality(self):
        """기대(R036): 좌우 구분 없는 하지 증상은 구별 근거가 아니다. 일측 항목은 입력 계약에 없어 '기록 없음' → 보류."""
        r = M3.audit(X.asof([X.P(1, "CC_LEG_PAIN_OR_SWELLING")]), EXAC, kb())
        self.assertNotEqual(cls(r)["CC_LEG_PAIN_OR_SWELLING"][0], "DISCRIMINATING_FOR_ALT")
        self.assertEqual(cls(r)[UNI], ("MISSING_DISCRIMINATOR", "NO_RECORD|NOT_IN_INPUT_CONTRACT"))
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")

    def test_low_probability_cannot_exclude(self):
        """기대(R070): 공유 소견만 + 구별 근거 미확인 → NO_ADDITIONAL_SIGNAL 이 아니라 보류. 01A F1 형이 '무신호'로 끝나지 않음."""
        r = M3.audit(X.asof([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")]), EXAC, kb())
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")

    def test_risk_factor_and_hemoptysis(self):
        """기대: 과거 VTE(R040 위험인자)만으로 검토 신호 없음(보류). 객혈(R035 DISCRIMINATING_FOR_REVIEW USE)은 '추가 검토 근거' → 검토."""
        self.assertNotEqual(M3.audit(X.asof([X.P(1, "HX_VTE")]), EXAC, kb()).decision, "COEXISTENCE_REVIEW")
        self.assertEqual(M3.audit(X.asof([X.P(1, "CC_HEMOPTYSIS")]), EXAC, kb()).decision, "COEXISTENCE_REVIEW")

    def test_perc_not_used(self):
        """기대(R057·R058): PERC 는 COPD 악화에 부적용 — 판정 관계에 PERC 관련 항목 없음, DO_NOT_USE 로만 존재."""
        k = kb()
        self.assertFalse([r for r in k.relations if r.id in ("R057", "R058")])


class Guards(unittest.TestCase):
    def test_do_not_use_fails_loudly(self):
        """기대: DO_NOT_USE(또는 CONTEXT) 관계가 판정 근거로 쓰이면 RuntimeError(조용히 쓰지 않음). 실제 지식으로는 발생하지 않음."""
        k = kb()
        bad = replace(k, forbidden=k.forbidden + ["R035"])
        with self.assertRaises(RuntimeError):
            M3.audit(X.asof([X.P(1, "CC_HEMOPTYSIS")]), EXAC, bad)
        ctx = replace(k, context=k.context + ["R040"])
        with self.assertRaises(RuntimeError):
            M3.audit(X.asof([X.P(1, "HX_VTE")]), EXAC, ctx)

    def test_coexistence_flag_required(self):
        """기대: 공존 허용 근거(R020)가 지식에 없으면 NOT_APPLICABLE."""
        k = kb()
        no = replace(k, flags={kk: v for kk, v in k.flags.items() if kk != "coexistence_plausible"})
        self.assertEqual(M3.audit(X.asof([X.P(1, "CC_HEMOPTYSIS")]), EXAC, no).decision, "NOT_APPLICABLE")

    def test_m1_m4_run_with_relations(self):
        """기대: M1(원 엔진 + USE 관계 간선)·M4(PCT)가 relations 로 실행된다. EXCLUSION_TEST·확장 개념은 간선으로 추가하지 않는다."""
        k = kb()
        g, added = M1.build_m1_graph(k)
        self.assertNotIn("R050", added)
        self.assertFalse([a for a in added if a in ("R033", "R036")])
        a = X.asof([X.P(1, "CC_DYSPNEA")])
        self.assertIn(M1.baseline_m1(a, k)["decision"], ("SIGNAL", "NO_SIGNAL", "HOLD"))
        self.assertIn(M1.baseline_m4_pct(a, k)["decision"], ("SIGNAL", "NO_SIGNAL", "HOLD"))


if __name__ == "__main__":
    unittest.main()


class Gate1Fixes(unittest.TestCase):
    def test_r041_active_malignancy_unverifiable(self):
        """기대(R041): 과거 암 코드(HX_MALIGNANCY)는 '활성' 확인 불가 → 위험요인으로 쓰지 않고 계약 수준 MISSING(APPLICABILITY_UNMET)."""
        r = M3.audit(X.asof([X.P(1, "HX_MALIGNANCY")]), EXAC, kb())
        self.assertIn("APPLICABILITY_UNMET", cls(r)["HX_MALIGNANCY"][1])
        self.assertIn("HX_MALIGNANCY", r.missing_levels()["CONTRACT"])
        self.assertEqual([x for x in r.risk_factors if x[0] == "HX_MALIGNANCY"][0][2], False)

    def test_r035_single_item_basis(self):
        """기대(R035): 객혈 단독 COEXISTENCE_REVIEW 는 review_basis = SINGLE_SCORE_ITEM_ONLY 로 따로 표시(해석: 점수표 항목 1개 존재 = 추가 검토 표시)."""
        r = M3.audit(X.asof([X.P(1, "CC_HEMOPTYSIS")]), EXAC, kb())
        self.assertEqual((r.decision, r.review_basis), ("COEXISTENCE_REVIEW", "SINGLE_SCORE_ITEM_ONLY"))
        r2 = M3.audit(X.asof([X.P(1, "CC_HEMOPTYSIS")]), EXAC, kb(), extra_items=X.extra(PLEUR, "CONFIRMED_POSITIVE"))
        self.assertEqual(r2.review_basis, "DISCRIMINATING_GROUP")

    def test_missing_levels_split(self):
        """기대: 흉막성·일측 하지(입력 계약에 없음)와 D-dimer 배제 검사의 적용 조건 미충족(검사 전 확률 기록 개념 없음)은 계약 수준, 객혈 기록 없음은 사례 수준."""
        r = M3.audit(X.asof([X.P(1, "CC_DYSPNEA")]), EXAC, kb())
        lv = r.missing_levels()
        self.assertTrue({PLEUR, UNI} <= set(lv["CONTRACT"]))
        self.assertIn("CC_HEMOPTYSIS", lv["CASE"])

    def test_extra_confirmed_needs_time(self):
        """기대: 확장 소견이 확인 상태인데 이용 가능 시각이 없으면 거부(시점 검증 불가)."""
        with self.assertRaises(M3.ContractError):
            M3.audit(X.asof([]), EXAC, kb(), extra_items=X.extra(PLEUR, "CONFIRMED_POSITIVE", t=None))

    def test_neutral_reason_strings(self):
        """기대: 사유 문자열에 검사 권고 표현(M3.FORBIDDEN_REASON_WORDS) 없음 — 보류·검토 표시는 검사 권고가 아니다(SLICE)."""
        r = M3.audit(X.asof([X.LAB(1, "DDIMER", "ABNORMAL")]), EXAC, kb())
        txt = repr(r.reasons) + repr([x.state for x in r.residual])
        for w in M3.FORBIDDEN_REASON_WORDS:
            self.assertNotIn(w, txt)


class BaselineDefinitions(unittest.TestCase):
    def test_m4_manifestation_only(self):
        """기대(PCT 기본형): 위험요인·나이·과거력은 덮개 대상이 아니다 → 과거 VTE·65세 초과만 있으면 덮을 발현이 없어 NO_SIGNAL(제외 목록에 기록).
        HX_MALIGNANCY(R041 적용 조건 있음)는 덮개 관계에도 들어가지 않는다."""
        r = M1.baseline_m4_pct(X.asof([X.P(1, "HX_VTE"), X.P(2, "AGE_OVER_65"), X.P(3, "HX_MALIGNANCY")]), kb())
        self.assertEqual(r["decision"], "NO_SIGNAL")
        self.assertEqual(set(r["excluded_non_manifestation"]), {"HX_VTE", "AGE_OVER_65", "HX_MALIGNANCY"})

    def test_m1_sensitivity_variants(self):
        """기대: M1 민감도 — SHARED 를 COPD 쪽만(PE 간선 없음), 간선 등급 없음 — 이 실행되고 SHARED 간선 수가 다르다. R041(적용 조건)은 간선 없음."""
        _g, a_main = M1.build_m1_graph(kb())
        _g2, a_copd = M1.build_m1_graph(kb(), shared_to="COPD")
        self.assertTrue({"R021", "R022", "R023", "R024"} <= set(a_main))
        self.assertFalse({"R021", "R022", "R023", "R024"} & set(a_copd))
        self.assertNotIn("R041", a_main)
        a = X.asof([X.V(1, "HR", "120", "bpm"), X.V(2, "RR", "28", "insp/min")])
        for kw in ({}, {"shared_to": "COPD"}, {"edge_class": None}):
            self.assertIn(M1.baseline_m1(a, kb(), **kw)["decision"], ("SIGNAL", "NO_SIGNAL", "HOLD"))


class Equivalence(unittest.TestCase):
    def test_m3_equals_hemoptysis_on_adapter_inputs(self):
        """기대(PROTOCOL §0 동치): 01A 어댑터 개념만 입력할 때(확장 소견 없음) relations v1 의 M3 는
        COEXISTENCE_REVIEW ⇔ CC_HEMOPTYSIS 확인 양성, 그 외 HOLD_MISSING_INFORMATION. 무작위 합성 입력 300개 전수 확인."""
        import random
        rng = random.Random(1)
        k = kb()
        cats = ("PRESENT", "ABSENT", None)
        conc = ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_COUGH", "CC_LEG_PAIN_OR_SWELLING", "HX_VTE", "HX_AF",
                "HX_MALIGNANCY", "AGE_OVER_65")
        for i in range(300):
            rows = []
            for j, c in enumerate(conc):
                v = rng.choice(cats)
                if v:
                    rows.append(X.R(j + 1, c, "2100-01-01T09:30", value_category=v))
            for j, (c, lo, hi, u) in enumerate((("HR", 50, 150, "bpm"), ("RR", 10, 40, "insp/min"), ("SPO2", 80, 100, "%"))):
                if rng.random() < 0.7:
                    rows.append(X.V(20 + j, c, str(rng.randint(lo, hi)), u))
            if rng.random() < 0.5:
                rows.append(X.LAB(30, "DDIMER", rng.choice(("ABNORMAL", "NORMAL"))))
            a = X.asof(rows)
            r = M3.audit(a, EXAC, k)
            hemo = a.state("CC_HEMOPTYSIS") == "CONFIRMED_POSITIVE"
            self.assertEqual(r.decision, "COEXISTENCE_REVIEW" if hemo else "HOLD_MISSING_INFORMATION", (i, rows))


class Gate2(unittest.TestCase):
    def test_second_equivalence_m4(self):
        """기대(PROTOCOL §0 제2 동치): 어댑터 개념만 입력하면 M4 SIGNAL ⇔ 객혈 확인 양성 ⇔ M3 COEXISTENCE_REVIEW(무작위 300개)."""
        import random
        rng = random.Random(7)
        k = kb()
        conc = ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_COUGH", "CC_LEG_PAIN_OR_SWELLING", "HX_VTE", "HX_AF",
                "HX_MALIGNANCY", "AGE_OVER_65")
        for i in range(300):
            rows = [X.R(j + 1, c, "2100-01-01T09:30", value_category=v) for j, c in enumerate(conc)
                    for v in [rng.choice(("PRESENT", "ABSENT", None))] if v]
            if rng.random() < 0.7:
                rows.append(X.V(20, "HR", str(rng.randint(50, 150)), "bpm"))
            if rng.random() < 0.5:
                rows.append(X.LAB(30, "DDIMER", rng.choice(("ABNORMAL", "NORMAL"))))
            a = X.asof(rows)
            hemo = a.state("CC_HEMOPTYSIS") == "CONFIRMED_POSITIVE"
            self.assertEqual(M1.baseline_m4_pct(a, k)["decision"] == "SIGNAL", hemo, i)
            self.assertEqual(M3.audit(a, EXAC, k).decision == "COEXISTENCE_REVIEW", hemo, i)

    def test_context_and_r041_labels(self):
        """기대: CONTEXT 관계가 있는 개념(HX_AF·R044)은 잔여 항목에 context_relation_ids 로 표시(판정 미사용).
        R041 미충족은 판정 사유에서 'APPLICABILITY_UNMET_RISK_FACTOR:HX_MALIGNANCY' 로 보고."""
        r = M3.audit(X.asof([X.P(1, "HX_MALIGNANCY"), X.V(2, "HR", "120", "bpm")]), EXAC, kb())
        self.assertIn("APPLICABILITY_UNMET_RISK_FACTOR:HX_MALIGNANCY", r.reasons)
        r2 = M3.audit(X.asof([X.P(1, "CC_CHEST_PAIN")]), EXAC, kb())
        cp = next(x for x in r2.residual if x.concept == "CC_CHEST_PAIN")
        self.assertEqual(cp.context_relation_ids, ("R014",))
        self.assertFalse(set(cp.relation_ids) & set(kb().context))

    def test_use_count_statement(self):
        """기대: USE 23 = 판정 관계 17 + 플래그 전용 3 + 추적 전용 3(관계 id 고유)."""
        st = KL.use_count_statement(kb())
        self.assertEqual((st["use_ids_total"], st["decision_relations"], st["flag_only_ids"], st["trace_only"]), (23, 17, 3, 3))

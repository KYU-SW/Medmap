"""EXP-DO-01B 구성요소 합성 테스트 C1~C20 (구 T1~T20 초안 — 사용자 원 정의 T1~T20 은 test_t01_t20.py). 지식은 합성 픽스처(tests/fixtures.py, 의학 출처 아님) — 논리 검증이지 성능 아님.
주의: 사용자 원 정의(T1~T20)의 문구를 이 세션은 받지 못했다. 아래 20개는 지시 항목(입력 계약·보유/악화·설명 범위·공존 페널티·6분류·
중복·5범주·추적·임계값 금지·M1 무수정)에서 도출한 초안이며, 원 정의를 받으면 대조·교체한다(DESIGN.md §10).
각 docstring 에 기대 동작을 먼저 적는다."""
import inspect
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures as X  # noqa: E402
import baseline_m1 as M1  # noqa: E402
import coexistence_audit as M3  # noqa: E402
import knowledge_loader as KL  # noqa: E402
from coexistence_audit import ChronicContext as CC  # noqa: E402

PRESENT = CC(present=True, present_evidence="hx:copd")
EXAC = CC(present=True, present_evidence="hx:copd", exacerbation_origin="EXPERIMENTAL_ASSIGNED")


def classes(r):
    return {x.concept: x.cls for x in r.residual}


class C01_PresentOnly(unittest.TestCase):
    def test(self):
        """C1 기대: COPD 보유만(악화 가설 없음)이면 악화 범위(빈맥)는 적용되지 않는다 → HR 은 EXPLAINED_BY_EXACERBATION_SCOPE 가 아니다."""
        r = M3.audit(X.asof([X.V(1, "HR", "120", "bpm")]), PRESENT, X.kb())
        self.assertNotEqual(classes(r)["HR"], "EXPLAINED_BY_EXACERBATION_SCOPE")
        self.assertEqual(classes(r)["HR"], "UNEXPLAINED_NO_KNOWLEDGE")


class C02_HypothesisOrigin(unittest.TestCase):
    def test(self):
        """C2 기대: 악화 가설 출처는 PHYSICIAN_RECORDED/EXPERIMENTAL_ASSIGNED 만. 의사 기록은 근거 기록 필수, 보유 없이 악화 가설 불가.
        출력에 가설 출처가 그대로 남는다."""
        with self.assertRaises(M3.ContractError):
            CC(present=True, present_evidence="e", exacerbation_origin="PHYSICIAN_RECORDED")
        with self.assertRaises(M3.ContractError):
            CC(present=False, exacerbation_origin="EXPERIMENTAL_ASSIGNED")
        with self.assertRaises(M3.ContractError):
            CC(present=True)
        r = M3.audit(X.asof([]), EXAC, X.kb())
        self.assertEqual(r.hypotheses["COPD_EXACERBATION_HYPOTHESIS"], "EXPERIMENTAL_ASSIGNED")


class C03_SharedFindingsMissingDiscriminators(unittest.TestCase):
    def test(self):
        """C3 기대: 공유 소견(호흡곤란·저산소)만 있고 구별 근거가 미확인이면 COEXISTENCE_REVIEW 도 NO_ADDITIONAL_SIGNAL 도 아닌
        HOLD_MISSING_INFORMATION(01A F1 사례 대응 — 무신호로 끝내지 않는다)."""
        r = M3.audit(X.asof([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")]), EXAC, X.kb())
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        self.assertEqual(classes(r)["CC_DYSPNEA"], "EXPLAINED_BY_CHRONIC_STATE")
        self.assertEqual(classes(r)["SPO2"], "EXPLAINED_BY_EXACERBATION_SCOPE")


class C04_DiscriminatorPresent(unittest.TestCase):
    def test(self):
        """C4 기대: 공유 소견 + 구별 근거(하지 증상, 합성 관계) 확인 양성 → COEXISTENCE_REVIEW, 묶음 1개."""
        r = M3.audit(X.asof([X.P(1, "CC_DYSPNEA"), X.P(2, "CC_LEG_PAIN_OR_SWELLING")]), EXAC, X.kb())
        self.assertEqual(r.decision, "COEXISTENCE_REVIEW")
        self.assertEqual(len(r.alt_groups), 1)


class C05_ExacerbationScopeNoAddition(unittest.TestCase):
    def test(self):
        """C5 기대: 악화 가설이 설명하는 빈맥·빈호흡만 있고 구별 근거 모두 확인 음성 → NO_ADDITIONAL_SIGNAL(01A F5 사례 대응)."""
        rows = [X.V(1, "HR", "120", "bpm"), X.V(2, "RR", "28", "insp/min")] + X.all_disc_negative()
        r = M3.audit(X.asof(rows), EXAC, X.kb())
        self.assertEqual(r.decision, "NO_ADDITIONAL_SIGNAL")


class C06_SupportWithoutDiscriminationPenalty(unittest.TestCase):
    def test(self):
        """C6 기대: PE 를 지지하지만 구별 관계가 없는 소견(객혈)만 남으면 질병 추가 불가 → HOLD_INSUFFICIENT_EVIDENCE(구별 근거는 모두 확인 음성)."""
        r = M3.audit(X.asof([X.P(1, "CC_HEMOPTYSIS")] + X.all_disc_negative()), EXAC, X.kb())
        self.assertEqual(classes(r)["CC_HEMOPTYSIS"], "UNEXPLAINED_SUPPORTS_ALT")
        self.assertEqual(r.decision, "HOLD_INSUFFICIENT_EVIDENCE")


class C07_SameSourceOneGroup(unittest.TestCase):
    def test(self):
        """C7 기대: 같은 원천 기록(row_id 같음)에서 나온 두 구별 소견은 독립 묶음 1개(union-find, source_id)."""
        a = X.asof([X.LAB(7, "DDIMER", "ABNORMAL"), X.P(7, "CC_LEG_PAIN_OR_SWELLING")])
        r = M3.audit(a, EXAC, X.kb())
        self.assertEqual(len(r.alt_groups), 1)
        self.assertEqual(set(r.alt_groups[0]), {"DDIMER", "CC_LEG_PAIN_OR_SWELLING"})


class C08_DependsOnOneGroup(unittest.TestCase):
    def test(self):
        """C8 기대: 지식상 DEPENDS_ON 인 두 소견(실신 → 하지 증상)은 원천이 달라도 묶음 1개. 관계 없는 두 소견은 묶음 2개."""
        r = M3.audit(X.asof([X.P(1, "CC_SYNCOPE"), X.P(2, "CC_LEG_PAIN_OR_SWELLING")]), EXAC, X.kb())
        self.assertEqual(len(r.alt_groups), 1)
        r2 = M3.audit(X.asof([X.LAB(1, "DDIMER", "ABNORMAL"), X.P(2, "CC_SYNCOPE")]), EXAC, X.kb())
        self.assertEqual(len(r2.alt_groups), 2)


class C09_NoCountComparison(unittest.TestCase):
    def test(self):
        """C9 기대: 공유·지지 소견이 많아도(호흡곤란·저산소·빈맥·빈호흡·객혈) 구별 근거가 없으면 COEXISTENCE_REVIEW 아님(개수 비교 없음).
        출력에 개수·점수 필드 없음."""
        rows = [X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "85", "%"), X.V(3, "HR", "130", "bpm"), X.V(4, "RR", "32", "insp/min"),
                X.P(5, "CC_HEMOPTYSIS")] + X.all_disc_negative()
        r = M3.audit(X.asof(rows), EXAC, X.kb())
        self.assertNotEqual(r.decision, "COEXISTENCE_REVIEW")
        self.assertEqual(r.decision, "HOLD_INSUFFICIENT_EVIDENCE")


class C10_AllExplainedAllNegative(unittest.TestCase):
    def test(self):
        """C10 기대: 모든 양성 소견이 보유·악화 범위 안 + 구별 근거 전부 확인 음성 → NO_ADDITIONAL_SIGNAL."""
        r = M3.audit(X.asof([X.P(1, "CC_DYSPNEA")] + X.all_disc_negative()), EXAC, X.kb())
        self.assertEqual(r.decision, "NO_ADDITIONAL_SIGNAL")


class C11_NotApplicable(unittest.TestCase):
    def test(self):
        """C11 기대: COPD 보유 근거 없음 → NOT_APPLICABLE. alt 지식이 전혀 없으면 → NOT_APPLICABLE."""
        self.assertEqual(M3.audit(X.asof([X.P(1, "HX_VTE")]), CC(present=False), X.kb()).decision, "NOT_APPLICABLE")
        empty = KL.KnowledgeBase.from_dicts([X.FIXTURE[0]], "SYNTHETIC_FIXTURE")
        self.assertEqual(M3.audit(X.asof([]), EXAC, empty).decision, "NOT_APPLICABLE")


class C12_SourceRequired(unittest.TestCase):
    def test(self):
        """C12 기대: 출처 없는 관계·알 수 없는 predicate/object·필드 누락·중복 id 는 로드 거부(추측 매핑 없음)."""
        base = dict(X.FIXTURE[0])
        for bad in ({**base, "source": " "}, {**base, "predicate": "CAUSES"}, {**base, "object": "MI"},
                    {k: v for k, v in base.items() if k != "subject"}):
            with self.assertRaises(KL.KnowledgeSchemaError):
                KL.KnowledgeBase.from_dicts([bad], "T")
        with self.assertRaises(KL.KnowledgeSchemaError):
            KL.KnowledgeBase.from_dicts([base, base], "T")


class C13_OnlyUse(unittest.TestCase):
    def test(self):
        """C13 기대: status≠USE(HOLD) 관계는 사용하지 않는다 — 기침(F12 HOLD)은 UNEXPLAINED_NO_KNOWLEDGE."""
        kb = X.kb()
        self.assertIn("F12", [r.id for r in kb.skipped_non_use])
        r = M3.audit(X.asof([X.P(1, "CC_COUGH")]), EXAC, kb)
        self.assertEqual(classes(r)["CC_COUGH"], "UNEXPLAINED_NO_KNOWLEDGE")


class C14_QuantitativeOnlyFromKnowledge(unittest.TestCase):
    def test(self):
        """C14 기대: 정량 qualifier(픽스처 BNP ≥500 pg/mL)가 있으면 값으로 판정 — 700 → 구별 근거, 300 → 아님, 단위 다르면 MISSING.
        코드에 임의 숫자 임계값이 없다(qualifier 없는 관계는 어댑터 상태만)."""
        hi = M3.audit(X.asof([X.LAB(1, "BNP", "ABNORMAL", value="700", unit="pg/mL")]), EXAC, X.kb())
        lo = M3.audit(X.asof([X.LAB(1, "BNP", "ABNORMAL", value="300", unit="pg/mL")]), EXAC, X.kb())
        un = M3.audit(X.asof([X.LAB(1, "BNP", "ABNORMAL", value="700", unit="ng/L")]), EXAC, X.kb())
        self.assertEqual(classes(hi)["BNP"], "DISCRIMINATING_FOR_ALT")
        self.assertNotEqual(classes(lo)["BNP"], "DISCRIMINATING_FOR_ALT")
        self.assertEqual(classes(un)["BNP"], "MISSING_DISCRIMINATOR")
        src = inspect.getsource(M3)
        for n in ("500", "0.5", "30", "100"):
            self.assertNotIn(f" {n})", src)


class C15_TimeLeakPending(unittest.TestCase):
    def test(self):
        """C15 기대: 시점 이후 이용 가능한 D-dimer 양성은 사용하지 않음 → 결과 대기 → MISSING_DISCRIMINATOR(COEXISTENCE_REVIEW 아님)."""
        rows = [X.R(1, "DDIMER", "2100-01-01T12:00", performed_at="2100-01-01T10:00", value="1", unit="x", value_category="ABNORMAL")]
        r = M3.audit(X.asof(rows), EXAC, X.kb())
        self.assertEqual(classes(r)["DDIMER"], "MISSING_DISCRIMINATOR")
        self.assertNotEqual(r.decision, "COEXISTENCE_REVIEW")


class C16_Traceability(unittest.TestCase):
    def test(self):
        """C16 기대: COEXISTENCE_REVIEW 의 모든 구별 근거에 관계 id·출처·evidence_id 가 있다. 지식 출처 구분(origin) 기록."""
        r = M3.audit(X.asof([X.P(1, "HX_VTE"), X.LAB(2, "DDIMER", "ABNORMAL")]), EXAC, X.kb())
        self.assertEqual(r.decision, "COEXISTENCE_REVIEW")
        for it in r.residual:
            if it.cls == "DISCRIMINATING_FOR_ALT":
                self.assertTrue(it.relation_ids and it.sources and it.evidence_id)
        self.assertEqual(r.knowledge_origin, "SYNTHETIC_FIXTURE")


class C17_NoKnowledgeClass(unittest.TestCase):
    def test(self):
        """C17 기대: 지식 관계가 없는 확인 양성(일반 흉통)은 UNEXPLAINED_NO_KNOWLEDGE. HPO ID 로 쓴 관계는 어댑터 개념으로 매핑(F13→CC_HEMOPTYSIS)."""
        r = M3.audit(X.asof([X.P(1, "CC_CHEST_PAIN")]), EXAC, X.kb())
        self.assertEqual(classes(r)["CC_CHEST_PAIN"], "UNEXPLAINED_NO_KNOWLEDGE")
        self.assertEqual(next(x for x in X.kb().relations if x.id == "F13").subject, "CC_HEMOPTYSIS")


class C18_M1UsesOriginalFunction(unittest.TestCase):
    def test(self):
        """C18 기대: M1 은 graph_engine.assess_working_dx 원본 객체를 호출하고, 원 그래프(01A)를 바꾸지 않으며, USE 관계만 추가."""
        g0, _ = M1._base_graph()
        n0 = sum(len(v) for v in g0.out.values()) if hasattr(g0, "out") else len(str(g0.__dict__))
        g, added = M1.build_m1_graph(X.kb())
        n1 = sum(len(v) for v in g0.out.values()) if hasattr(g0, "out") else len(str(g0.__dict__))
        self.assertEqual(n0, n1)
        self.assertGreater(sum(len(v) for v in g.out.values()), n0)          # M1 그래프에는 USE 관계 간선이 추가됨
        self.assertNotIn("F12", added)
        self.assertIn("assess_working_dx", inspect.getsource(M1.baseline_m1))
        self.assertIs(M1.GE.assess_working_dx, sys.modules["graph_engine"].assess_working_dx)


class C19_M1vsM3SameInput(unittest.TestCase):
    def test(self):
        """C19 기대(논리 검증, 성능 아님): 같은 입력·같은 지식에서
        (a) 빈맥·빈호흡 + 구별 근거 음성 → M1 은 악화 설명을 COPD 노드 하나로만 받아 NO_SIGNAL/SIGNAL 중 하나, M3 는 NO_ADDITIONAL_SIGNAL;
        (b) 호흡곤란 + 저산소 + 구별 근거 미확인 → M1 은 NO_SIGNAL(정보 부족과 근거 기반 무신호를 구분 못 함), M3 는 HOLD_MISSING_INFORMATION."""
        kb = X.kb()
        b = X.asof([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")])
        self.assertEqual(M1.baseline_m1(b, kb)["decision"], "NO_SIGNAL")
        self.assertEqual(M3.audit(b, EXAC, kb).decision, "HOLD_MISSING_INFORMATION")
        a = X.asof([X.V(1, "HR", "120", "bpm"), X.V(2, "RR", "28", "insp/min")] + X.all_disc_negative())
        self.assertIn(M1.baseline_m1(a, kb)["decision"], ("SIGNAL", "NO_SIGNAL"))
        self.assertEqual(M3.audit(a, EXAC, kb).decision, "NO_ADDITIONAL_SIGNAL")


class C20_NoProbabilityOrScore(unittest.TestCase):
    def test(self):
        """C20 기대: M3 출력에 확률·점수·개수 비교 필드가 없다(결정은 5범주 문자열, 근거는 목록)."""
        r = M3.audit(X.asof([X.P(1, "HX_VTE")]), EXAC, X.kb())
        self.assertIn(r.decision, M3.DECISIONS)
        names = set(vars(r))
        self.assertFalse(names & {"probability", "score", "prob", "likelihood", "n_support"})
        self.assertFalse(any(isinstance(v, float) for v in vars(r).values()))


if __name__ == "__main__":
    unittest.main()

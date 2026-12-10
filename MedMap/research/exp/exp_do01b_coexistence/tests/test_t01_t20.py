"""EXP-DO-01B 사용자 원 정의 T1~T20(2026-11-24 전달) 합성 테스트. 지식 = 합성 픽스처(의학 출처 아님) — 논리 검증, 성능 아님.
공통 확인: 공유 증상만으로 PE 검토 신호(COEXISTENCE_REVIEW)를 내지 않는다 / 정보 부족 시 경고하지 않고 보류한다.
테스트 통과용 비의학적 규칙을 만들지 않는다: 의학 관계는 픽스처 '자리표시자'뿐이고, 판정 규칙은 DESIGN.md §2 사전 고정 그대로다.
각 docstring 에 기대 동작을 먼저 적는다."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures as X  # noqa: E402
import coexistence_audit as M3  # noqa: E402
import knowledge_loader as KL  # noqa: E402
from coexistence_audit import ChronicContext as CC  # noqa: E402

PRESENT = CC(present=True, present_evidence="hx:copd")
EXAC = CC(present=True, present_evidence="hx:copd", exacerbation_origin="EXPERIMENTAL_ASSIGNED")
NO_ALERT = ("HOLD_MISSING_INFORMATION", "HOLD_INSUFFICIENT_EVIDENCE", "NO_ADDITIONAL_SIGNAL")


def cls(r):
    return {x.concept: x.cls for x in r.residual}


def run(rows, chronic=EXAC, kb=None, extra=None):
    return M3.audit(X.asof(rows), chronic, kb or X.kb(), extra_items=extra)


def kb_with(*entries):
    return KL.KnowledgeBase.from_dicts(list(X.FIXTURE) + list(entries), "SYNTHETIC_FIXTURE")


class T01(unittest.TestCase):
    def test(self):
        """T1 COPD 만 있고 추가 질병의 구별 근거가 없음 → 경고 없음.
        구별 근거 전부 확인 음성이면 NO_ADDITIONAL_SIGNAL, 미확인이면 HOLD_MISSING_INFORMATION(경고 아님)."""
        self.assertEqual(run([X.P(1, "CC_DYSPNEA")] + X.all_disc_negative(), PRESENT).decision, "NO_ADDITIONAL_SIGNAL")
        self.assertEqual(run([X.P(1, "CC_DYSPNEA")], PRESENT).decision, "HOLD_MISSING_INFORMATION")


class T02(unittest.TestCase):
    def test(self):
        """T2 COPD 악화 의심(실험 부여 가설) + PE 를 뒷받침할 근거 없음 → 악화 범위 소견은 설명됨, 경고 없음(NO_ADDITIONAL_SIGNAL)."""
        r = run([X.V(1, "HR", "120", "bpm"), X.V(2, "RR", "28", "insp/min")] + X.all_disc_negative())
        self.assertEqual(r.decision, "NO_ADDITIONAL_SIGNAL")
        self.assertEqual({cls(r)["HR"], cls(r)["RR"]}, {"EXPLAINED_BY_EXACERBATION_SCOPE"})


class T03(unittest.TestCase):
    def test(self):
        """T3 COPD 와 PE 가 공유하는 증상만 존재(호흡곤란 — 픽스처에서 COPD 설명·PE 지지 둘 다) → PE 검토 신호 금지.
        구별 근거 미확인이면 HOLD_MISSING_INFORMATION, 확인 음성이면 NO_ADDITIONAL_SIGNAL."""
        a = run([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")])
        b = run([X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")] + X.all_disc_negative())
        self.assertEqual((a.decision, b.decision), ("HOLD_MISSING_INFORMATION", "NO_ADDITIONAL_SIGNAL"))


class T04(unittest.TestCase):
    def test(self):
        """T4 공유 증상 + 별도 PE 검토 근거(구별 관계 소견 확인 양성) → COEXISTENCE_REVIEW, 근거 추적 포함."""
        r = run([X.P(1, "CC_DYSPNEA"), X.P(2, "CC_LEG_PAIN_OR_SWELLING")])
        self.assertEqual(r.decision, "COEXISTENCE_REVIEW")
        self.assertEqual(cls(r)["CC_LEG_PAIN_OR_SWELLING"], "DISCRIMINATING_FOR_ALT")


class T05(unittest.TestCase):
    def test(self):
        """T5 과거 VTE 기록(위험인자)이 있지만 현재 검사 근거 부족(D-dimer 미측정) → 위험인자만으로 경고하지 않고
        HOLD_MISSING_INFORMATION. 위험인자는 '설명할 소견'이 아니므로 잔여 분류가 아니라 risk_factors 로 추적(무시하지 않음)."""
        r = run([X.P(1, "CC_DYSPNEA"), X.P(2, "HX_VTE")])
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        self.assertNotIn("HX_VTE", cls(r))
        self.assertIn("HX_VTE", [x[0] for x in r.risk_factors])
        self.assertIn("DDIMER", [x.concept for x in r.residual if x.cls == "MISSING_DISCRIMINATOR"])


class T06(unittest.TestCase):
    def test(self):
        """T6 일반 흉통만 존재(지식 관계 없음) → 경고 없음. 지식 없는 잔여로 남기고 보류(구별 근거 미확인 → HOLD_MISSING_INFORMATION,
        구별 근거 음성 → HOLD_INSUFFICIENT_EVIDENCE)."""
        self.assertEqual(run([X.P(1, "CC_CHEST_PAIN")]).decision, "HOLD_MISSING_INFORMATION")
        r = run([X.P(1, "CC_CHEST_PAIN")] + X.all_disc_negative())
        self.assertEqual((r.decision, cls(r)["CC_CHEST_PAIN"]), ("HOLD_INSUFFICIENT_EVIDENCE", "UNEXPLAINED_NO_KNOWLEDGE"))


class T07(unittest.TestCase):
    def test(self):
        """T7 흉막성 흉통이 명확히 기록(01B 확장 소견 — 01A 어댑터에는 이 개념이 없음) → 구별 관계(픽스처)로 COEXISTENCE_REVIEW.
        같은 소견이 기록 없음(NO_RECORD)이면 MISSING_DISCRIMINATOR. 실데이터 로더는 이 개념을 추출하지 않는다(입력 계약 한계, DESIGN §10)."""
        kb = kb_with(X.EXT_PLEURITIC)
        r = run([X.P(1, "CC_DYSPNEA")], kb=kb, extra=X.extra("CC_PLEURITIC_CHEST_PAIN", "CONFIRMED_POSITIVE"))
        self.assertEqual(r.decision, "COEXISTENCE_REVIEW")
        r2 = run([X.P(1, "CC_DYSPNEA")], kb=kb, extra=X.extra("CC_PLEURITIC_CHEST_PAIN", "NO_RECORD", t=None))
        self.assertEqual(cls(r2)["CC_PLEURITIC_CHEST_PAIN"], "MISSING_DISCRIMINATOR")
        r3 = run([X.P(1, "CC_DYSPNEA")] + X.all_disc_negative(), kb=kb)                   # 입력에 아예 없으면 기록 없음 → 보류(배제 아님)
        self.assertEqual(r3.decision, "HOLD_MISSING_INFORMATION")
        with self.assertRaises(M3.ContractError):
            run([], kb=kb, extra=X.extra("CC_PLEURITIC_CHEST_PAIN", "CONFIRMED_POSITIVE", t="2100-01-01T12:00"))   # T 이후 → 누수 거부


class T08(unittest.TestCase):
    def test(self):
        """T8 D-dimer 미측정 → NOT_PERFORMED 는 음성이 아니다 → MISSING_DISCRIMINATOR, 경고 없음(HOLD_MISSING_INFORMATION)."""
        r = run([X.P(1, "CC_DYSPNEA")])
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        d = next(x for x in r.residual if x.concept == "DDIMER")
        self.assertEqual((d.cls, d.state), ("MISSING_DISCRIMINATOR", "NOT_PERFORMED"))


class T09(unittest.TestCase):
    def test(self):
        """T9 D-dimer 결과 대기(시행됨, 결과 미가용) → RESULT_PENDING → MISSING_DISCRIMINATOR, 경고 없음."""
        r = run([X.R(1, "DDIMER", "2100-01-01T12:00", performed_at="2100-01-01T10:30", value="1", unit="x", value_category="ABNORMAL")])
        d = next(x for x in r.residual if x.concept == "DDIMER")
        self.assertEqual((d.cls, d.state), ("MISSING_DISCRIMINATOR", "RESULT_PENDING"))
        self.assertIn(r.decision, NO_ALERT)


class T10(unittest.TestCase):
    def test(self):
        """T10 D-dimer 정상 또는 상승이지만 적용 조건 부족(관계의 requires = 검사 전 확률 평가 기록 없음) → 어느 방향으로도 쓰지 않음:
        상승이어도 경고 없음, 정상이어도 '배제'로 쓰지 않음 → MISSING_DISCRIMINATOR(APPLICABILITY_UNMET).
        적용 조건이 확인되면(확장 소견 PRETEST_ASSESSED) 상승 → COEXISTENCE_REVIEW."""
        kb = KL.KnowledgeBase.from_dicts([e if e["id"] != "F08" else {**e, "qualifier": {"requires": ["PRETEST_ASSESSED"]}} for e in X.FIXTURE],
                                         "SYNTHETIC_FIXTURE")
        for cat in ("ABNORMAL", "NORMAL"):
            r = run([X.LAB(1, "DDIMER", cat)], kb=kb)
            d = next(x for x in r.residual if x.concept == "DDIMER")
            self.assertEqual(d.cls, "MISSING_DISCRIMINATOR", cat)
            self.assertIn("APPLICABILITY_UNMET", d.state)
            self.assertNotEqual(r.decision, "COEXISTENCE_REVIEW")
        ok = run([X.LAB(1, "DDIMER", "ABNORMAL")], kb=kb, extra=X.extra("PRETEST_ASSESSED", "CONFIRMED_POSITIVE"))
        self.assertEqual(ok.decision, "COEXISTENCE_REVIEW")


class T11(unittest.TestCase):
    def test(self):
        """T11 COPD 악화 가설 없이 COPD 과거력만 → 악화 범위(빈맥)를 적용하지 않는다. 빈맥은 설명되지 않은 지식 없는 잔여로 남고 경고는 없다."""
        r = run([X.V(1, "HR", "120", "bpm")] + X.all_disc_negative(), PRESENT)
        self.assertEqual(cls(r)["HR"], "UNEXPLAINED_NO_KNOWLEDGE")
        self.assertEqual(r.decision, "HOLD_INSUFFICIENT_EVIDENCE")
        self.assertIsNone(r.hypotheses["COPD_EXACERBATION_HYPOTHESIS"])


class T12(unittest.TestCase):
    def test(self):
        """T12 서로 관련된 소견이 여러 번 기록(하지 증상 2회 + DEPENDS_ON 관계인 실신) → 독립 묶음 1개(근거를 여러 번 세지 않음)."""
        r = run([X.P(1, "CC_LEG_PAIN_OR_SWELLING"), X.P(2, "CC_LEG_PAIN_OR_SWELLING", "2100-01-01T10:20"), X.P(3, "CC_SYNCOPE")])
        self.assertEqual(r.decision, "COEXISTENCE_REVIEW")
        self.assertEqual(len(r.alt_groups), 1)


class T13(unittest.TestCase):
    def test(self):
        """T13 동일 근거가 여러 질병을 지지(호흡곤란: COPD 설명 + PE 지지) → 한 번만, COPD 설명으로 분류. PE 근거로 다시 세지 않음 → 경고 없음."""
        r = run([X.P(1, "CC_DYSPNEA")] + X.all_disc_negative())
        self.assertEqual(cls(r)["CC_DYSPNEA"], "EXPLAINED_BY_CHRONIC_STATE")
        self.assertEqual([x.concept for x in r.residual].count("CC_DYSPNEA"), 1)
        self.assertEqual(r.decision, "NO_ADDITIONAL_SIGNAL")


class T14(unittest.TestCase):
    def test(self):
        """T14 다른 질병(PE)이 존재하더라도(합성 사례에서 참값을 알아도) 구별 근거가 전혀 없으면 → 검토 신호를 내지 않는다(보류).
        참값은 입력에 없다 — 알고리즘은 근거로만 판단."""
        r = run([X.P(1, "CC_DYSPNEA"), X.V(2, "HR", "125", "bpm"), X.P(3, "CC_HEMOPTYSIS")])
        self.assertNotEqual(r.decision, "COEXISTENCE_REVIEW")
        self.assertIn(r.decision, ("HOLD_MISSING_INFORMATION", "HOLD_INSUFFICIENT_EVIDENCE"))


class T15(unittest.TestCase):
    def test(self):
        """T15 기록이 모순되거나 정정됨.
        (a) 같은 원천 기록에 서로 다른 내용 → 어댑터가 둘째를 거부(감사 기록), M3 는 '모두 확인 음성' 결론(NO_ADDITIONAL_SIGNAL)을 내지 않고 보류.
        (b) 나중 기록이 이전 양성을 정정(부재) → 최신 상태(확인 음성) 사용."""
        rows = [X.R(9, "CC_LEG_PAIN_OR_SWELLING", value_category="ABSENT"), X.R(9, "CC_LEG_PAIN_OR_SWELLING", value_category="PRESENT")]
        r = run([X.P(1, "CC_DYSPNEA"), X.LAB(2, "DDIMER", "NORMAL"), X.AB(3, "CC_SYNCOPE"),
                 X.LAB(4, "BNP", "NORMAL", value="100", unit="pg/mL")] + rows)
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        self.assertIn("INPUT_CONFLICT_REJECTED_RECORD", r.reasons)
        b = X.asof([X.R(1, "CC_LEG_PAIN_OR_SWELLING", "2100-01-01T09:00", value_category="PRESENT"),
                    X.R(2, "CC_LEG_PAIN_OR_SWELLING", "2100-01-01T10:00", value_category="ABSENT")])
        self.assertEqual(b.state("CC_LEG_PAIN_OR_SWELLING"), "CONFIRMED_NEGATIVE")


class T16(unittest.TestCase):
    def test(self):
        """T16 검사 결과가 판단 시점 이후에 나옴(D-dimer 이상, 이용 가능 12:00 > T 11:00) → 사용하지 않음(대기) → 경고 없음."""
        r = run([X.R(1, "DDIMER", "2100-01-01T12:00", performed_at="2100-01-01T10:00", value="1", unit="x", value_category="ABNORMAL")])
        self.assertNotEqual(r.decision, "COEXISTENCE_REVIEW")
        self.assertNotIn("DISCRIMINATING_FOR_ALT", cls(r).values())


class T17(unittest.TestCase):
    def test(self):
        """T17 지식 그래프에 없는 소견(기침 — HOLD 관계만 있음) → UNEXPLAINED_NO_KNOWLEDGE, 경고 없음."""
        r = run([X.P(1, "CC_COUGH")] + X.all_disc_negative())
        self.assertEqual((cls(r)["CC_COUGH"], r.decision), ("UNEXPLAINED_NO_KNOWLEDGE", "HOLD_INSUFFICIENT_EVIDENCE"))


class T18(unittest.TestCase):
    def test(self):
        """T18 의학 근거 출처가 불명확한 규칙(source 공백) → 지식 로드 거부. 출처 없는 관계가 판정에 쓰이는 경로가 없다."""
        with self.assertRaises(KL.KnowledgeSchemaError):
            kb_with({"id": "X1", "status": "USE", "subject": "CC_CHEST_PAIN", "predicate": "DISCRIMINATES_FOR", "object": "PE", "source": ""})
        with self.assertRaises(KL.KnowledgeSchemaError):
            kb_with({"id": "X2", "status": "USE", "subject": "CC_CHEST_PAIN", "predicate": "DISCRIMINATES_FOR", "object": "PE"})


class T19(unittest.TestCase):
    def test(self):
        """T19 입력 순서만 달라짐(행 순서 무작위 섞기 20회) → 판정·잔여 분류·묶음 동일."""
        rows = [X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%"), X.V(3, "HR", "120", "bpm"), X.P(4, "CC_LEG_PAIN_OR_SWELLING"),
                X.LAB(5, "DDIMER", "ABNORMAL"), X.P(6, "HX_VTE")]
        ref = run(rows)
        rng = random.Random(0)
        for _ in range(20):
            sh = list(rows)
            rng.shuffle(sh)
            r = run(sh)
            self.assertEqual((r.decision, cls(r), r.alt_groups), (ref.decision, cls(ref), ref.alt_groups))


class T20(unittest.TestCase):
    def test(self):
        """T20 같은 사례 반복 실행(10회) → 결과 완전히 동일(결정론적, 무작위 요소 없음)."""
        rows = [X.P(1, "CC_DYSPNEA"), X.P(2, "CC_LEG_PAIN_OR_SWELLING"), X.LAB(3, "DDIMER", "NORMAL")]
        outs = {repr((r.decision, r.reasons, [(x.concept, x.cls, x.relation_ids) for x in r.residual], r.alt_groups))
                for r in (run(rows) for _ in range(10))}
        self.assertEqual(len(outs), 1)


if __name__ == "__main__":
    unittest.main()

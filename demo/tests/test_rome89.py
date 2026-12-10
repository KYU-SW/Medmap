"""89회차: COPD 악화 중등도(Rome, GOLD 2026 Figure 4.2) 파생 규칙 — 전에는 조건을 만드는 곳이 없어 안전 규칙이 발동하지 않았음."""
from medmap_demo.speech import parse87 as P
from medmap_demo.speech import public_demo87 as D

AT = "2026-01-01T10:00:00"


def _rome(t):
    return [o for o in P.parse(t, at=AT)["observations"] if o.get("b09_code") == "rome_moderate_criteria_met"]


def _safety(t):
    return [s["label"] for s in D.run(t)["review"].get("safety", [])]


def test_moderate_when_three_or_more_criteria_known_true():
    d = _rome("호흡수 26회, 맥박 102, 산소포화도 89%, CRP 15, COPD 급성 악화 같습니다")
    assert d and d[0]["polarity"] == "PRESENT"
    assert any("중등도" in x for x in _safety("호흡수 26회, 맥박 102, 산소포화도 89%, CRP 15, COPD 급성 악화 같습니다"))


def test_mild_only_when_at_most_two_can_be_true():
    d = _rome("호흡수 18회, 맥박 80, CRP 3, COPD 급성 악화 같습니다")   # VAS·산소포화도 모름 → 최대 2개
    assert d and d[0]["polarity"] == "ABSENT"
    assert not any("중등도" in x for x in _safety("호흡수 18회, 맥박 80, CRP 3, COPD 급성 악화 같습니다"))


def test_undecided_makes_nothing():
    assert _rome("호흡수 26회, COPD 급성 악화 같습니다") == []
    assert _rome("호흡수 26회, 맥박 102, 산소포화도 95%, COPD 급성 악화 같습니다") == []   # 95% 이상이어도 감소폭 모름


def test_crp_unit_conversion():
    assert _rome("호흡수 26회, 맥박 102, CRP 1.5 mg/dL, COPD 급성 악화 같습니다")[0]["polarity"] == "PRESENT"   # 1.5 mg/dL = 15 mg/L


def test_needs_copd_exacerbation_judgment():
    assert _rome("호흡수 26회, 맥박 102, 산소포화도 89%, CRP 15, 폐렴 의심합니다") == []


def test_severity_rules_now_evaluated_in_public_core():
    assert any("혈역학" in x for x in _safety("혈압 80/50 쇼크 상태이고 폐색전증 의심합니다"))

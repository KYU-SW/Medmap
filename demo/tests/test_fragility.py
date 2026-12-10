"""89회차 판정 취약성 시험."""
from medmap_demo.speech import public_demo87 as P
from medmap_demo.vcore import fragility as FR
from medmap_demo.vcore import mds


def _pe():
    p = mds.packs()["MM:PE"]
    return (p, *mds.build_tree(p, "criteria"))


def test_met_by_single_path_hinges_on_one_fact():
    _p, root, leaves = _pe()
    st = {n: "U" for n in leaves}
    st.update(ctpa_segmental_or_proximal_defect="T", pe_prob_intermediate_or_high="T")
    fr = FR.fragility(root, leaves, st)
    assert fr["state"] == "MET" and fr["min_flips"] == 1
    assert {tuple(h["flip"]) for h in fr["flip_sets"]} == {("ctpa_segmental_or_proximal_defect",), ("pe_prob_intermediate_or_high",)}


def test_two_independent_paths_need_two_flips():
    _p, root, leaves = _pe()
    st = {n: "T" for n in leaves}   # CTPA 경로와 V/Q 경로가 둘 다 충족
    fr = FR.fragility(root, leaves, st)
    assert fr["min_flips"] == 2


def test_undetermined_has_no_fragility():
    _p, root, leaves = _pe()
    fr = FR.fragility(root, leaves, {n: "U" for n in leaves})
    assert fr["state"] == "UNDETERMINED" and fr["min_flips"] is None


def test_public_review_reports_fragility():
    r = P.run("CT 혈관조영에서 분절 결손 보였고 임상 확률 중간이라 폐색전증 확정합니다")
    fr = r["review"]["fragility"]
    assert fr["min_flips"] == 1 and fr["flip_sets"]


def test_conflict_when_criteria_and_refuting_both_met():
    r = P.run("CT 혈관조영에서 분절 결손 보였고 임상 확률 중간인데 디다이머 음성이라 폐색전증 확정합니다")
    assert r["review"]["criteria"]["state"] == "MET" and r["review"]["refuting"]["state"] == "MET"
    assert "conflict" in r["review"]


def test_no_conflict_in_plain_confirmation():
    r = P.run("CT 혈관조영에서 분절 결손 보였고 임상 확률 중간이라 폐색전증 확정합니다")
    assert "conflict" not in r["review"]


def test_conflict_shows_pivot_and_checks():
    r = P.run("CT 혈관조영에서 분절 결손 보였고 임상 확률 중간인데 디다이머 음성이라 폐색전증 확정합니다")
    cf = r["review"]["conflict"]
    prob = next(p for p in cf["pivots"] if p["fact"] == "OBS:PE_CLINICAL_PROBABILITY")
    assert prob["current"].startswith("같은 관찰이 양쪽")
    assert {"HIGH": "CRITERIA", "LOW": "REFUTING"}.items() <= {a["value"]: a["leaves_only"] for a in prob["alternatives"]}.items()
    dd = next(p for p in cf["pivots"] if p["fact"] == "OBS:DDIMER_INTERPRETATION")
    assert dd["alternatives"][0]["value_ko"] == "음성 아님" and dd["alternatives"][0]["leaves_only"] == "CRITERIA"
    assert any("임상 확률" in c["item"] for c in cf["checks"])

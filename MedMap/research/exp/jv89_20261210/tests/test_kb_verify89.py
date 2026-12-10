"""지식 검증기 변이 시험: 결함을 일부러 넣은 합성 지식 → 해당 검사만 잡히는지, 결함 없는 지식은 깨끗한지."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import kb_verify89 as K  # noqa: E402

PROD = {"engine": {"MM:A", "MM:B", "OBS:X", "MM:CTX1", "MM:CTX2"}, "interp": set(), "derived": set(), "labs": set()}
LABS = {"LAB:K"}


def pack(criteria, refuting=(), severity=(), findings=None, dz="MM:TEST"):
    return {"disease": dz, "findings": findings or {}, "criteria": [{"id": f"C{i}", "all_of": c} for i, c in enumerate(criteria, 1)],
            "refuting": [{"id": f"R{i}", "all_of": c} for i, c in enumerate(refuting, 1)],
            "severity": [{"id": f"S{i}", "all_of": c} for i, c in enumerate(severity, 1)]}


F = {
    "k_ge_10": {"kind": "LAB_THRESHOLD", "concept": "LAB:K", "op": ">=", "value": 10},
    "k_lt_5": {"kind": "LAB_THRESHOLD", "concept": "LAB:K", "op": "<", "value": 5},
    "x_pos": {"kind": "OBS_CATEGORY", "code": "OBS:X", "match": ["POS"]},
    "x_neg": {"kind": "OBS_CATEGORY", "code": "OBS:X", "match": ["NEG"]},
}


def run(p, exclusive=()):
    return K.verify([p], PROD, LABS, exclusive)


def checks(r):
    return sorted(i["check"] for i in r["issues"])


def test_clean_pack_has_no_issue():
    r = run(pack([["MM:A", "x_pos"]], refuting=[["x_neg"]], findings=F))
    assert r["issues"] == []


def test_v1_numeric_contradiction():
    assert checks(run(pack([["k_ge_10", "k_lt_5"]], findings=F))) == ["V1"]


def test_v1_category_exclusive():
    assert checks(run(pack([["x_pos", "x_neg"]], findings=F))) == ["V1"]


def test_v1_negation_conflict():
    assert checks(run(pack([["MM:A", "-MM:A"]], findings=F))) == ["V1"]


def test_v2_criteria_and_refuting_overlap():
    r = run(pack([["MM:A"]], refuting=[["MM:B"]], findings=F))
    assert checks(r) == ["V2"] and r["issues"][0]["witness_true"] == ["MM:A", "MM:B"]


def test_v2_not_flagged_when_numerically_exclusive():
    assert checks(run(pack([["k_ge_10"]], refuting=[["k_lt_5"]], findings=F))) == []


def test_v4_safety_rule_without_input_source():
    r = run(pack([["MM:A"]], severity=[["MM:NOPE"]], findings=F))
    assert checks(r) == ["V4"] and r["issues"][0]["leaves"] == ["MM:NOPE"]


def test_v3_any_with_alternative_source_still_reported_but_satisfiable():
    f = dict(F, either={"kind": "ANY", "of": ["MM:A", "MM:NOPE"]})
    r = run(pack([["either"]], findings=f))
    assert checks(r) == ["V3"] and r["issues"][0]["still_satisfiable_without"] is True


def test_v5_undefined_name():
    assert "V5" in checks(run(pack([["foo_bar"]], findings=F)))


def test_exclusive_group_used_only_when_declared():
    p = pack([["MM:CTX1"]], refuting=[["MM:CTX2"]], findings=F)
    assert checks(run(p)) == ["V2"]
    assert checks(run(p, exclusive=[{"MM:CTX1", "MM:CTX2"}])) == []


def test_negated_sourceless_literal_does_not_block():
    assert checks(run(pack([["MM:A", "-MM:NOPE"]], findings=F))) == []

"""발화 해석 시험(합성 의사 발화 45문장, 정답 직접 작성 — 독립 정답 아님). pytest demo/tests"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from medmap_demo.speech import parse87 as P  # noqa: E402
import speech_cases87 as C  # noqa: E402


def key_of(o):
    return o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("vital") or o.get("disease_code")


CASES = [c for name in ("DEV", "HOLDOUT", "ADV", "ADV2", "ADV3") for c in getattr(C, name)]


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_case(c):
    out = P.parse(c["u"], at="2026-12-09T10:00:00")
    j = out["judgment"]
    assert ((j["disease_code"], j["stage"]) if j else None) == (tuple(c["j"]) if c.get("j") else None)
    obs = {}
    for o in out["observations"]:
        if not (o.get("obs_type") == "disease" and o.get("dx_status") == "RULED_OUT"):
            obs.setdefault(key_of(o), []).append(o)
    for k, want in c["obs"].items():
        got = obs.get(k, [])
        if isinstance(want, float):
            assert any(o.get("value") is not None and abs(float(o["value"]) - want) <= max(abs(want) * 0.01, 1e-6) for o in got), (k, want, got)
        elif want in ("PRESENT", "ABSENT", "UNCERTAIN"):
            assert any(o.get("polarity") == want for o in got), (k, want, got)
        else:
            assert any(o.get("value") == want for o in got), (k, want, got)
    for k in c.get("absent_codes", []):
        assert not [o for o in obs.get(k, []) if o.get("polarity") == "PRESENT"], k
    ro = {o.get("disease_code") for o in out["observations"] if o.get("dx_status") == "RULED_OUT"}
    for d in c.get("ruled_out", []):
        assert d in ro, d
    for frag in c.get("text_must_not", []):
        assert frag not in out["parse"]["normalized"], frag

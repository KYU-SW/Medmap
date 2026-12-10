"""결정성 보장 최소 확인 집합·평균 최소 적응형 확인 순서(88회차, medmap_demo/vcore/decisive.py) 시험.
기대값은 공개 지식 묶음(폐색전증 ESC 2019 기준식)에서 직접 계산해 확인한 값이다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from medmap_demo.vcore import decisive as D  # noqa: E402
from medmap_demo.vcore import mds  # noqa: E402

PE = mds.packs()["MM:PE"]


def _unknown(pack):
    _r, leaves = mds.build_tree(pack)
    return {n: "U" for n in leaves}


def test_static_set_is_verified_by_independent_reference():
    t = D.targets_for(PE, _unknown(PE))
    r = D.min_static_set([t])
    assert r["decidable"] and r["size"] == 3
    assert D.verify_guarantee([t], r["items"])                  # 진리표를 쓰지 않는 기준 구현으로 '어떤 결과든 확정' 확인
    assert not D.verify_guarantee([t], r["items"][:-1])         # 하나 빼면 보장 깨짐(최소성)


def test_worst_case_equals_ask_all_from_unknown():
    """발견(88회차): 기준식이 경로들의 OR 이라 배제 확정에는 모든 경로를 깨야 해, 최악 기준 최소 = 전부 확인."""
    t = D.targets_for(PE, _unknown(PE))
    assert D.min_static_set([t])["size"] == D.baseline_ask_all([t])
    assert D.adaptive_depth([t])["worst_case"] == 3


def test_adaptive_expected_beats_fixed_order_on_pe():
    t = D.targets_for(PE, _unknown(PE))
    a = D.adaptive_expected([t])
    assert a["expected"] == 1.75 and D.expected_fixed_order([t]) == 2.75   # 결과 조합 동일 가중 평균


def test_adaptive_never_worse_than_fixed_order_all_packs():
    seen = set()
    for code, p in mds.packs().items():
        if not code.startswith("MM:") or id(p) in seen:
            continue
        seen.add(id(p))
        t = D.targets_for(p, _unknown(p))
        if not D.min_static_set([t])["decidable"] or D.baseline_ask_all([t]) > 7:
            continue
        assert D.adaptive_expected([t])["expected"] <= D.expected_fixed_order([t]) + 1e-9, code


def test_known_result_shrinks_requirement():
    """임상 확률 '높음'을 알면(조건 T) 남은 결정 집합이 줄어든다."""
    st = _unknown(PE)
    st["pe_prob_intermediate_or_high"] = "T"
    t = D.targets_for(PE, st)
    assert D.min_static_set([t])["size"] == 2


def test_cost_is_input_not_invented():
    t = D.targets_for(PE, _unknown(PE))
    assert D.adaptive_expected([t], cost={}) == D.adaptive_expected([t])    # 부담을 주지 않으면 확인 횟수(1)

"""M5 Noisy-OR — **파라미터 sweep 합성 논리 시연**(지식 아님·성능 아님). 모든 확률 값은 명시적으로 임의(ARBITRARY)다.
relations.yaml 에 출처 있는 확률 매개변수가 없으므로 M5 를 지식 기반 방법으로 구현하지 않는다. 실데이터 비교에서 M5 = NOT_EVALUABLE.
보이려는 것(PRIOR_ART P1·P2): COPD 를 '있음'으로 고정하면 공유 소견(호흡곤란)이 PE 에 주는 근거가 explaining away 로
'줄어들 뿐 0 이 되지는 않는다' — PCT(M4)의 완전 흡수(F1)와 다른 점.
모델: 질환 COPD, PE(사전 확률 prior_pe, 서로 독립). 소견 f 는 Noisy-OR: P(f=1 | 부모) = 1 − (1−leak)·Π(1 − p_d)^{d=1}.
"""
from __future__ import annotations

import itertools

ARBITRARY = "ARBITRARY_PARAMETERS — 지식·성능 아님, 논리 시연 전용"


def p_finding(on: dict, edges: dict, leak: float) -> float:
    q = 1.0 - leak
    for d, p in edges.items():
        if on.get(d):
            q *= 1.0 - p
    return 1.0 - q


def posterior_pe(findings: dict, edges: dict, prior: dict, leak: float, fixed: dict) -> float:
    """findings: {f: 0/1}, edges: {f: {disease: p}}, prior: {disease: p}, fixed: {disease: 0/1} 관측 고정. 정확 열거."""
    ds = sorted(prior)
    num = den = 0.0
    for vals in itertools.product((0, 1), repeat=len(ds)):
        on = dict(zip(ds, vals))
        if any(on[d] != v for d, v in fixed.items()):
            continue
        w = 1.0
        for d in ds:
            if d not in fixed:
                w *= prior[d] if on[d] else 1 - prior[d]
        for f, y in findings.items():
            pf = p_finding(on, edges[f], leak)
            w *= pf if y else 1 - pf
        den += w
        if on["PE"]:
            num += w
    return num / den


def sweep():
    """반환: [(파라미터, P(PE)=prior, P(PE|호흡곤란, COPD 미관측), P(PE|호흡곤란, COPD=1), P(PE|호흡곤란+PE전용소견, COPD=1))]."""
    rows = []
    for prior_pe, p_copd, p_pe, leak in itertools.product((0.05, 0.15), (0.6, 0.9), (0.5, 0.8), (0.01, 0.05)):
        edges = {"dyspnea": {"COPD": p_copd, "PE": p_pe}, "pe_only": {"PE": 0.6}}
        prior = {"COPD": 0.3, "PE": prior_pe}
        a = posterior_pe({"dyspnea": 1}, edges, prior, leak, {})
        b = posterior_pe({"dyspnea": 1}, edges, prior, leak, {"COPD": 1})
        c = posterior_pe({"dyspnea": 1, "pe_only": 1}, edges, prior, leak, {"COPD": 1})
        rows.append(((prior_pe, p_copd, p_pe, leak), prior_pe, a, b, c))
    return rows


if __name__ == "__main__":
    print(f"# M5 Noisy-OR sweep — {ARBITRARY}")
    print("| prior_pe, p(COPD→호흡곤란), p(PE→호흡곤란), leak | 사전 | 호흡곤란(COPD 미관측) | 호흡곤란(COPD=1) | +PE 전용 소견(COPD=1) |")
    print("|---|---|---|---|---|")
    for prm, p0, a, b, c in sweep():
        print(f"| {prm} | {p0:.3f} | {a:.3f} | {b:.3f} | {c:.3f} |")

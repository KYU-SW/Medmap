"""EXP-DO-01B PHASE 8 합성 비교(논리 검증 — 성능 아님). 실데이터 없음.
비교 A: 같은 증거·같은 지식 조건에서 M0(01A A, DisMech 만) / M1(M0 + 지식 USE 관계) / M3(coexistence_audit) 의 판정 비교.
비교 B: 01A C1·C2 를 원 적용 조건 그대로(T1, PE 임상 의심 시점) 같은 사례에 적용. 적용 불가(HOLD)는 실패가 아니다.
지식: 지금은 tests/fixtures.py 합성 픽스처(의학 출처 아님). knowledge/relations.yaml 이 생기면 --kb relations 로 같은 표를 다시 만든다.
사용: ~/ai_env/bin/python -B compare_synthetic.py [--kb fixture|relations] > docs/SYNTHETIC_COMPARISON_<kb>.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import fixtures as X  # noqa: E402
import baseline_m1 as M1  # noqa: E402
import coexistence_audit as M3  # noqa: E402
import knowledge_loader as KL  # noqa: E402
import do01_baselines as B01  # noqa: E402

EXAC = M3.ChronicContext(present=True, present_evidence="hx:copd", exacerbation_origin="EXPERIMENTAL_ASSIGNED")

# (id, 설명, 행, 합성 기대 — 설계 의도상 '공존 검토가 필요한 사례인가'(임상 정답 아님))
CASES = [
    ("S01", "공유 소견만(호흡곤란+저산소), 구별 근거 미확인 — 01A F1 형", [X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%")], "UNDETERMINED"),
    ("S02", "공유 소견 + 하지 증상(구별 관계, 합성)", [X.P(1, "CC_DYSPNEA"), X.V(2, "SPO2", "86", "%"), X.P(3, "CC_LEG_PAIN_OR_SWELLING")], "REVIEW"),
    ("S03", "빈맥+빈호흡(악화 범위), 구별 근거 전부 음성 — 01A F5 형",
     [X.V(1, "HR", "120", "bpm"), X.V(2, "RR", "28", "insp/min")] + X.all_disc_negative(), "NO_REVIEW"),
    ("S04", "빈맥+빈호흡, 구별 근거 미확인", [X.V(1, "HR", "120", "bpm"), X.V(2, "RR", "28", "insp/min")], "UNDETERMINED"),
    ("S05", "빈맥 + D-dimer 이상", [X.V(1, "HR", "120", "bpm"), X.LAB(2, "DDIMER", "ABNORMAL")], "REVIEW"),
    ("S06", "객혈(지지만, 구별 관계 없음), 구별 근거 음성", [X.P(1, "CC_HEMOPTYSIS")] + X.all_disc_negative(), "UNDETERMINED"),
    ("S07", "일반 흉통 + 기침(지식 없음)", [X.P(1, "CC_CHEST_PAIN"), X.P(2, "CC_COUGH")], "UNDETERMINED"),
    ("S08", "같은 원천 기록의 D-dimer·하지 증상", [X.LAB(7, "DDIMER", "ABNORMAL"), X.P(7, "CC_LEG_PAIN_OR_SWELLING")], "REVIEW"),
    ("S11", "과거 VTE(위험인자) + D-dimer 미측정", [X.P(1, "CC_DYSPNEA"), X.P(2, "HX_VTE")], "UNDETERMINED"),
    ("S09", "호흡곤란만, 구별 근거 전부 음성", [X.P(1, "CC_DYSPNEA")] + X.all_disc_negative(), "NO_REVIEW"),
    ("S10", "D-dimer 결과 대기(시점 이후)", [X.R(1, "DDIMER", "2100-01-01T12:00", performed_at="2100-01-01T10:00", value="1", unit="x",
                                                     value_category="ABNORMAL")], "UNDETERMINED"),
]


def run(kb):
    rows = []
    for cid, desc, r, exp in CASES:
        a = X.asof(r)
        m0 = B01.baseline_a(a).decision
        m1 = M1.baseline_m1(a, kb)["decision"]
        m4 = M1.baseline_m4_pct(a, kb)["decision"]
        m3 = M3.audit(a, EXAC, kb).decision
        c1 = B01.baseline_c1(a, True).decision
        c2 = B01.baseline_c2(a).decision
        rows.append((cid, desc, exp, m0, m1, m4, m3, c1, c2))
    return rows


def consistent(exp, d, kind):
    """설계 의도와의 논리 일치: REVIEW↔SIGNAL/COEXISTENCE_REVIEW, NO_REVIEW↔NO_SIGNAL/NO_ADDITIONAL_SIGNAL, UNDETERMINED↔HOLD 계열."""
    pos = {"M": ("SIGNAL",), "M3": ("COEXISTENCE_REVIEW",)}[kind]
    neg = {"M": ("NO_SIGNAL",), "M3": ("NO_ADDITIONAL_SIGNAL",)}[kind]
    hold = {"M": ("HOLD",), "M3": ("HOLD_MISSING_INFORMATION", "HOLD_INSUFFICIENT_EVIDENCE")}[kind]
    return {"REVIEW": d in pos, "NO_REVIEW": d in neg, "UNDETERMINED": d in hold}[exp]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", choices=("fixture", "relations"), default="fixture")
    a = ap.parse_args()
    kb = X.kb() if a.kb == "fixture" else KL.load_relations()
    rows = run(kb)
    print(f"# EXP-DO-01B 합성 비교 (지식: {kb.origin}) — 논리 검증, 성능 아님\n")
    print("- 사례 11개는 설계 의도를 시험하려고 만든 합성 사례다.")
    print("- '합성 기대'는 설계상 바라는 동작이며 임상 정답이 아니다.")
    print("- M0 는 DisMech 지식만, M1·M3 는 같은 지식(위 출처)을 쓴다.\n")
    print("## 비교 A — 같은 증거·같은 지식(M0/M1/M3/M4)\n")
    print("- M4 = parsimonious covering 최소 덮개(선행기술 대표, `docs/PRIOR_ART.md` P5).")
    print("- Noisy-OR 은 출처 있는 확률 매개변수가 없어 NOT_APPLICABLE 이다.\n")
    print("| 사례 | 설명 | 합성 기대 | M0 | M1 | M4(PCT) | M3 |\n|---|---|---|---|---|---|---|")
    agree = {"M0": 0, "M1": 0, "M4": 0, "M3": 0}
    for cid, desc, exp, m0, m1, m4, m3, _c1, _c2 in rows:
        agree["M0"] += consistent(exp, m0, "M")
        agree["M1"] += consistent(exp, m1, "M")
        agree["M4"] += consistent(exp, m4, "M")
        agree["M3"] += consistent(exp, m3, "M3")
        print(f"| {cid} | {desc} | {exp} | {m0} | {m1} | {m4} | {m3} |")
    if kb.origin == "SYNTHETIC_FIXTURE":
        print(f"\n설계 의도와 논리 일치 수(11개 중): M0 {agree['M0']}, M1 {agree['M1']}, M4 {agree['M4']}, M3 {agree['M3']}")
        print("- 이 수는 합성 사례를 만든 사람의 의도와 맞는지일 뿐이다. 성능·우월성 근거가 아니다.")
        print("- M3 는 이 의도에 맞춰 설계됐으므로 일치는 순환적이다.\n")
    else:
        import collections
        print("\n- '합성 기대' 열은 합성 픽스처의 관계 의미로 정한 것이다. 실제 지식(relations.yaml)에서는 관계가 다르다.")
        print("  - 예: 좌우 구분 없는 하지 증상은 구별 근거가 아니다(R036).")
        print("  - 예: 객혈은 추가 검토 근거다(R035).")
        print("  - 따라서 일치 수를 세지 않는다.")
        for m, j in (("M0", 3), ("M1", 4), ("M4", 5), ("M3", 6)):
            print(f"- {m} 판정 분포: {dict(collections.Counter(r[j] for r in rows))}")
        print()
    print("## 비교 B — 01A C1·C2 원 적용 조건 유지(T1, PE 임상 의심 시점)\n")
    print("| 사례 | C1 Geneva+D-dimer | C2 COPD-PE 예측인자 |\n|---|---|---|")
    for cid, _d, _e, _m0, _m1, _m4, _m3, c1, c2 in rows:
        print(f"| {cid} | {c1} | {c2} |")
    print("\n- HOLD = 원 규칙의 입력 부족·적용 불가다. 실패가 아니다.")
    print("- C1 은 D-dimer 가 없으면 보류하고, C2 는 부동 자료가 없어 NO_SIGNAL 이 구조적으로 불가하다.")


if __name__ == "__main__":
    main()

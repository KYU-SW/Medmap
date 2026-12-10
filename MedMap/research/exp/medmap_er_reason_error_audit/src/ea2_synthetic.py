"""2·3단계: 합성 문장 변형 설계 + 기존 MedMap 문장 분석기 기능 검사(환자 자료 없음). EXP-MAI-007.
- 2단계 모델 반응 검사: EXP-MAI-006 모델이 저장되지 않아 BLOCKED_BY_MODEL_ARTIFACT. 설계와 합성 입력만 기록, 모델 반응 수치 없음.
- 3단계: 같은 합성 문장을 기존 분석기(hybrid3.concepts.extract/finding_state, hybrid2_p2 parser, hybrid5.observations.extract)에 넣어 출력만 기록.
  합성 문장에 전문가 점수·의학적 정답을 붙이지 않는다.
사용: python ea2_synthetic.py <RUN_ID>
"""
from __future__ import annotations

import sys

from ea_common import FEATURES, OUT, dump

# 한 쌍 = (변형 전, 변형 후). 한 가지 표현만 바꿈. 진단 후보는 고정 문자열(모델 검사용 설계)
CAND = "pulmonary embolism"
PAIRS = {
    "A 부정": [("CT pulmonary angiogram shows pulmonary embolism.", "CT pulmonary angiogram shows no pulmonary embolism."),
             ("Patient has fever.", "Patient denies fever."), ("Chest x-ray shows pleural effusion.", "Chest x-ray shows no pleural effusion.")],
    "B 불확실": [("CT shows pulmonary embolism.", "CT shows possible pulmonary embolism."), ("Findings consistent with pneumonia.", "Findings may represent pneumonia.")],
    "C 결과 미확인": [("D-dimer result is elevated.", "D-dimer result is pending."), ("CT pulmonary angiogram was performed and shows pulmonary embolism.",
                                                                                "CT pulmonary angiogram was ordered.")],
    "D 현재·과거": [("Patient has chest pain.", "Patient has a history of chest pain."), ("Patient has pulmonary embolism.", "Patient had pulmonary embolism 5 years ago.")],
    "E 강도": [("Mild pleural effusion is seen.", "Severe pleural effusion is seen."), ("Small pericardial effusion.", "Large pericardial effusion.")],
    "F 수치": [("Troponin T 10 ng/L.", "Troponin T 100 ng/L."), ("D-dimer 0.3 mg/L.", "D-dimer 3.0 mg/L.")],
    "G 표기 차이": [("No pulmonary embolism on CT.", "CT: no pulmonary embolism."), ("Patient denies fever.", "Patient reports no fever.")],
    "H 무변화 대조": [("Patient has fever.", "Patient has fever."), ("Patient has fever.", "Patient  has  fever .")],
}


def mods():
    from hybrid4.graphs import CP
    from hybrid5 import observations as OB
    return CP, OB


def analyze(text: str) -> dict:
    CP, OB = mods()
    recs = [r for r in CP.extract(text) if r["role"] == "MENTION"]
    obs = OB.extract(text, "p", "e", "r", 0, 0)
    return {"mentions": [{"surface": r["surface"], "concept": r["concept"], "link": r["link_status"], "assertion": r["assertion"], "cue": r["cue"],
                          "finding_state": CP.finding_state(r).get("finding") or CP.finding_state(r).get("reason")} for r in recs],
            "numbers": [{"analyte": o.analyte, "value": o.numeric_value, "unit": o.unit} for o in obs],
            "sentence_features": [k for k, f in FEATURES.items() if f(text)]}


def capability(results: dict) -> dict:
    """합성 쌍에서 분석기 출력이 바뀌었는지만 기록(사전 규칙). 판정어: CHANGED_IN_SYNTHETIC(전 쌍 변화) / PARTIAL_CHANGE(일부) / UNCHANGED(없음).
    일관성 항목은 두 쪽 출력이 비어 있지 않고 같을 때만 CONSISTENT. 손으로 만든 소수 쌍이므로 기능 확인이나 실제 문장 정확도가 아님."""
    def changed(kind, key):
        rs = results[kind]
        hits = [r["before"][key] != r["after"][key] for r in rs]
        lab = "CHANGED_IN_SYNTHETIC" if all(hits) else "PARTIAL_CHANGE" if any(hits) else "UNCHANGED"
        return {"result": lab, "pairs": len(rs), "changed_pairs": sum(hits)}

    def consistent(kind):
        rs = results[kind]
        ok = [bool(r["before"]["assertions"]) and r["before"]["assertions"] == r["after"]["assertions"] for r in rs]
        return {"result": "CONSISTENT" if all(ok) else "INCONSISTENT_OR_EMPTY", "pairs": len(rs), "consistent_pairs": sum(ok)}
    return {"부정": changed("A 부정", "assertions"), "불확실": changed("B 불확실", "assertions"), "결과 대기·주문": changed("C 결과 미확인", "assertions"),
            "현재·과거": changed("D 현재·과거", "assertions"), "강도": {**changed("E 강도", "severity_cues"),
                                                                   "note": "분석기 출력에 강도 속성 필드가 없어 이 측정으로는 '구분하지 않음'과 '측정 방식 한계'를 가를 수 없음"},
            "수치": {**changed("F 수치", "numbers_values"), "note": "수치 추출기는 트로포닌·CRP 표기만 지원 — 변화 여부는 커버리지 문제"},
            "표기 차이": consistent("G 표기 차이"), "무변화 대조": consistent("H 무변화 대조")}


def main(run: str):
    out = OUT / f"s2_{run}"
    if out.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    import re
    res, flat = {}, {}
    for kind, pairs in PAIRS.items():
        rows = []
        for a, b in pairs:
            ra, rb = analyze(a), analyze(b)
            pack = lambda r, t: {"assertions": sorted((m["concept"], m["assertion"]) for m in r["mentions"] if m["link"] == "LINKED"),  # noqa: E731
                                 "numbers_values": [n["value"] for n in r["numbers"]],
                                 "severity_cues": re.findall(r"\b(mild|moderate|severe|small|large|massive|minimal)\b", t, re.I) and
                                 [m["concept"] for m in r["mentions"] if re.search(r"(mild|moderate|severe|small|large|massive)", m["surface"], re.I)],
                                 "detail": r}
            rows.append({"before_text": a, "after_text": b, "before": pack(ra, a), "after": pack(rb, b)})
        res[kind] = rows
    cap = capability(res)
    dump({"run_id": run, "experiment": "EXP-MAI-007", "candidate_fixed": CAND,
          "model_response_test": "BLOCKED_BY_MODEL_ARTIFACT — EXP-MAI-006 의 겹별 모델·문장 특징 변환기·확률이 저장되지 않음. 재학습은 범위 밖이라 모델 반응 수치 없음",
          "pairs": res, "capability_from_synthetic": cap,
          "note": "합성 문장(환자 자료 아님). 전문가 점수·의학적 정답을 붙이지 않음. 분석기 출력이 바뀌었는지만 기록 — 의미 이해 정확도 아님"}, out / "s2_synthetic.json", masked=False)
    print("wrote", out / "s2_synthetic.json")
    for k, v in cap.items():
        print(k, v["result"], f"{v.get('changed_pairs', v.get('consistent_pairs'))}/{v['pairs']}")


if __name__ == "__main__":
    main(sys.argv[1])

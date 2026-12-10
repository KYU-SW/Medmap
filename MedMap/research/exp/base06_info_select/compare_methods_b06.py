"""BASE-06 §6 추가 정보 선택 방식 비교(합성 사례 — 우열 주장 아님, 같은 사례·같은 사전 정의 기준에서 행동 차이 기록).
A 제품 DDXPlus 정보이득(medmap/next_information.py): IG = H(사후) − Σ P(답)·H(사후|답), P(답|질환) = DDXPlus 학습표. → 신기능 영역 적용 불가(사유 기록), 재사용 가능 부분만 표시
B 단순 미확인 정보 목록: 후보 생성 순서 그대로(제외·우선순위·판단 변화 없음)
C 진료지침 기반 우선순위: BASE-06 select(what_if=False) — 안전성·지침상 필요·목적 규칙만
D 조건부 판단 변화 기반: BASE-06 select(what_if=True)
평가 기준(사전 정의, tests/expected_b06.yaml selection_criteria): 핵심 포함(must_in_top), 권고 금지(must_not), 안전성 필수(safety)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import yaml  # noqa: E402

import cases_b06 as C6  # noqa: E402
import info_select_b06 as IS  # noqa: E402
import runner_b06 as RN  # noqa: E402

A_ANALYSIS = {
    "method": "A 제품 DDXPlus 정보이득(INTERNAL_IG, STEP16B)",
    "applicable_to_renal": False,
    "reasons": ["사후 확률·P(답|질환) 표가 DDXPlus 49질환·DDXPlus 문항 공간 전용 — AKI·CKD 개념·신기능 검사 문항이 없음",
                "신기능 영역의 실제 임상 확률(검사 결과 분포)을 확인할 수 없음 — DDXPlus 확률과 섞지 않음(BASE-06 지시)",
                "검사 결과 확률 없이 IG 를 계산하면 균등·임의 확률 가정이 됨 — 금지"],
    "reused": ["이미 답한 항목 제외(eligibility) → BASE-06 '유효 결과 있음' 제외", "중단 상태(MAX_QUESTIONS·NO_ELIGIBLE_QUESTION) → 핵심 1~3개·후보 없음 표시",
               "동점 결정 규칙(번호 오름차순) → 같은 등급·같은 행동 종류 안에서 항목 id 순"],
    "not_reused": ["IG 수식 자체(확률 필요)"]}


def method_b(case, T):
    v, r = RN.run_case(case, T)
    c = IS.candidates(v, r)
    return list(c), []


def method_c(case, T):
    s = IS.select(case, T, what_if=False)
    return [x["item"] for x in s["top"]], [x["item"] for x in s["safety"]]


def method_d(case, T):
    s = IS.select(case, T, what_if=True)
    return [x["item"] for x in s["top"]], [x["item"] for x in s["safety"]]


def evaluate(top, safety, crit, full_list=False):
    t3 = top if full_list else top[:3]
    shown = set(t3) | set(safety)
    return {"must_in_top_hit": [x for x in crit.get("must_in_top", []) if x in t3], "must_in_top_miss": [x for x in crit.get("must_in_top", []) if x not in t3],
            "forbidden_recommended": [x for x in crit.get("must_not", []) if x in shown], "safety_missing": [x for x in crit.get("safety", []) if x not in safety and x not in t3]}


def main():
    exp = yaml.safe_load((HERE / "tests" / "expected_b06.yaml").read_text(encoding="utf-8"))["selection_criteria"]
    out = {"A": A_ANALYSIS, "cases": {}, "note": "합성 사례·사전 정의 기준에서의 행동 차이. 실제 성능·우월성 주장 아님(BASE-07 에서 실제 비교)"}
    tot = {m: {"miss": 0, "forbidden": 0, "safety_missing": 0} for m in "BCD"}
    for cid, crit in exp.items():
        case = C6.CASES[cid]
        res = {}
        for m, f in (("B", method_b), ("C", method_c), ("D", method_d)):
            top, saf = f(case, C6.T0)
            e = evaluate(top, saf, crit)
            res[m] = {"top_or_list_first3": top[:3], "safety": saf, **e}
            tot[m]["miss"] += len(e["must_in_top_miss"])
            tot[m]["forbidden"] += len(e["forbidden_recommended"])
            tot[m]["safety_missing"] += len(e["safety_missing"])
        out["cases"][cid] = res
    out["totals"] = tot
    (HERE / "outputs" / "compare_methods_b06.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(tot, ensure_ascii=False))


if __name__ == "__main__":
    main()

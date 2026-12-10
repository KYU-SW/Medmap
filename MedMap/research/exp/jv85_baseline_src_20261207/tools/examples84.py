"""84회차 실제 출력 사례(지시 19절 7유형) — 합성 구조화 사례를 run2 + plan(T3) + update2 로 실행한 결과에서 지시 12절 구조로 조립(문장 생성 없음, 계산 필드 그대로).
출력: docs/OUTPUT_EXAMPLES_84.md · outputs/output_examples_84.json"""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
from jv import acquire as AQ, pipeline as P  # noqa: E402
import cases84 as G  # noqa: E402
from ctrl_cases import CTPA, LATER, T2, code  # noqa: E402

F = {c["case"]["case_id"]: c for c in G.full_cases()}
PICK = [("판단이 타당하고 추가 검사가 필요하지 않은 경우", "f01", None),
        ("판단 근거가 부족하고 대안 질환 검토가 필요한 경우", "f10", None),
        ("질문으로 질환 간 구별 근거가 확보되는 경우", "f05", [code("MM:HX_COPD_DIAGNOSED", name="COPD history", t=T2, av=LATER)]),
        ("질문 후 검사 필요성이 사라지는 경우", "f07", [code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", name="hyperglycemia symptoms", t=T2, av=LATER)]),
        ("질문 이후에도 객관적인 검사가 필요한 경우", "f16", None),
        ("기존 질환과 새로운 질환이 함께 검토되는 경우", "f11", None),
        ("실제 검사 결과 이후 판단이 변경되는 경우", "f02", [CTPA("NORMAL", t=T2, av=LATER)])]
RV = "2026-01-01T12:30:00+00:00"


def narrate(o, pl):
    E = o["explanation"]
    return {
        "현재 의료진 판단": f"{o['judgment']['disease_text']} · {o['judgment']['stage']}",
        "인용 근거 확인": E["B_cited_facts"] or ["인용 없음"],
        "판단 검토": o["states"],
        "판단 이유": {"계산 추적": E["A_trace"], "근거 가치": E["C_evidence_value"], "부족·문제": E["D_missing"]},
        "혼동 가능한 질환": [{"질환": a.get("label") or a["disease"], "역할": a["role"], "공유": a.get("shared"), "차별": a.get("candidate_specific_evidence") or a.get("candidate_specific")}
                       for a in o["alternatives"] + o["comorbidity"]],
        "검증 문제": [f"{p['id']}: {p['why']}" for p in pl["problems"]],
        "해결 가능성(문제별)": pl["situations"],
        "다음 확인(질문·기록·의료진 평가)": [{"항목": q["key"], "방법": q.get("method_q"), "해결하려는 문제": q["addresses"],
                                   "응답별(현재 판단)": q.get("by_answer_current"), "구별": q.get("pairs"), "이것만으로 해결 못 하는 문제": q.get("cannot_resolve")} for q in pl["questions"][:6]],
        "추가 검사": [{"검사": t["names"], "상태": t["test_status"], "이유": t["why"], "해결하려는 문제": t["addresses"], "적용 조건": t["applicability"],
                   "구별": t["distinguish"], "한계": t["limits"], "최종 결정": t["final_decision"]} for t in pl["tests"][:6]],
        "제안하지 않은 검사 조건(지침 검사 항목 없음)": [u["key"] for u in pl.get("unproposed_test_conditions") or []],
        "판단할 수 없는 부분": E["I_cannot_judge"],
    }


def main():
    out, md = [], ["# 84회차 실제 출력 사례(합성 구조화 입력 — 실제 환자 아님, 자체 개발 시험 사례)", ""]
    for title, cid, answer in PICK:
        c = F[cid]["case"]
        o = P.run2(c)
        pl = AQ.plan(c, o, "T3")
        rec = {"title": title, "case": F[cid]["name"], "before": narrate(o, pl)}
        if answer:
            u = P.update2(c, o, answer, RV)
            c2 = dict(c, observations=list(c["observations"]) + [dict(x, origin="REAL_FOLLOWUP") for x in answer], review_at=RV)
            pl2 = AQ.plan(c2, u["updated"], "T3")
            rec["actual_answer"] = [x.get("name") or x.get("b09_code") for x in answer]
            rec["after"] = {"변경된 환자 정보": rec["actual_answer"], "달라진 판단": u["changes"]["states"], "기준 상태": u["changes"]["criteria"],
                            "달라진 조건": u["changes"]["leaf_changes"], "다음 확인·검사": narrate(u["updated"], pl2)["다음 확인(질문·기록·의료진 평가)"][:4],
                            "검사 상태": [(t["names"], t["test_status"]) for t in pl2["tests"]], "남은 검증 문제": [p["id"] for p in pl2["problems"]]}
        out.append(rec)
        md += [f"## {title} — {F[cid]['name']}", "", "```json", json.dumps(rec, ensure_ascii=False, indent=1, default=str)[:7000], "```", ""]
    (H / "outputs" / "output_examples_84.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    (H / "docs" / "OUTPUT_EXAMPLES_84.md").write_text("\n".join(md) + "\n")
    print("ok", len(out))


if __name__ == "__main__":
    main()

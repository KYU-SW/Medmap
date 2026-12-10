"""실제 출력 사례(지시 15절 G) — 합성 구조화 사례를 JV v0.2 run2 로 실행한 출력에서 그대로 조립(문장 생성 없음).
출력: docs/OUTPUT_EXAMPLES.md · outputs/output_examples.json"""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
from jv import pipeline as P  # noqa: E402
import ctrl_cases as CC  # noqa: E402
import validity_cases as VC  # noqa: E402

ALL = {c["case"]["case_id"]: c for c in CC.cases()} | {c["case"]["case_id"]: c for c in VC.cases()}
PICK = [("타당한 의심 판단과 그 이유", "v02"), ("확정 근거가 부족한 판단과 그 이유", "v03"),
        ("의료진 인용 사실이 잘못됐지만 질환 가설은 유지할 수 있는 사례", "c7a"), ("다른 질환과 혼동할 수 있는 사례", "c9a"),
        ("질문으로 추가 구별 가능한 사례", "c12a"), ("질문으로 충분하지 않아 검사가 필요한 사례", "c13a"), ("추가 질문과 검사가 불필요한 사례", "c21a"),
        ("일반 관계만 있는 비특이 소견(피로) — 의심 충분성 불명", "v20")]


def short(o):
    E = o["explanation"]
    return {"판단": o["judgment"], "상태": o["states"], "알고리즘별 상태": o["states_by_algorithm"], "인용 근거만의 상태": o["cited_only_states"],
            "판정 이유(계산 추적)": E["A_trace"], "인용 사실": E["B_cited_facts"], "근거 가치": E["C_evidence_value"], "부족·문제 이유": E["D_missing"],
            "충족 경로(미확인 조건)": E["D_paths"], "대안·동반": E["E_alternatives"], "공통 소견만 후보 수": o["shared_only_count"],
            "질문": E["F_questions"][:8], "검사": E["G_tests"][:8], "논증(설명 알고리즘)": E["H_argument"][:6], "판단 불가 부분": E["I_cannot_judge"],
            "안전 우선": [u["label"] for u in o["urgent"]], "한계": o["limits"]}


def main():
    out, md = [], ["# JV v0.2 실제 출력 사례(합성 구조화 입력 — 실제 환자 아님, 자체 개발 시험 사례)", ""]
    for title, cid in PICK:
        c = ALL[cid]
        o = P.run2(c["case"])
        s = short(o)
        out.append({"title": title, "case_id": cid, "name": c["name"], "output": s})
        md += [f"## {title} — {c['name']}", "", "```json", json.dumps(s, ensure_ascii=False, indent=1, default=str)[:6000], "```", ""]
    (H / "outputs" / "output_examples.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    (H / "docs" / "OUTPUT_EXAMPLES.md").write_text("\n".join(md) + "\n")
    print("ok", len(out))


if __name__ == "__main__":
    main()

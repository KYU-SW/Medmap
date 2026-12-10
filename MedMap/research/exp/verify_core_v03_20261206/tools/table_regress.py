"""outputs/<폴더>/summary.json → docs/REGRESSION_TABLE.md (손으로 쓴 숫자 없음). 사용: python -I tools/table_regress.py regress_v3"""
import json, sys
from pathlib import Path
A = Path(__file__).resolve().parents[1]; N = sys.argv[1]
S = json.loads((A / "outputs" / N / "summary.json").read_text())
F = ["SUPPORT_FOUND", "PATIENT_EVIDENCE_INSUFFICIENT", "KNOWLEDGE_MISSING", "JUDGMENT_LINK_FAILED", "CONFLICT_FOUND", "NEEDS_FURTHER_CHECK"]
L = [f"# 회귀 확인 — DiagBench 공개 DEV({S['n']} 사례 · 오류 {S['errors']} · {S['sec']}초, `outputs/{N}`)", "",
     "같은 입력·같은 의사 판단 개념(기존 엔진 연결 h). 시간 정보 없음 → 모든 관측을 판단 이전으로 봄. 진단 기준 호출 끔. 플래그는 겹침.", "",
     "| 기존 상태(n) | " + " | ".join(F) + " |", "|---|" + "---|" * len(F)]
for st in ("SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE"):
    L.append(f"| {st}({S[st]['n']}) | " + " | ".join(str(S[st]["flags"].get(f, 0)) for f in F) + " |")
L += ["", "| 기존 상태 | 기존 임상 지지 0 → 지지 확인 | 기존 언급만 → 지지 확인 | 기존 임상 지지 ≥1 → 지지 확인 | 최종 일치: 지지 확인 / 그 외 |", "|---|---|---|---|---|"]
for st in ("SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE"):
    x = S[st]; m = x["match_final_by_support_found"]
    L.append(f"| {st} | {x['old_clin0_now_support_found']}/{x['old_clin0']} | {x['old_mention_only_now_support_found']}/{x['old_mention_only']} | "
             f"{x['old_clin_ge1_now_support_found']}/{x['old_clin_ge1']} | {m['yes'][0]}/{m['yes'][1]} · {m['no'][0]}/{m['no'][1]} |")
L += ["", "제외 사유(관측 수): " + " · ".join(f"{st} {S[st]['excluded_reasons']}" for st in ("SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE"))]
(A / "docs" / "REGRESSION_TABLE.md").write_text("\n".join(L) + "\n"); print("\n".join(L))

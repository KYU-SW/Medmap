"""시연 출력(합성만): 사례별 추가 확인 정보 선택 결과(outputs/demo/<사례>.json) + 요약(outputs/demo_summary_b06.json) + 재평가(S16) + 출처표(docs/SOURCE_TABLE_B06.md)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b06paths  # noqa: E402,F401
import yaml  # noqa: E402

import cases_b06 as C6  # noqa: E402
import info_select_b06 as IS  # noqa: E402
import runner_b06 as RN  # noqa: E402

O = HERE / "outputs" / "demo"


def main():
    O.mkdir(parents=True, exist_ok=True)
    summ = {}
    for cid, case in C6.CASES.items():
        v, r = RN.run_case(case, C6.T0)
        s = IS.select(case, C6.T0, v, r)
        keep = {k: s[k] for k in ("as_of", "contradictions", "top", "safety", "pending_results", "planned_future", "excluded", "policy")}
        keep["all_candidates"] = [{k: x[k] for k in ("item", "label", "kind", "tier", "tier_label", "tier_basis", "info_state", "needs", "conditional_value", "repeat_required")} for x in s["all_candidates"]]
        keep["review_brief"] = [{"concept": b["concept"], "existence": b["existence"]["status"], "differential": [d["candidate"] for d in b["differential"]["candidates"]],
                                 "potential_rules": b["potential_rules"][:8], "pending_information": b.get("pending_information")} for b in v["reviews"]]
        keep["safety_review"] = {"shown": [x["action"] for x in v["safety"]["items"]], "held_for_context": [h["rule"] for h in v["safety"]["held_for_context"]]}
        keep["hypothesis_leaks"] = v["hypothesis_leaks"]
        (O / f"{cid}.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        summ[cid] = {"title": case["title"], "top": [(x["item"], x["tier"], x["info_state"], x["value_status"]) for x in s["top"]], "safety": [x["item"] for x in s["safety"]],
                     "pending": [x["item"] for x in s["pending_results"]], "planned": [x["item"] for x in s["planned_future"]],
                     "excluded": {x["item"]: x["excluded_reason"] for x in s["excluded"]}, "n_candidates": len(s["all_candidates"]),
                     "contradictions": len(s["contradictions"]), "leaks": len(v["hypothesis_leaks"])}
    re1 = IS.reevaluate(C6.S16_BEFORE, C6.T0, C6.S16_AFTER, C6.T0)
    re2 = IS.reevaluate(C6.S16_AFTER, C6.T0, C6.S16_CORR, C6.T0)
    (O / "S16_reevaluation.json").write_text(json.dumps({"new_info": re1, "correction": re2}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    summ["S16"] = {"new_info": {k: re1[k] for k in ("judgment_changes", "resolved_or_no_longer_needed", "newly_needed", "top_before", "top_after")},
                   "correction": {k: re2[k] for k in ("judgment_changes", "resolved_or_no_longer_needed", "newly_needed", "top_before", "top_after")}}
    (HERE / "outputs" / "demo_summary_b06.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    kb = yaml.safe_load((HERE / "knowledge" / "info_items_b06.yaml").read_text(encoding="utf-8"))
    q = {x["item"]: x["status"] for x in json.loads((HERE / "outputs" / "quote_verification_b06.json").read_text(encoding="utf-8"))}
    L = ["# 추가 확인 정보 항목 의료 근거·출처표(knowledge/info_items_b06.yaml 에서 생성)\n", "| 항목 | 행동 종류 | 목적 | 해결 literal | 전제·의존 | 출처 | 위치 | 인용 대조 |", "|---|---|---|---|---|---|---|---|"]
    for iid, it in kb["items"].items():
        s = it.get("source") or {}
        pre = (str(it.get("prerequisite")) if it.get("prerequisite") else "") + (f" 필요:{it['requires']}" if it.get("requires") else "") + (" 3개월 뒤만" if it.get("timing") else "")
        L.append(f"| {iid} | {it['kind']} | {','.join(it.get('purposes', []))} | {', '.join(it.get('resolves', [])) or '-'} | {pre or '-'} | {s.get('id')} | {s.get('location')} | {q.get(iid)} |")
    L.append("\n비용·시간·침습성: 출처 있는 값 없음 → 모두 미확인(순위에 쓰지 않음). 행동 종류 순서 근거: " + kb["kind_order_basis"])
    L.append("\n안전성 맥락: " + "; ".join(f"{k} → {v['label']}(필요 {v['requires_true_any']})" for k, v in kb["safety_context"].items()))
    (HERE / "docs" / "SOURCE_TABLE_B06.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(len(summ), "cases")


if __name__ == "__main__":
    main()

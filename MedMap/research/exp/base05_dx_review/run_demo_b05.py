"""시연 결과 생성(합성만): 사례별 출력 계약(outputs/demo/*.json), 소견 대조 표(outputs/finding_contrast_b05.csv), 시간 재검토(outputs/demo/timeline.json),
근거 의존성·정정 영향(outputs/demo/dependency_*.json), 제품 슬롯 대응(outputs/demo/product_slots_C07.json), 요약(outputs/demo_summary.json)."""
from __future__ import annotations

import csv
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b05paths  # noqa: E402,F401
import cases_b05 as C  # noqa: E402
import contract_b05 as CT  # noqa: E402
import runner_b05 as RN  # noqa: E402
import timeline_b05 as TL  # noqa: E402

OUT = HERE / "outputs" / "demo"


def dump(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    summ, rows = {}, []
    for cid, case in C.CASES.items():
        for T in RN.at_offsets(case):
            tag = f"{cid}@{(T - C.T0).total_seconds() / 3600:+g}h"
            v, r = RN.run_case(case, T)
            if v["status"] != "OK":
                summ[tag] = {"title": case["title"], "status": v["status"]}
                dump(f"{cid}.json", {"status": v["status"], "reason": v["reason"]})
                continue
            c = CT.to_contract(v)
            bad = CT.validate(c)
            dump(f"{tag.replace('@', '_at_')}.json", c)
            summ[tag] = {"title": case["title"], "status": "OK", "contract_violations": bad,
                         "per_hypothesis": [{"concept": b["concept"], "existence": b["existence"]["status"], "claimed": b["claimed_attributes"],
                                             "categories": {k: len(x) for k, x in b["findings_by_category"].items() if x},
                                             "contradictions": [d["rule"] for d in b["contradicting"]],
                                             "candidates": [d["candidate"] for d in b["differential"]["candidates"]],
                                             "coexistence_reviews": [d["candidate"] for d in b["differential"]["coexistence_reviews"]],
                                             "info_needs": {k: len(x) for k, x in b["info_needs"].items() if isinstance(x, list) and x and k != "dropped_already_available"},
                                             "info_dropped_already_available": len(b["info_needs"]["dropped_already_available"])} for b in v["reviews"]],
                         "self_support_violations": len(v["self_support_violations"]), "safety_items": len(v["safety"]["items"])}
            for b in v["reviews"]:
                for x in b["findings"]:
                    rows.append({"case": tag, "hypothesis": b["concept"], "event_id": x["event_id"], "concept": x["concept"], "value": x["value"], "unit": x["unit"],
                                 "contract_status": x["contract_status"], "abnormality": x["abnormality"], "category": x["category"], "all": "".join(x["all_categories"]),
                                 "rules": ";".join(str(rr.get("rule")) for rr in x["relations"] if rr.get("rule")),
                                 "why": " | ".join(rr["why"] for rr in x["relations"])})
            if cid == "C07":
                dump("product_slots_C07.json", {"no_concept_mapping": CT.to_doctor_view_extensions(c),
                                                "with_product_concepts_ddxplus": CT.to_doctor_view_extensions(c, product_concepts={"DDXPLUS:49_CLASSES_NO_RENAL"})})
            if cid == "C10":
                d = v["_deps"]
                dump("dependency_C10.json", {"AKI_support": d.summary_for("state:MM:AKI_CRITERIA_MET"),
                                             "dependents_of_c2": d.dependents("c2:raw"), "dependents_of_c1": d.dependents("c1:raw")})
            if cid == "C11" and T == C.T0:
                dump("dependency_C11_T0.json", {"dependents_of_c2_before_correction": v["_deps"].dependents("c2:raw")})
    with (HERE / "outputs" / "finding_contrast_b05.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    tl = TL.run_timeline()
    dump("timeline.json", tl)
    summ["TIMELINE"] = [{"step": s["step"], "no_future_leakage": s["no_future_leakage"], "active": [(a["concept"], a["existence"], a["aki_stage"], a["differential"]) for a in s["summary"]["active"]],
                         "changes": len(s["diff_vs_previous"].get("changes", [])),
                         "linked_new_inputs": [n["input"] for n in s["diff_vs_previous"].get("new_inputs_in_window", []) if n["linked_to_changed_finding"]]} for s in tl]
    (HERE / "outputs" / "demo_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(len(summ), "cases", len(rows), "finding rows", sum(1 for s in summ.values() if isinstance(s, dict) and s.get("contract_violations")), "contract violation cases")


if __name__ == "__main__":
    main()

"""85회차 MIMIC 트랙 집계(숫자만) — local_protected/mimic85_tracks_*.jsonl → outputs/real/mimic85_tracks_agg.json. safe_run 으로만."""
import json
from collections import Counter
from pathlib import Path
H = Path(__file__).resolve().parents[2]
R = [json.loads(l) for k in (0, 1) for l in (H / "local_protected" / f"mimic85_tracks_{k}.jsonl").open()]
ok = [r for r in R if not r.get("error")]
C = Counter()
for r in ok:
    C["stage_" + r["stage_B"]] += 1
    C["support_" + r["support"]] += 1
    for x in r["reasons"]:
        C["reason_" + x] += 1
    C["future_in_input_total"] += r["future_in_input"]
    C["claim_errors_total"] += r["claim_errors"]
    C["contract_total"] += r["contract"]
    C["has_ntprobnp_input"] += int(bool(r["inputs"].get("NTPROBNP")))
    C["has_ddimer_input"] += int(bool(r["inputs"].get("OBS:DDIMER_INTERPRETATION")))
    C["ntprobnp_pair_positive_in_both"] += int(any("POSITIVE_IN_BOTH" in l for l in r["ntprobnp_pairs"]))
    C["ntprobnp_pairs_any"] += int(bool(r["ntprobnp_pairs"]))
    C["ctpa_status_" + (r["ctpa_status"][0] if r["ctpa_status"] else "NONE")] += 1
    C["ddimer_status_" + (r["ddimer_status"][0] if r["ddimer_status"] else "NONE")] += 1
    C["troponin_t_not_used_cases"] += int(bool(r["notused"].get("TROPONIN_T_CONVENTIONAL_ASSAY")))
    ref = r["ref"]
    C["ref_admission_found"] += int(ref["admission_found"])
    for d, code in (("HF", "MM:HEART_FAILURE"), ("MI", "MM:MYOCARDIAL_INFARCTION"), ("PNEUMONIA", "MM:PNEUMONIA")):
        pres = code in r["alts"]
        C[f"{d}_ref_pos_n"] += int(ref[d])
        C[f"{d}_ref_pos_presented"] += int(ref[d] and pres)
        C[f"{d}_ref_neg_n"] += int(ref["admission_found"] and not ref[d])
        C[f"{d}_ref_neg_presented"] += int(ref["admission_found"] and not ref[d] and pres)
    C["source_category_" + (r.get("ctpa_source") or {}).get("source_category", "UNKNOWN")] += 1
    if "E" in r:
        e = r["E"]
        C["E_n"] += 1
        C["E_label_" + e["label"]] += 1
        evaluated = e.get("evaluation_status") == "EVALUATED" and isinstance(e.get("consistent"), bool)
        C["E_evaluated"] += int(evaluated)
        C["E_not_evaluated"] += int(not evaluated)
        C["E_consistent"] += int(evaluated and e["consistent"])
        C["E_after_" + str(e["after"])] += 1
        C["E_claim_errors_after"] += e["claim_errors_after"]
        C["E_contract_after"] += e["contract_after"]
out = {"prereg": "docs/PREREG_MIMIC85_TRACKS.md", "n_cases": len(R), "errors": len(R) - len(ok), "counts": dict(sorted(C.items())),
       "note": "실제 기록 기반 통제·후향(간접 가설). 퇴원 진단은 참고일 뿐 판단 타당성 정답 아님."}
(H / "outputs" / "real" / "mimic85_tracks_agg.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("done")

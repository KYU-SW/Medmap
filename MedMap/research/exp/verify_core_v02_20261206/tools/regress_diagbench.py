"""회귀 확인: DiagBench 공개 DEV 535(PMC·MTSamples 공개 증례) — 81회차 감사(b19_review_suff_20261206/RV_F0)와 같은 입력·같은 의사 판단 개념(엔진이 연결한 h)으로
검증 코어를 실행해, 기존 SUPPORTED 결함(환자 임상 지지 0 인데 SUPPORTED · 질환 언급만으로 SUPPORTED)이 새 코어에서 '지지 근거 확인'으로 나오지 않는지 센다.
출력(숫자·사례 ID만, 문장 없음): outputs/regress/rows.jsonl · summary.json · 종료 코드 3 = 사례 오류 있음.
시간 정보가 없는 자료라 모든 관측을 판단 시점 이전으로 본다(시간 검증은 이 회귀에서 안 됨). 진단 기준 호출은 끔(속도, 기준 묶음 10질환뿐)."""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

A = Path(__file__).resolve().parents[1]
EXP = A.parent
sys.path.insert(0, str(A))
sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
from vcore import core  # noqa: E402

RV = EXP / "b19_review_suff_20261206" / "outputs" / "RV_F0" / "rows.jsonl"
TRUTH = EXP / "base18_eval" / "outputs" / "g" / "multidx_truth_public.jsonl"


def main():
    import d2_judge as J
    out_dir = A / "outputs" / __import__("os").environ.get("REG_OUT", "regress")
    if out_dir.exists() and any(out_dir.iterdir()):
        sys.exit(f"출력 폴더가 이미 있음(덮어쓰기 금지): {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    rv = {r["id"]: r for r in (json.loads(x) for x in RV.read_text().splitlines())}
    truth = {t["note_id"]: t for t in (json.loads(x) for x in TRUTH.read_text().splitlines())}
    raw = {}
    for src in ("PMCOA", "MTSamples"):
        raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
    rows, errs, t0 = [], [], time.time()
    with open(out_dir / "rows.jsonl", "w") as fo:
        for i, nid in enumerate(sorted(rv)):
            r0 = rv[nid]["F0_rv"]
            if r0["state"] == "NO_DOCTOR_JUDGMENT":
                continue
            try:
                case = raw[nid]
                steps = J.D1.steps_of(case)
                docs = [case.get("case_summary", "")] + [s["result"] for s in steps[:-1]]
                c = {"case_id": nid, "judgment": {"disease_cid": r0["h"], "stage": "UNSPECIFIED", "at": None, "reasons": None},
                     "records": [{"record_id": f"d{k}", "text": t} for k, t in enumerate(docs)]}
                L = core.verify(c, use_criteria=False)
                row = {"id": nid, "old_state": r0["state"], "old_n_clin": len({s["f"] for s in r0.get("support", []) if s["m"] in ("EXACT", "HIER", "DATA_CC")}),
                       "old_n_mention": r0.get("n_sup_mention", 0), "flags": L["status_flags"], "counts": L["counts"],
                       "n_excluded_by_reason": dict(Counter(x["reason"].split("(")[0] for x in L["C_kept_separately"]["excluded"])),
                       "n_cat": {k: len(v) for k, v in L["C_independent_evidence"].items()},
                       "direct_relation_kinds": sorted({rr["kind"] + "/" + rr["origin"] for e in L["C_independent_evidence"]["DIRECT_SUPPORT"] for rr in e["relations_basis"]}),
                       "doctor_matches_final": any(rv[nid].get("F0_comp_in_doctor") or [])}
            except Exception as e:  # noqa: BLE001
                errs.append({"id": nid, "error": f"{type(e).__name__}: {str(e)[:200]}"})
                continue
            rows.append(row)
            fo.write(json.dumps(row, ensure_ascii=False) + "\n")
            if i % 50 == 0:
                print("done", i, round(time.time() - t0), flush=True)
    S = {"n": len(rows), "errors": len(errs), "sec": round(time.time() - t0)}
    for st in ("SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE"):
        xs = [r for r in rows if r["old_state"] == st]
        S[st] = {"n": len(xs), "flags": dict(Counter(f for r in xs for f in r["flags"])),
                 "support_found": sum("SUPPORT_FOUND" in r["flags"] for r in xs),
                 "old_clin0": sum(r["old_n_clin"] == 0 for r in xs),
                 "old_clin0_now_support_found": sum(r["old_n_clin"] == 0 and "SUPPORT_FOUND" in r["flags"] for r in xs),
                 "old_mention_only": sum(r["old_n_clin"] == 0 and r["old_n_mention"] > 0 for r in xs),
                 "old_mention_only_now_support_found": sum(r["old_n_clin"] == 0 and r["old_n_mention"] > 0 and "SUPPORT_FOUND" in r["flags"] for r in xs),
                 "old_clin_ge1_now_support_found": sum(r["old_n_clin"] >= 1 and "SUPPORT_FOUND" in r["flags"] for r in xs),
                 "old_clin_ge1": sum(r["old_n_clin"] >= 1 for r in xs),
                 "excluded_reasons": dict(sum((Counter(r["n_excluded_by_reason"]) for r in xs), Counter())),
                 "match_final_by_support_found": {"yes": [sum(r["doctor_matches_final"] for r in xs if "SUPPORT_FOUND" in r["flags"]), sum("SUPPORT_FOUND" in r["flags"] for r in xs)],
                                                  "no": [sum(r["doctor_matches_final"] for r in xs if "SUPPORT_FOUND" not in r["flags"]), sum("SUPPORT_FOUND" not in r["flags"] for r in xs)]}}
    S["errors_list"] = errs
    (out_dir / "summary.json").write_text(json.dumps(S, ensure_ascii=False, indent=1))
    print(json.dumps(S, ensure_ascii=False, indent=1))
    sys.exit(3 if errs else 0)


if __name__ == "__main__":
    main()

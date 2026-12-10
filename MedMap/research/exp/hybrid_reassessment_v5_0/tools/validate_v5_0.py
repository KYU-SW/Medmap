"""v5-0 산출물 검증: 필수 필드, ID 중복, 출처 완결성, 방향-출처 수준 규칙, 엔진 미등록, 교차 매트릭스 규칙. 결과 knowledge/v5_0_validation.json"""
import csv
import json
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
J = json.loads((H / "knowledge/v5_0_evidence_candidates.json").read_text(encoding="utf-8"))
M = list(csv.DictReader(open(H / "knowledge/v5_0_cross_disease_matrix.csv", encoding="utf-8")))
REQ = ["candidate_id", "disease_id", "disease_subtype", "diagnosis_episode_type", "clinical_stage", "finding_or_test", "test_result_state", "evidence_category", "direction_candidate",
       "required_conditions", "alternative_conditions", "exclusion_conditions", "time_scope", "source_type", "guideline_title", "guideline_year", "guideline_url", "guideline_section",
       "table_or_figure", "source_locator", "source_verified", "interpretation_status", "clinical_review_status", "implementation_eligibility", "notes"]
DIRS = {"SUPPORT", "WEAKEN", "NON_DISCRIMINATING", "ASSOCIATION_ONLY", "RISK_STRATIFICATION_ONLY", "PROGNOSIS_ONLY", "TREATMENT_RELATED", "FOLLOWUP_RELATED",
        "INSUFFICIENT_SOURCE", "REVIEW_REQUIRED", "CRITERION_COMPONENT", "NO_CLEAR_EFFECT", "UNKNOWN"}
OPS = {"ATOM", "AND", "OR", "NOT", "AT_LEAST_K", "EXACTLY_K"}
V4_OPS = {"ATOM", "AND", "OR", "NOT"}
err, warn = [], []


def ops(n, acc):
    if n is None:
        return acc
    acc.add(n["op"])
    for x in n.get("items", []):
        ops(x, acc)
    if "item" in n:
        ops(n["item"], acc)
    return acc


C = J["candidates"]
for k, v in Counter(c["candidate_id"] for c in C).items():
    if v > 1:
        err.append(f"ID 중복 {k}")
for c in C:
    cid = c["candidate_id"]
    for f in REQ:
        if f not in c:
            err.append(f"{cid}: 필드 없음 {f}")
    if c["direction_candidate"] not in DIRS:
        err.append(f"{cid}: 방향 값 {c['direction_candidate']}")
    if c["source_id"] not in J["sources"]:
        err.append(f"{cid}: 출처 없음")
    if not c.get("source_locator") or not c.get("source_fact"):
        err.append(f"{cid}: 출처 위치·사실 없음")
    if c["direction_candidate"] in ("SUPPORT", "WEAKEN") and c["source_verified"] not in ("SOURCE_VERIFIED_FULL_TEXT", "SOURCE_VERIFIED_BODY_EXCERPT"):
        err.append(f"{cid}: 원문 미확인 출처로 방향 후보")
    if c["implementation_eligibility"] != "NOT_APPROVED" or c["engine_status"] != "NOT_IMPLEMENTED":
        err.append(f"{cid}: 엔진 등록·승인 상태")
    o = set()
    for k in ("required_conditions", "alternative_conditions", "exclusion_conditions"):
        ops(c[k], o)
    if not o <= OPS:
        err.append(f"{cid}: 알 수 없는 연산자 {o - OPS}")
    c["_needs_ext_ops"] = sorted(o - V4_OPS)
    if c["_needs_ext_ops"] and c["integration_status"] not in ("NEEDS_SCHEMA_EXTENSION", "NEEDS_CLINICAL_REVIEW"):
        warn.append(f"{cid}: v4 미지원 연산자 {c['_needs_ext_ops']} 인데 통합 상태 {c['integration_status']}")
    if not c["interpretation"]:
        err.append(f"{cid}: 해석 필드 없음")
for r in M:
    if r["direction_candidate"] == "WEAKEN" and r["source_verified"] not in ("FULL_TEXT", "PARTIAL_BODY_TEXT"):
        err.append(f"매트릭스 {r['finding']}/{r['disease']}: 원문 미확인 WEAKEN")
cells = Counter((r["finding"], r["disease"]) for r in M)
for k, v in cells.items():
    if v > 1:
        err.append(f"매트릭스 중복 {k}")
for f in {r["finding"] for r in M}:
    ds = {r["disease"] for r in M if r["finding"] == f}
    if ds != {"PE", "ACS_MI", "ACUTE_PERICARDITIS"}:
        err.append(f"매트릭스 {f}: 질환 열 누락 {ds}")
res = {"n_candidates": len(C), "by_disease": dict(Counter(c["disease_id"].split(":")[-1] if c["disease_id"].startswith("V5") else c["disease_id"] for c in C)),
       "by_direction": dict(Counter(c["direction_candidate"] for c in C)), "by_category": dict(Counter(c["evidence_category"] for c in C)),
       "by_source_verified": dict(Counter(c["source_verified"] for c in C)), "by_priority": dict(Counter(c["priority"] for c in C)),
       "by_integration": dict(Counter(c["integration_status"] for c in C)), "needs_ext_ops": {c["candidate_id"]: c["_needs_ext_ops"] for c in C if c["_needs_ext_ops"]},
       "matrix_rows": len(M), "matrix_findings": len({r["finding"] for r in M}), "matrix_by_direction": dict(Counter(r["direction_candidate"] for r in M)),
       "engine_registered": 0, "errors": err, "warnings": warn}
(H / "knowledge/v5_0_validation.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))

"""BASE-05 진단 검토 출력 계약(medmap-dx-review-b05-v1) — 연구 영역 전용. 제품 화면은 수정하지 않는다.

12절(요구 §8): 1 잠정 진단 · 2 기준·평가 상태 · 3 지지 근거 · 4 약화·반박 근거 · 5 양립 소견 · 6 설명 어려운 소견 · 7 평가 못한 소견 ·
8 감별 후보(필요 시) · 9 추가 확인 정보·이유 · 10 안전성(별도) · 11 원본 근거·출처 · 12 이전 판단 대비 변화.
제품 연결(읽기 전용 확인, medmap/doctor_view.py EXTENSION_REASONS): diagnosis_coverage ← 2–4 · unexplained_findings ← 6–7 · alternatives ← 8 ·
timeline/turning_points ← 12. 개념 공간이 다름(제품 WD = DDXPlus 49질환, 연구 = MM:AKI·MM:CKD) → 개념 대응 없이는 표시 불가(to_doctor_view_extensions 가 표시).
"""
from __future__ import annotations

SCHEMA = "medmap-dx-review-b05-v1"
SECTIONS = ("1_working_diagnosis", "2_criteria_status", "3_supporting", "4_weakening_or_refuting", "5_compatible_findings", "6_unexplained_findings",
            "7_not_evaluable_findings", "8_differential", "9_further_information", "10_safety", "11_provenance", "12_change_from_previous")


def _f(x):
    return {k: x[k] for k in ("event_id", "concept", "value", "unit", "observed_at", "category", "category_label", "all_categories", "relations", "contract_status")}


def to_contract(review: dict, change: dict | None = None) -> dict:
    out = {"schema": SCHEMA, "as_of": review["as_of"], "status": review.get("status", "OK"), "per_hypothesis": []}
    for b in review.get("reviews", []):
        prov_events = sorted({e for s in b.get("supporting", []) for e in s.get("original_events", [])} | {x["event_id"] for x in b["findings"]})
        out["per_hypothesis"].append({
            "1_working_diagnosis": {"id": b["hypothesis_id"], "label": b["label"], "concept": b["concept"], "claimed_attributes": b["claimed_attributes"],
                                    "role": b["hypothesis_role"], "knowledge_status": b["knowledge_status"]},
            "2_criteria_status": {"existence": b["existence"], "activity": b.get("activity"), "criteria_defined": b["criteria_defined"],
                                  "criteria_met": b["criteria_met"], "criteria_not_met_observed": b["criteria_not_met_observed"],
                                  "criteria_unconfirmed": b["criteria_unconfirmed"], "subtype_severity": b["subtype_severity"]},
            "3_supporting": {"rules": b["supporting"], "findings": [_f(x) for x in b["findings"] if x["category"] == "A"]},
            "4_weakening_or_refuting": {"weakening": [_f(x) for x in b["weakening"]], "contradicting": b["contradicting"],
                                        "note": "약화(관측 미충족) ≠ 반박. 반박은 주장 속성(병기·범주) 모순만 — 존재 배제 기준 없음"},
            "5_compatible_findings": [_f(x) for x in b["compatible"]],
            "6_unexplained_findings": [_f(x) for x in b["unexplained"]],
            "7_not_evaluable_findings": [_f(x) for x in b["not_evaluable"]],
            "8_differential": b["differential"],
            "9_further_information": b["info_needs"],
            "11_provenance": {"source_events": prov_events, "rule_sources": b.get("rule_sources", []),
                              "independent_origins": {s["conclusion"]: s.get("independent_origins") for s in b.get("supporting", [])}},
        })
    out["10_safety"] = review.get("safety")
    out["12_change_from_previous"] = change
    out["self_support_violations"] = review.get("self_support_violations", [])
    out["hypothesis_derived_states"] = review.get("hypothesis_derived_states", [])
    out["inactive_hypotheses"] = [{"id": h["id"], "concept": h["concept"], "action": h["action"]} for h in review.get("inactive_hypotheses", [])]
    return out


def validate(c: dict) -> list:
    bad = []
    if c.get("schema") != SCHEMA:
        bad.append("schema")
    for i, h in enumerate(c.get("per_hypothesis", [])):
        for s in SECTIONS:
            if s in ("10_safety", "12_change_from_previous"):
                continue
            if s not in h:
                bad.append(f"{i}:{s}")
        for f in h.get("3_supporting", {}).get("findings", []) + h.get("5_compatible_findings", []) + h.get("6_unexplained_findings", []):
            if not f.get("event_id") or not f.get("relations"):
                bad.append(f"{i}:finding_without_provenance")
        for f in h.get("6_unexplained_findings", []):
            if not any(r.get("rule") for r in f["relations"] if r["cat"] == "E"):
                bad.append(f"{i}:E_without_registered_knowledge")
    for s in ("10_safety", "12_change_from_previous"):
        if s not in c:
            bad.append(s)
    if c.get("self_support_violations"):
        bad.append("SELF_SUPPORT_VIOLATION")
    return bad


PRODUCT_SLOTS = ("diagnosis_coverage", "unexplained_findings", "alternatives", "timeline", "turning_points")


def to_doctor_view_extensions(c: dict, product_concepts: set | None = None) -> dict:
    """제품 의사 화면 확장 슬롯 형태({status, reason|payload}). 제품 코드는 호출하지 않는다(형태 대응 확인용)."""
    hs = c.get("per_hypothesis", [])
    mapped = [h for h in hs if product_concepts is not None and h["1_working_diagnosis"]["concept"] in product_concepts]
    if product_concepts is not None and not mapped:
        return {s: {"status": "NOT_AVAILABLE", "reason": "CONCEPT_SPACE_MISMATCH(제품 WD 질환 목록에 연구 개념 없음)"} for s in PRODUCT_SLOTS}
    use = mapped if product_concepts is not None else hs
    return {"diagnosis_coverage": {"status": "AVAILABLE_RESEARCH", "payload": [{k: h[k] for k in ("1_working_diagnosis", "2_criteria_status", "3_supporting", "4_weakening_or_refuting")} for h in use]},
            "unexplained_findings": {"status": "AVAILABLE_RESEARCH", "payload": [{"wd": h["1_working_diagnosis"]["id"], "unexplained": h["6_unexplained_findings"], "not_evaluable": h["7_not_evaluable_findings"]} for h in use]},
            "alternatives": {"status": "AVAILABLE_RESEARCH", "payload": [{"wd": h["1_working_diagnosis"]["id"], **h["8_differential"]} for h in use]},
            "timeline": {"status": "AVAILABLE_RESEARCH" if c.get("12_change_from_previous") else "NOT_AVAILABLE", "payload": c.get("12_change_from_previous")},
            "turning_points": {"status": "AVAILABLE_RESEARCH" if c.get("12_change_from_previous") else "NOT_AVAILABLE", "payload": c.get("12_change_from_previous")}}

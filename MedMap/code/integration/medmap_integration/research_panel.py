"""P3 설계: 연구 엔진(EXP-01b graph_engine.assess_working_dx)의 지지·설명 부족·충돌·판단 불가 근거를
의사 화면에 **실험 기능**으로만 보여 주기 위한 인터페이스(medmap-research-evidence-panel-v0).

제품 완성 기능이 아니다. 강제 규칙(validate_panel):
  - status == "EXPERIMENTAL", product_feature is False, 고정 경고 문구 포함
  - 확률·점수·순위 수치 키 금지(probability, score, confidence, rank, information_gain, auc)
  - 모든 근거 항목은 출처(source_ref)와 지식 등급(knowledge_grade: REAL|TOY)을 가져야 함. TOY 는 화면에 그대로 표시
  - 근거 evidence_id 는 환자 세션에 실제로 있는 항목만(환자에게 없는 소견을 근거로 만들지 않음)
  - '판단 불가'는 음성으로 바꾸지 않는다(undetermined 와 conflicting 을 섞지 않음)
연구 엔진을 제품 런타임에 연결하지 않는다. from_wd_assessment 는 연구 쪽 출력(dict/객체)을 이 형식으로 옮기는 변환기다.
"""
from __future__ import annotations

PANEL_SCHEMA_VERSION = "medmap-research-evidence-panel-v0"
WARNING_KO = "연구용 실험 기능입니다. 검증된 진단 근거가 아니며 진단 결정에 쓰지 마십시오."
FORBIDDEN_KEYS = {"probability", "score", "confidence", "rank", "information_gain", "auc", "prob"}
SECTIONS = ("supporting", "unexplained", "conflicting", "undetermined")
GRADES = {"REAL", "TOY"}
ASSESS_STATUS = {"ASSESSED", "INFERENCE_IMPOSSIBLE"}


class PanelError(ValueError):
    pass


def _walk_keys(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k, f"{path}.{k}"
            yield from _walk_keys(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk_keys(v, f"{path}[{i}]")


def validate_panel(panel: dict, session_evidence_ids: set) -> None:
    if panel.get("schema_version") != PANEL_SCHEMA_VERSION:
        raise PanelError("schema_version")
    if panel.get("status") != "EXPERIMENTAL" or panel.get("product_feature") is not False:
        raise PanelError("not_marked_experimental")
    if panel.get("warning_ko") != WARNING_KO:
        raise PanelError("warning_missing")
    for key, where in _walk_keys(panel):
        if str(key).lower() in FORBIDDEN_KEYS:
            raise PanelError(f"forbidden_numeric_key:{where}")
    wd = panel.get("working_diagnosis")
    if not isinstance(wd, dict) or wd.get("assessment_status") not in ASSESS_STATUS:
        raise PanelError("working_diagnosis")
    for section in SECTIONS:
        items = panel.get(section)
        if not isinstance(items, list):
            raise PanelError(f"section:{section}")
        for item in items:
            if not isinstance(item, dict) or not item.get("source_ref") or item.get("knowledge_grade") not in GRADES:
                raise PanelError(f"item_provenance:{section}")
            for eid in item.get("evidence_ids", []):
                if eid not in session_evidence_ids:
                    raise PanelError(f"evidence_not_in_session:{section}")
            if section == "undetermined" and item.get("patient_status") in ("NEGATIVE", "ABSENT"):
                raise PanelError("undetermined_as_negative")
    if wd["assessment_status"] == "INFERENCE_IMPOSSIBLE" and any(panel[s] for s in ("supporting", "conflicting")):
        raise PanelError("impossible_but_has_paths")


def empty_panel(wd_code: str, assessment_status: str, note: str = "") -> dict:
    return {"schema_version": PANEL_SCHEMA_VERSION, "status": "EXPERIMENTAL", "product_feature": False,
            "warning_ko": WARNING_KO,
            "working_diagnosis": {"code": wd_code, "assessment_status": assessment_status, "note": note},
            "supporting": [], "unexplained": [], "conflicting": [], "undetermined": [],
            "review_candidates": [], "engine": {"name": "exp01b_graph_engine.assess_working_dx", "data": "synthetic"}}


def from_wd_assessment(wd: dict, *, node_to_evidence: dict, source_of: dict, grade_of: dict) -> dict:
    """연구 WDAssessment(필드 이름 그대로의 dict) → 패널.
    node_to_evidence: 그래프 노드 → 제품 evidence_id 목록, source_of/grade_of: 노드 또는 경로 → 출처·등급.
    매핑이 없는 노드는 evidence_ids 가 빈 채로 남고 'unmapped_node' 로 표시한다(지어내지 않음)."""
    panel = empty_panel(wd["working_dx"], wd["status"], wd.get("note", ""))

    def item(node, kind, extra=None):
        eids = node_to_evidence.get(node, [])
        out = {"node": node, "kind": kind, "evidence_ids": eids, "source_ref": source_of.get(node),
               "knowledge_grade": grade_of.get(node)}
        if not eids:
            out["unmapped_node"] = True
        out.update(extra or {})
        return out

    for node in wd.get("supporting_nodes", []):
        panel["supporting"].append(item(node, "SUPPORTS"))
    for node, cls, others in wd.get("unexplained", []):
        panel["unexplained"].append(item(node, cls, {"explained_by_other": list(others)}))
    for node in wd.get("conflicting_nodes", []):
        panel["conflicting"].append(item(node, "CONFLICT"))
    for node, status, *_ in wd.get("undetermined", []):
        panel["undetermined"].append(item(node, "UNDETERMINED", {"patient_status": status}))
    panel["review_candidates"] = [{"disease": d, "reason": r} for d, r in wd.get("review_candidates", [])]
    return panel

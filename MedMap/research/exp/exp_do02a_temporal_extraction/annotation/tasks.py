"""사람 검증 과제(task) 생성 — 검증자 블라인드 구조(산출물 6 일부). 파일 I/O 는 호출자가 명시한 경로만.

블라인드 원칙
  - 과제에는 문서 본문·문서 시각·판단 시점 T·판정할 개념 목록(전체 고정 목록)만 들어간다.
  - PE 라벨(Ext-PE Type_of_PE 등)·M3/M4·다른 모델·추출기 결과(ClinicalEvidence)·추출기가 찾은 위치는 넣지 않는다.
    build_task 는 추출 결과를 인자로 받지도 않는다. 판정 대상 개념은 추출기 결과와 무관하게 '항상 전체'다
    (추출기가 찾은 것만 물으면 놓친 사례를 평가할 수 없고, 검증자가 추출기에 끌려간다).
  - 문서 식별자는 과제용 가명(doc_ref)으로 바꾸고, 원 source_id ↔ doc_ref 대응표는 별도 키 파일(로컬 봉인)에 둔다.
  - 실데이터 과제는 검증자의 데이터 이용 권한 확인 기록(validator_access) 없이는 만들지 않는다.
  - 단계 A(블라인드 판정)와 단계 B(매핑 적절성 검토)는 분리한다. B 는 검증자 자신이 A 에서 표시한 표현만 보여 준다.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

import _paths  # noqa: F401
import concepts as C  # noqa: E402
import time_policy as TP  # noqa: E402

GUIDELINE_VERSION = "do02a-labeling-guide-0.1.0"
LABELS = ("PRESENT", "ABSENT", "UNCERTAIN", "NOT_MENTIONED", "HISTORICAL", "NOT_PATIENT", "TIME_UNCERTAIN", "NOT_EVALUABLE")
TIME_LABELS = ("AVAILABLE_AS_OF", "NOT_AVAILABLE_AS_OF", "RETROSPECTIVE_ONLY", "TIME_UNCERTAIN")
LATERALITY_LABELS = ("LEFT", "RIGHT", "BILATERAL", "UNSPECIFIED", "NOT_APPLICABLE")
FORBIDDEN_KEYS = frozenset({"pe_label", "type_of_pe", "extpe_label", "reference_label", "outcome", "m3", "m4", "m3_result",
                            "model_output", "prediction", "predictions", "extractor", "extractor_output", "evidence",
                            "evidences", "assertion_status", "system_label", "baseline", "decision", "final_diagnosis",
                            "discharge_diagnosis_code", "icd_codes"})
JUDGED_GROUPS = "ABCDEFG"


class TaskBuildError(ValueError):
    pass


def concepts_to_judge() -> list[dict]:
    return [{"key": c.key, "group": c.group, "name": c.name, "notes_for_annotator": c.notes}
            for c in C.CONCEPTS if c.group in JUDGED_GROUPS]


def doc_ref(source_id: str, salt: str) -> str:
    return "doc_" + hashlib.sha256(f"{salt}|{source_id}".encode()).hexdigest()[:12]


def _times(doc: TP.DocumentMeta) -> dict:
    out = {}
    for n in ("charted_at", "stored_at", "performed_at", "result_at", "arrival_at", "available_at"):
        v = getattr(doc, n)
        out[n] = v.isoformat() if v else None
    out["time_precision"] = doc.time_precision
    return out


def check_blind(obj, path="task") -> None:
    """금지 키가 어디에도 없는지 재귀 검사."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                raise TaskBuildError(f"BLINDING_VIOLATION: forbidden key '{k}' at {path}")
            check_blind(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            check_blind(v, f"{path}[{i}]")


def build_task(doc: TP.DocumentMeta, text: str, decision_time: datetime, *, salt: str,
               validator_access: dict | None = None, extra_context: dict | None = None) -> tuple[dict, dict]:
    """(과제, 키 레코드). 키 레코드(source_id ↔ doc_ref)는 검증자에게 주지 않는다."""
    if doc.reference_role in TP.REFERENCE_ROLES:
        raise TaskBuildError("reference-standard documents (index CTPA report / labels) are not annotation inputs here")
    if not doc.is_synthetic:
        va = validator_access or {}
        if not (va.get("validator_id") and va.get("data_access_confirmed") is True and va.get("confirmed_by_user_at")):
            raise TaskBuildError("VALIDATOR_ACCESS_UNCONFIRMED: real-data task requires validator data-use confirmation")
    ref = doc_ref(doc.source_id, salt)
    task = {"task_id": f"task_{ref}", "guideline_version": GUIDELINE_VERSION, "phase": "A_BLIND",
            "synthetic": bool(doc.is_synthetic),
            "document": {"doc_ref": ref, "source_type": doc.source_type, "text": text, "times": _times(doc)},
            "decision_time": decision_time.isoformat(),
            "concepts_to_judge": concepts_to_judge(),
            "label_set": list(LABELS), "time_label_set": list(TIME_LABELS), "laterality_set": list(LATERALITY_LABELS)}
    if extra_context:
        task["context"] = dict(extra_context)
    check_blind(task)
    key = {"task_id": task["task_id"], "doc_ref": ref, "source_id": doc.source_id, "patient_key": doc.patient_key}
    return task, key


def build_mapping_review_task(phase_a_record_rows: list[dict]) -> dict:
    """단계 B: 검증자 자신의 A 단계 표시(span_quote 있는 PRESENT 등)에 대해 표준 개념 후보 매핑의 적절성을 묻는다."""
    items = []
    for r in phase_a_record_rows:
        if r.get("expression_present") and r.get("concept_key") in C.BY_KEY:
            c = C.BY_KEY[r["concept_key"]]
            items.append({"task_id": r["task_id"], "concept_key": c.key, "span_quote": r.get("span_quote"),
                          "candidate_concept_id": c.concept_id, "candidate_name": C.HPO_VERIFIED.get(c.concept_id, c.name),
                          "answer_set": ["APPROPRIATE", "TOO_BROAD", "TOO_NARROW", "RELATED_ONLY", "WRONG", "CANNOT_JUDGE"]})
    t = {"phase": "B_MAPPING_REVIEW", "guideline_version": GUIDELINE_VERSION, "items": items}
    check_blind(t)
    return t


def dumps(task: dict) -> str:
    check_blind(task)
    return json.dumps(task, ensure_ascii=False, indent=1, sort_keys=True)

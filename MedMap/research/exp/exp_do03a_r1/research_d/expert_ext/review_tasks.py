"""EXP-DO-03A-R1 §21 전문가 검증 확장 — 단계 C1(독립 임상 판단)·C2(시스템 경고 검토) 과제·답변 검증·일치도.

02A 재사용(수정 없이 import)
  - annotation.tasks.build_task      : 문서 과제 생성(참조 문서 거부 + 실데이터 검증자 권한 확인 + 가명 doc_ref)
  - annotation.tasks.check_blind     : 단계 A(근거 라벨) 블라인드 — 시스템 출력까지 금지
  - evaluation.cohen_kappa           : 두 검증자 일치도
02A 와 다른 점
  - 단계 C2 는 시스템 경고를 '보여 줘야' 판정할 수 있다 → 02A FORBIDDEN_KEYS(evidence·decision·model_output 포함)를 쓸 수 없다.
    대신 C2 금지 키 = 참조·결과·최종 진단·방법 식별(어느 정책·모델이 낸 경고인지)만.
  - C1(시스템 출력 비공개) 답변이 잠긴(locked) 뒤에만 C2 과제를 만든다(시스템 출력에 끌려가는 것 방지).
  - 참조 라벨 공개 후 수정한 답변(post_unblinding=True)은 일치도·집계에서 제외한다.
  - 진양성·위양성 같은 '정답 대비 분류' 필드는 답변에 넣을 수 없다(의사 판정 없이 분류 금지, 정답 라벨 ≠ 경고 적절성).
파일 I/O 없음. 의학 지식·확률·점수 없음.
"""
from __future__ import annotations

import hashlib
import random
from datetime import datetime

from . import _DO02A  # noqa: F401  (sys.path 설정)
from annotation import tasks as TK  # noqa: E402
from evaluation import cohen_kappa  # noqa: E402

GUIDELINE_VERSION = "do03a-r1-expert-review-0.1.0"

# 참조·결과 정보(모든 단계 금지). 02A 금지 키 중 참조·결과 계열 + 추가.
REFERENCE_KEYS = frozenset({"pe_label", "type_of_pe", "extpe_label", "reference_label", "outcome", "final_diagnosis",
                            "discharge_diagnosis_code", "icd_codes", "ctpa_result", "index_ctpa", "followup", "gold",
                            "true_positive", "false_positive", "true_negative", "false_negative", "tp", "fp", "tn", "fn"})
# 방법 식별(C2 금지): 어느 정책·방법이 낸 경고인지 알면 방법 선호가 판정에 섞인다.
METHOD_KEYS = frozenset({"policy", "method", "arm", "baseline", "m0", "m1", "m2", "m3", "m4", "system_name", "model_name"})
C1_FORBIDDEN = TK.FORBIDDEN_KEYS | REFERENCE_KEYS | METHOD_KEYS | frozenset({"alerts", "alert", "assessment_status",
                                                                              "triggered_rules", "warning", "warnings"})
C2_FORBIDDEN = REFERENCE_KEYS | METHOD_KEYS

# 판정 항목(§21). 값은 확률·점수가 아니라 범주.
ITEMS = {
    # C1 — 시스템 출력 없이
    "c1_review_need": ("REVIEW_NEEDED", "REVIEW_REASONABLE_OPTIONAL", "REVIEW_NOT_NEEDED", "CANNOT_JUDGE"),
    # C2 — 시스템 출력 공개, 참조 비공개
    "evidence_attribution": ("SPECIFIC_TO_THIS_DISEASE", "SHARED_WITH_OTHER_DISEASE", "EXPLAINED_BY_EXISTING_CONDITION",
                             "NOT_RELEVANT", "CANNOT_JUDGE"),
    "rule_applicability": ("APPLICABLE_CONDITIONS_MET", "NOT_APPLICABLE_CONDITIONS_NOT_MET", "CONDITIONS_UNVERIFIABLE_AS_OF",
                           "RULE_INAPPROPRIATE_FOR_PATIENT", "CANNOT_JUDGE"),
    "shared_vs_discriminating": ("DISCRIMINATING", "SHARED", "NONSPECIFIC", "CANNOT_JUDGE"),
    "alert_clinical_need": ("NEEDED", "REASONABLE_OPTIONAL", "NOT_NEEDED", "CANNOT_JUDGE"),
    "alert_redundancy": ("UNIQUE", "PARTIALLY_OVERLAPPING", "REDUNDANT", "CANNOT_JUDGE"),
    "deferral_appropriateness": ("DEFERRAL_APPROPRIATE", "SHOULD_HAVE_ALERTED", "SHOULD_BE_INFORMATION_ONLY", "CANNOT_JUDGE"),
    "additional_info": ("APPROPRIATE", "NOT_NEEDED", "MISSING_KEY_ITEM", "CANNOT_JUDGE"),
}
C1_ITEMS = ("c1_review_need",)
C2_ITEMS = tuple(k for k in ITEMS if k not in C1_ITEMS)
# 부정적·비판적 판정은 근거(rationale) 필수
RATIONALE_REQUIRED = {"REVIEW_NOT_NEEDED", "NOT_NEEDED", "REDUNDANT", "RULE_INAPPROPRIATE_FOR_PATIENT", "SHOULD_HAVE_ALERTED",
                      "SHOULD_BE_INFORMATION_ONLY", "MISSING_KEY_ITEM", "EXPLAINED_BY_EXISTING_CONDITION", "PARTIALLY_OVERLAPPING"}
# 대상 단위 → 필요한 대상 필드
TARGET_FIELD = {"c1_review_need": "disease_module", "evidence_attribution": "evidence_ref", "rule_applicability": "rule_ref",
                "shared_vs_discriminating": "evidence_ref", "alert_clinical_need": "alert_ref", "alert_redundancy": "alert_ref",
                "deferral_appropriateness": "disease_module", "additional_info": "disease_module"}
CONFIDENCE = ("LOW", "MEDIUM", "HIGH")


class ReviewError(ValueError):
    pass


def _check_keys(obj, forbidden: frozenset, path: str) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in forbidden:
                raise ReviewError(f"BLINDING_VIOLATION: forbidden key '{k}' at {path}")
            _check_keys(v, forbidden, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _check_keys(v, forbidden, f"{path}[{i}]")


def check_validator_access(va: dict | None, dataset: str) -> None:
    """02A validator_access 확장: 데이터셋별 본인 자격·DUA, 이해 상충(지식 작성 참여) 없음, 로컬 전용 환경."""
    va = va or {}
    need = ("validator_id", "confirmed_by_user_at")
    if not all(va.get(k) for k in need) or va.get("data_access_confirmed") is not True:
        raise ReviewError("VALIDATOR_ACCESS_UNCONFIRMED")
    if dataset not in (va.get("datasets_authorized") or ()):
        raise ReviewError(f"VALIDATOR_NOT_AUTHORIZED_FOR:{dataset}")
    if va.get("involved_in_knowledge_authoring") is not False:
        raise ReviewError("VALIDATOR_COI_UNDECLARED_OR_PRESENT")
    if va.get("local_only_environment") is not True:
        raise ReviewError("VALIDATOR_ENVIRONMENT_UNCONFIRMED")


def build_c1_task(docs: list[tuple], decision_time: datetime, disease_modules: list[str], *, salt: str, dataset: str,
                  validator_access: dict | None = None) -> tuple[dict, list[dict]]:
    """C1: 판단 시점 T 이전 문서 + 질병 모듈 '이름'만. 시스템 판단·경고·참조 비공개.

    docs: [(TP.DocumentMeta, text)]. 각 문서는 02A build_task 로 검사(참조 문서 거부, 실데이터 권한).
    """
    synthetic = all(d.is_synthetic for d, _ in docs)
    if not synthetic:
        check_validator_access(validator_access, dataset)
    doc_items, keys = [], []
    for d, text in docs:
        t, k = TK.build_task(d, text, decision_time, salt=salt, validator_access=validator_access)
        doc_items.append(t["document"])
        keys.append(k)
    case_ref = "case_" + hashlib.sha256((f"{salt}|" + "|".join(sorted(k["doc_ref"] for k in keys))).encode()).hexdigest()[:12]
    task = {"task_id": f"c1_{case_ref}", "case_ref": case_ref, "phase": "C1_INDEPENDENT", "guideline_version": GUIDELINE_VERSION,
            "synthetic": synthetic, "decision_time": decision_time.isoformat(), "documents": doc_items,
            "disease_modules": sorted(disease_modules), "items": {"c1_review_need": list(ITEMS["c1_review_need"])},
            "free_text_fields": ["additional_info_wanted", "rationale"]}
    _check_keys(task, C1_FORBIDDEN, "c1")
    return task, keys


def lock_c1(answers: list[dict], locked_at: datetime) -> dict:
    """C1 답변 잠금 기록. 내용 해시로 사후 변경을 감지한다."""
    if not answers:
        raise ReviewError("no C1 answers to lock")
    for a in answers:
        validate_answer(a)
        if a["item"] not in C1_ITEMS:
            raise ReviewError("lock_c1 accepts only C1 items")
    digest = hashlib.sha256(repr(sorted((a["task_id"], a["annotator_id"], a["target"], a["value"]) for a in answers)).encode()).hexdigest()
    ids = {(a["task_id"], a["annotator_id"]) for a in answers}
    if len(ids) != 1:
        raise ReviewError("lock one (task, annotator) at a time")
    (task_id, annotator), = ids
    return {"task_id": task_id, "annotator_id": annotator, "locked_at": locked_at.isoformat(), "sha256": digest}


def build_c2_task(c1_task: dict, c1_lock: dict | None, alerts: list[dict], module_summaries: list[dict], *, salt: str) -> dict:
    """C2: 시스템 경고·질병별 판단 요약 공개(방법 식별·참조 비공개). C1 잠금 후에만.

    alerts: 03A alert_management 출력 형태(dict). 'policy' 등 방법 식별 키가 있으면 제거가 아니라 **거부**한다
    (호출자가 합집합·중복 제거 후 방법 정보를 떼어 넘겨야 한다 — 조용한 삭제로 블라인드를 숨기지 않음).
    """
    if not c1_lock or c1_lock.get("task_id") != c1_task["task_id"] or not c1_lock.get("locked_at"):
        raise ReviewError("C1_NOT_LOCKED: C2 requires the validator's locked C1 judgment first")
    _check_keys({"alerts": alerts, "modules": module_summaries}, C2_FORBIDDEN, "c2_input")
    rng = random.Random(hashlib.sha256(f"{salt}|{c1_task['case_ref']}".encode()).hexdigest())
    shuffled = list(alerts)
    rng.shuffle(shuffled)                       # 표시 순서로 방법을 추정하지 못하게
    shown = []
    for i, a in enumerate(shuffled):
        shown.append({**a, "alert_ref": f"a{i + 1:02d}"})
    task = {"task_id": f"c2_{c1_task['case_ref']}", "case_ref": c1_task["case_ref"], "phase": "C2_SYSTEM_REVIEW",
            "guideline_version": GUIDELINE_VERSION, "synthetic": c1_task["synthetic"], "decision_time": c1_task["decision_time"],
            "documents": c1_task["documents"], "alerts": shown, "module_summaries": module_summaries,
            "items": {k: list(ITEMS[k]) for k in C2_ITEMS}, "c1_lock_sha256": c1_lock["sha256"]}
    _check_keys(task, C2_FORBIDDEN, "c2")
    return task


def validate_answer(a: dict) -> None:
    for f in ("task_id", "annotator_id", "item", "target", "value"):
        if not a.get(f):
            raise ReviewError(f"missing field {f}")
    _check_keys(a, REFERENCE_KEYS, "answer")    # 정답 대비 분류(tp/fp 등) 필드 금지
    if a["item"] not in ITEMS:
        raise ReviewError(f"unknown item {a['item']}")
    if a["value"] not in ITEMS[a["item"]]:
        raise ReviewError(f"bad value {a['value']} for {a['item']}")
    if a["value"] in RATIONALE_REQUIRED and not (a.get("rationale") or "").strip():
        raise ReviewError(f"rationale required for {a['value']}")
    if a.get("confidence") not in (None, *CONFIDENCE):
        raise ReviewError("bad confidence")
    if a["item"] == "alert_redundancy" and a["value"] in ("REDUNDANT", "PARTIALLY_OVERLAPPING") and not a.get("overlaps_with"):
        raise ReviewError("overlaps_with (alert_ref list) required")


def latest(records: list[dict]) -> dict:
    """(annotator, task, item, target) 별 최신 revision. 참조 공개 후 수정(post_unblinding)은 제외."""
    out: dict = {}
    for r in records:
        if r.get("post_unblinding"):
            continue
        k = (r["annotator_id"], r["task_id"], r["item"], r["target"])
        if k not in out or r.get("revision", 1) > out[k].get("revision", 1):
            out[k] = r
    return out


def agreement(records: list[dict], a: str, b: str, item: str) -> dict:
    """두 검증자 일치도(항목별). CANNOT_JUDGE 는 범주로 포함하되 개수를 따로 보고."""
    if item not in ITEMS:
        raise ReviewError(f"unknown item {item}")
    lt = latest([r for r in records if r["item"] == item])
    keys = sorted({(t, tg) for (ann, t, _i, tg) in lt if ann in (a, b)})
    la, lb, missing = [], [], 0
    for t, tg in keys:
        ra, rb = lt.get((a, t, item, tg)), lt.get((b, t, item, tg))
        if ra is None or rb is None:
            missing += 1
            continue
        la.append(ra["value"])
        lb.append(rb["value"])
    n = len(la)
    return {"item": item, "annotators": (a, b), "n_paired": n, "n_missing": missing,
            "percent_agreement": (sum(x == y for x, y in zip(la, lb)) / n) if n else None,
            "kappa": cohen_kappa(la, lb) if n else None,
            "n_cannot_judge": sum(v == "CANNOT_JUDGE" for v in la + lb)}

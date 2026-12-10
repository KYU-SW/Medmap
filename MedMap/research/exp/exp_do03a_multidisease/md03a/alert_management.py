"""경고 관리(사양 §8). 경고 상태는 확률·점수가 아니라 '어떤 출처 관계가 발동했는가'와 질병 판단 상태로만 정한다.

경고 수준
  INFORMATION         기존 진단 기록·설명 범위·공유 비특이·위험요인·약화 근거(배제 아님) — 참고
  REVIEW_RECOMMENDED  출처 관계가 '추가 검토 단서'(DISCRIMINATING_FOR_REVIEW)·지지 관계로 정의한 근거가 확인됨, 또는 CONFLICT(의료진 검토)
  URGENT_REVIEW       긴급도를 정하는 출처 있는 기준이 지식에 없음 → 이번 지식으로는 부여하지 않는다(URGENT_CRITERIA_AVAILABLE=False)
  DEFERRED            판정 지식이 있는 질병인데 구별 근거 미확인(UNKNOWN) — 후보는 유지하고 경고는 보류(미확인 ≠ 음성)
정책
  RAW_PER_FIRING  (M1·M2 기본) 모듈 × 발동 규칙 × 근거 관측마다 1건 — 단순 독립 CDSS 의 순진한 경고(중복 제거 없음)
  RAW_PER_RULE    (민감도) 모듈 × 발동 규칙마다 1건
  GROUPED         (M3) 질병 판단 단위 1건 + 공유 근거 중복 제거 + 근거 부족은 DEFERRED 로 묶음
"""
from __future__ import annotations

from .core import (ROLE_DISCRIMINATING, ROLE_EXPLAINED, ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE, ROLE_RECORD, ROLE_RISK, ROLE_SUPPORTS,
                   ROLE_WEAKENS)

LEVELS = ("INFORMATION", "REVIEW_RECOMMENDED", "URGENT_REVIEW", "DEFERRED")
URGENT_CRITERIA_AVAILABLE = False
ROLE_LEVEL = {ROLE_DISCRIMINATING: "REVIEW_RECOMMENDED", ROLE_SUPPORTS: "REVIEW_RECOMMENDED", ROLE_WEAKENS: "INFORMATION",
              ROLE_NONSPECIFIC: "INFORMATION", ROLE_NOT_INFORMATIVE: "INFORMATION", ROLE_RISK: "INFORMATION",
              ROLE_EXPLAINED: "INFORMATION", ROLE_RECORD: "INFORMATION"}
POLICIES = ("RAW_PER_FIRING", "RAW_PER_RULE", "GROUPED")


def _items_of(a):
    return list(a.supporting_evidence) + list(a.contradicting_evidence)


def alerts_raw(assessments: dict, per: str = "FIRING") -> list[dict]:
    out = []
    for mid in sorted(assessments):
        a = assessments[mid]
        seen = set()
        for i in _items_of(a):
            key = (i.role, i.assertion_ids, i.obs_id) if per == "FIRING" else (i.role, i.assertion_ids)
            if key in seen:
                continue
            seen.add(key)
            out.append({"module": mid, "level": ROLE_LEVEL[i.role], "role": i.role, "rule": i.assertion_ids, "concepts": (i.concept_id,),
                        "obs_ids": (i.obs_id,), "basis": "RULE_FIRING"})
        if a.assessment_status == "CONFLICT":
            out.append({"module": mid, "level": "REVIEW_RECOMMENDED", "role": "CONFLICT", "rule": (), "concepts": tuple(
                r.split(":", 1)[1] for r in a.uncertainty_reason if r.startswith("CONFLICTING_RECORDS:")), "obs_ids": (),
                "basis": "CONFLICT_PHYSICIAN_REVIEW"})
    return out


def alerts_grouped(assessments: dict, dispositions: dict, explanation: dict) -> list[dict]:
    """M3: 질병 판단 단위. explanation: obs_id → 분류(integration.classify_evidence)."""
    out = []
    shared_done = set()
    for mid in sorted(assessments):
        a, disp = assessments[mid], dispositions[mid]
        if not a.executable and disp != "RETAINED":
            continue
        cue = [i for i in a.supporting_evidence if i.role in (ROLE_DISCRIMINATING, ROLE_SUPPORTS)]
        rec = [i for i in a.supporting_evidence if i.role == ROLE_RECORD]
        risk = sorted({i.concept_id for i in a.supporting_evidence if i.role == ROLE_RISK})
        if a.assessment_status == "CONFLICT":
            out.append({"module": mid, "level": "REVIEW_RECOMMENDED", "role": "CONFLICT", "concepts": tuple(
                r.split(":", 1)[1] for r in a.uncertainty_reason if r.startswith("CONFLICTING_RECORDS:")), "groups": tuple(a.status_groups()),
                "obs_ids": tuple(sorted({i.obs_id for i in cue})), "basis": "CONFLICT_PHYSICIAN_REVIEW", "context_risk": tuple(risk)})
        elif a.assessment_status == "SUPPORTED" and cue:
            out.append({"module": mid, "level": "REVIEW_RECOMMENDED", "role": "DISEASE_REVIEW", "concepts": tuple(sorted({i.concept_id for i in cue})),
                        "groups": tuple(sorted({i.group_id for i in cue})), "obs_ids": tuple(sorted({i.obs_id for i in cue})),
                        "basis": "SOURCED_REVIEW_CUE_GROUPS", "context_risk": tuple(risk)})
        elif a.assessment_status == "SUPPORTED" and rec:
            expl = sorted({i.concept_id for i in a.supporting_evidence if i.role == ROLE_EXPLAINED})
            shared = sorted({i.obs_id for i in a.supporting_evidence if i.role == ROLE_EXPLAINED} - shared_done)
            shared_done |= set(shared)
            out.append({"module": mid, "level": "INFORMATION", "role": "KNOWN_DISEASE", "concepts": tuple(expl), "groups": tuple(a.status_groups()),
                        "obs_ids": tuple(sorted({i.obs_id for i in rec}) + shared), "basis": "DIAGNOSIS_RECORD+EXPLANATION_SCOPE",
                        "context_risk": ()})
        elif a.assessment_status == "UNKNOWN" and a.executable:
            out.append({"module": mid, "level": "DEFERRED", "role": "INSUFFICIENT_EVIDENCE", "concepts": tuple(sorted({u["concept"] for u in a.unknown_evidence})),
                        "groups": (), "obs_ids": (), "basis": "MISSING_DISCRIMINATORS(미확인≠음성)", "context_risk": tuple(risk)})
        elif a.assessment_status == "WEAKENED":
            out.append({"module": mid, "level": "INFORMATION", "role": "WEAKENED_NOT_EXCLUDED", "concepts": tuple(sorted({i.concept_id for i in a.contradicting_evidence})),
                        "groups": (), "obs_ids": tuple(sorted({i.obs_id for i in a.contradicting_evidence})), "basis": "APPLICABLE_WEAKENING",
                        "context_risk": tuple(risk)})
    return out


def alert_metrics(alerts: list, unit_of_obs: dict, nonspecific_obs: set) -> dict:
    """unit_of_obs: obs_id → 환자 수준 독립 근거 단위(평가 공통 — 방법과 무관하게 같은 묶음 사용).
    중복 경고 = (수준, 근거 단위 집합)이 앞선 경고와 같은 경고 수. 구별 정보 없는 경고 = 근거가 전부 공유 비특이/비정보 관측인 INFORMATION 경고."""
    seen, dup, nonspec = set(), 0, 0
    for al in alerts:
        units = frozenset(unit_of_obs.get(o, o) for o in al.get("obs_ids", ()))
        key = (al["level"], units, al.get("role") if not units else "")
        if units and key in seen:
            dup += 1
        seen.add(key)
        if al["level"] == "INFORMATION" and al.get("obs_ids") and set(al["obs_ids"]) <= nonspecific_obs:
            nonspec += 1
    by = {lv: sum(1 for a in alerts if a["level"] == lv) for lv in LEVELS}
    total = len(alerts)
    review = by["REVIEW_RECOMMENDED"] + by["URGENT_REVIEW"]
    return {"total": total, "by_level": by, "duplicate": dup, "nondiscriminating_info": nonspec, "review_worthy": review,
            "review_worthy_ratio": round(review / total, 3) if total else None}

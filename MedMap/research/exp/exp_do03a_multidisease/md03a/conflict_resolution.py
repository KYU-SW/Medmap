"""충돌 기록(사양 §2-D·§6 CONFLICT). 자동 해결하지 않는다 — 기록하고 의료진 검토로 넘긴다.

충돌 종류(모두 출처 있는 지식·환자 기록에서만 생김)
  RECORD_CONFLICT         같은 개념에 PRESENT·ABSENT 기록(02B kg.conflicts) — 어느 쪽도 선택하지 않음
  SUPPORT_VS_WEAKEN       한 질병에 지지 묶음 + 적용 가능한 약화 근거
  KNOWLEDGE_CONFLICT      지식 단언의 conflict_group(02B: 출처 간 계층 불일치 등) — 모듈이 선택한 단언에 있으면 기록
  RULE_APPLICABILITY      적용 조건 미충족으로 비활성된 규칙(충돌이 아니라 비적용 기록 — 별도 칸)
지침 간 출처·범위·최신성·구체성 비교로 한쪽을 고르는 규칙(사양 D)은 출처 있는 비교 기준이 지식에 없어 구현하지 않음 → PHYSICIAN_REVIEW.
"""
from __future__ import annotations


def collect_conflicts(kg, assessments: dict, mis) -> list[dict]:
    out = []
    for cid, obs in kg.conflicts:
        users = sorted(m for m, a in assessments.items() if any(i.concept_id == cid for i in a.supporting_evidence + a.contradicting_evidence))
        out.append({"type": "RECORD_CONFLICT", "concept": cid, "obs_ids": tuple(obs), "modules": tuple(users), "resolution": "PHYSICIAN_REVIEW",
                    "auto_resolved": False})
    for m, a in sorted(assessments.items()):
        if "SUPPORT_AND_APPLICABLE_WEAKENING" in a.uncertainty_reason:
            out.append({"type": "SUPPORT_VS_WEAKEN", "concept": a.disease_id, "obs_ids": tuple(sorted({i.obs_id for i in a.contradicting_evidence})),
                        "modules": (m,), "resolution": "PHYSICIAN_REVIEW", "auto_resolved": False})
    for mi in mis:
        groups = {}
        for x in mi.assertions:
            if x.conflict_group:
                groups.setdefault(x.conflict_group, []).append(x.assertion_id)
        for g, ids in sorted(groups.items()):
            out.append({"type": "KNOWLEDGE_CONFLICT", "concept": g, "obs_ids": (), "modules": (mi.module.module_id,), "assertions": tuple(sorted(ids)),
                        "resolution": "EXPERT_KNOWLEDGE_REVIEW", "auto_resolved": False})
    for m, a in sorted(assessments.items()):
        for r in a.inactive_rules:
            if r.state == "INACTIVE" and r.reason == "APPLICABILITY_UNMET":
                out.append({"type": "RULE_APPLICABILITY", "concept": r.finding_concept, "obs_ids": (), "modules": (m,),
                            "assertions": (r.assertion_id,), "unmet": r.unmet_conditions, "resolution": "NOT_APPLIED(삭제 아님)",
                            "auto_resolved": False})
    return out

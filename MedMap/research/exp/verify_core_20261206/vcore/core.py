"""검증 코어 진입점: verify(case) → 환자별 근거 장부(ledger). 순수 함수(입력 case 를 바꾸지 않음) — 가상 응답 재평가는 with_hypothetical() 로 사본에 덧붙여 같은 함수를 다시 부른다.

상태 표시는 단일 판정이 아니라 플래그 묶음(서로 가리지 않음):
  JUDGMENT_LINK_FAILED · KNOWLEDGE_MISSING · PATIENT_EVIDENCE_INSUFFICIENT · SUPPORT_FOUND · CONFLICT_FOUND · NEEDS_FURTHER_CHECK
'충분히 지지됨' 판정은 하지 않는다(근거 개수로 타당성 판정 금지 — sufficiency = NOT_ASSESSED).
"""
from __future__ import annotations

import copy

from . import VERSION, criteria, evidence, factcheck, judgment, record

FLAG_KO = {"JUDGMENT_LINK_FAILED": "의료진 판단 연결 실패", "KNOWLEDGE_MISSING": "의료 지식 부족", "PATIENT_EVIDENCE_INSUFFICIENT": "환자별 근거 부족",
           "SUPPORT_FOUND": "지지 근거 확인", "CONFLICT_FOUND": "상충 근거 확인", "NEEDS_FURTHER_CHECK": "추가 확인 필요"}


def with_hypothetical(case, observations):
    c = copy.deepcopy(case)
    c["hypothetical"] = list(c.get("hypothetical") or []) + list(observations)
    return c


def verify(case, use_criteria=True):
    case = copy.deepcopy(case)
    j = judgment.build(case["judgment"])
    obs = record.build(case)
    fc = factcheck.check(j, obs)
    ev = evidence.review(j, obs)
    cr = criteria.assess(j, obs) if use_criteria else {"called": False, "reason": "비활성"}
    E = ev["entries"]
    cat = lambda c: [e for e in E if e["category"] == c]  # noqa: E731
    direct, indirect, oppose = cat("DIRECT_SUPPORT"), cat("INDIRECT_SUPPORT"), cat("EXPLICIT_OPPOSE")
    crit_met = [r for r in cr.get("reviews", []) if r.get("criteria_met")]
    crit_contra = [r for r in cr.get("reviews", []) if r.get("contradicting")]
    flags, why = [], {}
    if not j["disease_cid"]:
        flags.append("JUDGMENT_LINK_FAILED")
        why["JUDGMENT_LINK_FAILED"] = j["link"]["status"]
    elif not ev["has_phenotype_knowledge"]:
        flags.append("KNOWLEDGE_MISSING")
        why["KNOWLEDGE_MISSING"] = f"판단 질환의 표현형 지식 관계 0(전체 관계 소견 {ev['n_profile_findings']} — 문헌·약물 등만)"
    if direct or crit_met:
        flags.append("SUPPORT_FOUND")
        why["SUPPORT_FOUND"] = f"직접 지지 {len(direct)}" + (f" · 진단 기준 충족 {len(crit_met)}" if crit_met else "")
    elif j["disease_cid"] and ev["has_phenotype_knowledge"]:
        flags.append("PATIENT_EVIDENCE_INSUFFICIENT")
        why["PATIENT_EVIDENCE_INSUFFICIENT"] = f"직접 지지 0(간접 {len(indirect)}, 질환 언급 {len(ev['judgment_mentions'])}은 근거로 세지 않음)"
    conflict_src = []
    if oppose:
        conflict_src.append(f"명시적 반대 {len(oppose)}")
    if any(f["status"] in ("MISMATCH", "RECORD_CONFLICT") for f in fc):
        conflict_src.append("인용 근거 불일치·기록 상충")
    if any(e["record_conflict"] for e in E):
        conflict_src.append("환자 기록 상충")
    if any(m.get("dx_status") in ("RULED_OUT", "WITHDRAWN") or m.get("polarity") == "ABSENT" for m in ev["judgment_mentions"]):
        conflict_src.append("기록에 같은 질환 배제·부정 언급")
    if crit_contra:
        conflict_src.append("진단 기준 반박 규칙")
    if conflict_src:
        flags.append("CONFLICT_FOUND")
        why["CONFLICT_FOUND"] = " · ".join(conflict_src)
    check_src = []
    if any(f["status"] != "MATCH" for f in fc):
        check_src.append("인용 근거 중 미일치(미확인·대기·연결 실패·비교 불가 포함)")
    if ev["pending"]:
        check_src.append(f"검사 대기 {len(ev['pending'])}")
    if indirect and not direct:
        check_src.append("간접 지지만 있음")
    if any(e["category"] == "NOT_COMPARABLE" for e in E):
        check_src.append("비교 불가 관측 있음")
    if check_src:
        flags.append("NEEDS_FURTHER_CHECK")
        why["NEEDS_FURTHER_CHECK"] = " · ".join(check_src)
    info_gap = {"patient_info_insufficient": bool(j["disease_cid"]) and ev["has_phenotype_knowledge"] and not direct,
                "knowledge_missing": "KNOWLEDGE_MISSING" in flags, "concept_link_failed": [x["oid"] for x in ev["excluded"] if x["reason"].startswith("AMBIGUOUS")]
                + [f["rid"] for f in fc if f["status"] == "CONCEPT_LINK_FAILED"] + (["JUDGMENT"] if "JUDGMENT_LINK_FAILED" in flags else []),
                "pending_tests": ev["pending"], "record_conflicts": [e["eid"] for e in E if e["record_conflict"]] + [f["rid"] for f in fc if f["status"] == "RECORD_CONFLICT"]}
    return {
        "version": VERSION, "case_id": case.get("case_id"),
        "A_judgment": {k: j[k] for k in ("jid", "disease_text", "disease_cid", "stage", "at", "raw", "reasons_status", "link")}
        | {"stated_reasons": [{"rid": r["rid"], "raw": r.get("raw")} for r in j["reasons"]]},
        "B_cited_reason_check": fc,
        "C_independent_evidence": {c: [e for e in E if e["category"] == c] for c in
                                   ("DIRECT_SUPPORT", "INDIRECT_SUPPORT", "EXPLICIT_OPPOSE", "RISK_OR_AUXILIARY", "RELATION_UNCONFIRMED", "NOT_COMPARABLE", "KNOWLEDGE_MISSING")},
        "C_kept_separately": {"judgment_mentions": ev["judgment_mentions"], "past_history_same_disease": ev["past_history_same_disease"],
                              "after_judgment": ev["after_judgment"], "excluded": ev["excluded"]},
        "D_information_gaps": info_gap,
        "E_trace": {"observations": obs, "knowledge": {"disease_cid": ev["disease_cid"], "has_phenotype_knowledge": ev["has_phenotype_knowledge"],
                                                         "n_profile_findings": ev["n_profile_findings"]}},
        "criteria": cr,
        "status_flags": flags, "status_why": why, "status_ko": [FLAG_KO[f] for f in flags],
        "counts": {"independent_direct": len(direct), "independent_indirect": len(indirect), "explicit_oppose": len(oppose),
                   "judgment_mentions_not_counted": len(ev["judgment_mentions"]), "observation_groups": len(E),
                   "observations": len(obs), "excluded": len(ev["excluded"])},
        "sufficiency": "NOT_ASSESSED(근거 개수로 타당성을 판정하지 않음 — 다음 단계 진단 조건 논리 평가에서)",
    }

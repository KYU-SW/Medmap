"""검증 코어 v0.2 진입점: verify(case) → 근거 장부 + 진단 기준 논리 평가 + 최소 결손 + 판단 단계 검토.

흐름: 기록 → 구조화(record) → 공통 시점·인스턴스(timepolicy·instances) → 사실 검증(factcheck) → 의학적 근거(evidence)
      → 근거 장부 기반 BASE-10B 요청(b10_adapter) → 조건 상태·논리 평가·최소 결손(criteria_logic·mds) → 판단 단계 검토
순수 함수(입력 case 를 바꾸지 않음). 가상 응답:
  - 관측 수준: with_hypothetical(case, obs) → 같은 verify() 재실행(전 단계 재계산, origin=HYPOTHETICAL 임시 상태)
  - 조건 수준(수치 범위 등 관측값을 만들 수 없는 경우): reevaluate_conditions(ledger, {조건: T/F/U}) → 같은 평가기로 기준·결손 재계산
상태 플래그(겹침): JUDGMENT_LINK_FAILED · KNOWLEDGE_MISSING · PATIENT_EVIDENCE_INSUFFICIENT · SUPPORT_FOUND · CONFLICT_FOUND · NEEDS_FURTHER_CHECK (+ TIME_UNVERIFIED)
"""
from __future__ import annotations

import copy

from . import VERSION, b10_adapter, criteria_logic, evidence, factcheck, judgment, record
from . import timepolicy as TP

VERSION = "vcore-0.3.0"  # noqa: F811
FLAG_KO = {"RELATION_FOUND_TIME_UNVERIFIED": "지지 관계 있음(판단 시점 미검증)", "NO_RELATION_FOUND_TIME_UNVERIFIED": "지지 관계 없음(판단 시점 미검증)",
           "CRITERIA_EVAL_FAILED": "진단 기준 평가 실패", "JUDGMENT_LINK_FAILED": "의료진 판단 연결 실패", "KNOWLEDGE_MISSING": "의료 지식 부족", "PATIENT_EVIDENCE_INSUFFICIENT": "환자별 근거 부족",
           "SUPPORT_FOUND": "지지 근거 확인", "CONFLICT_FOUND": "상충 근거 확인", "NEEDS_FURTHER_CHECK": "추가 확인 필요", "TIME_UNVERIFIED": "판단 시점 미검증"}


def with_hypothetical(case, observations):
    c = copy.deepcopy(case)
    c["hypothetical"] = list(c.get("hypothetical") or []) + [dict(o) for o in observations]
    return c


def stage_review(j, direct, crit, ev):
    """B(판단 단계) × A(질환 근거) → C(판단에 대한 검토 사유). 질환 근거 판정과 분리. '판단이 틀렸다'고 확정하지 않음."""
    st, items = j["stage"], []
    cs = (crit or {}).get("state")
    refuted = (crit or {}).get("refuted")
    nd = len(direct)
    if st in ("RULED_OUT", "WITHDRAWN"):
        if nd or cs == "MET":
            items.append({"type": "REVIEW_REASON_FOR_EXCLUSION", "text": f"배제 판단 재검토 사유 존재(직접 지지 {nd}" + (", 진단 기준 충족" if cs == "MET" else "") + ") — 배제가 틀렸다는 뜻 아님"})
        if refuted:
            items.append({"type": "CONSISTENT_REFUTATION", "text": "지침 기각 조합 충족 — 배제 판단과 같은 방향(자동 배제 아님)"})
        if not nd and cs != "MET":
            items.append({"type": "NO_CONTRARY_EVIDENCE_FOUND", "text": "배제에 반하는 직접 지지·기준 충족 없음(정보 부족일 수 있음)"})
    elif st == "CONFIRMED":
        if cs == "MET":
            items.append({"type": "CRITERIA_MET", "text": "확정 단계 — 출처 확인 진단 기준 충족(기준 충족 ≠ 확정 진단)"})
        elif cs in (None, "NO_CRITERIA_KNOWLEDGE"):
            items.append({"type": "NO_CRITERIA_AVAILABLE", "text": f"확정 단계 — 출처 확인 진단 기준 없음 또는 미실행, 직접 지지 {nd}"})
        else:
            items.append({"type": "CONFIRMED_WITHOUT_CRITERIA_MET", "text": f"확정 단계이나 진단 기준 상태 {cs} — 확정 근거 확인 필요"})
        if not nd:
            items.append({"type": "CONFIRMED_WITHOUT_DIRECT_SUPPORT", "text": "확정 단계이나 환자 직접 지지 근거 없음"})
        if refuted:
            items.append({"type": "REFUTATION_PRESENT", "text": "지침 기각 조합 충족 — 확정 판단 재검토 사유"})
    else:   # SUSPECTED · WORKING · UNSPECIFIED
        items.append({"type": "SUSPICION_SUPPORT", "text": f"의심 단계 — 직접 지지 {nd}" + (f", 진단 기준 {cs}" if cs else "")})
        if refuted:
            items.append({"type": "REFUTATION_PRESENT", "text": "지침 기각 조합 충족 — 의심 유지 재검토 사유(자동 배제 아님)"})
    return {"stage": st, "items": items, "note": "질환 근거(A)·판단 단계(B)·검토 사유(C)를 분리 — 일반 지지 소견 하나로 배제가 잘못됐다고 확정하지 않음"}


def validated_view(obs, j_at, tz=None, include_hypothetical=True):
    """JV v0.2 공통 검증 입력(근거 장부 view): 모든 판단 검증 모듈(대안·검사 대기·질문·안전 항목)이 원 입력 대신 이것만 읽는다.
    usable = 환자 본인 · 제외 아님 · 판단(검토) 시점에 이용 가능(timepolicy) · 결과 있음(대기·미시행 아님) · 불확실 극성 아님.
    pending = 환자 본인 · 제외 아님 · 판단 시점 이후 정보 아님 · 시각 순서 정상 · 대기·미시행 검사.
    그 밖의 관측은 사유와 함께 not_usable 에 남긴다(삭제 아님)."""
    usable, pending, rest = [], [], []
    for o in TP.annotate(obs, j_at, tz):
        t = o["time_status"]
        why = None
        if o.get("excluded"):
            why = "EXCLUDED"
        elif o.get("subject") != "PATIENT":
            why = "NOT_PATIENT"
        elif t == TP.HYPO and not include_hypothetical:
            why = "HYPOTHETICAL"
        elif t in (TP.AFTER, TP.ORDER_INVALID):
            why = t
        elif o.get("obs_type") in ("lab", "test") and o.get("test_status") in ("PENDING", "NOT_DONE"):
            pending.append(o)
            continue
        elif not TP.usable(t):
            why = t
        elif o.get("obs_type") not in ("lab", "test") and o.get("polarity") == "UNCERTAIN":
            why = "UNCERTAIN_POLARITY"
        elif o.get("obs_type") == "disease" and o.get("dx_status") in ("SUSPECTED", "RULED_OUT", "WITHDRAWN"):
            why = "HYPOTHESIS_MENTION"
        if why:
            rest.append({"oid": o["oid"], "why": why})
            continue
        usable.append(o)
    return {"usable": usable, "pending": pending, "not_usable": rest}


def verify(case, use_criteria=True, obs=None):
    """obs: 이미 구조화한 관측(JV v0.2 — 같은 사례의 다른 가설 검토가 같은 관측 장부를 재사용; 원 입력 재해석 금지)."""
    case = copy.deepcopy(case)
    tz = case.get("timezone")
    j = judgment.build(case["judgment"])
    judged_at = j.get("at")
    if case.get("review_at"):   # v0.3: 갱신 검토 시점(실제 응답 확인 시각) — 의료진 판단 시각은 그대로 보존하고 이용 가능 정보만 이 시점 기준
        j = dict(j, at=case["review_at"])
    obs = record.build(case) if obs is None else [dict(o) for o in obs]
    fc = factcheck.check(j, obs, tz)
    ev = evidence.review(j, obs, tz)
    has_hyp = any(o.get("origin") == "HYPOTHETICAL" for o in obs)
    if use_criteria:
        run = b10_adapter.run(j, obs, case.get("demographics"), tz, include_hypothetical=has_hyp)
        packs = [criteria_logic.evaluate_pack(lab, run) for lab in (run.get("info") or {}).get("labels") or []] if run.get("status") == "OK" else []
    else:
        run, packs = {"status": "NOT_RUN", "info": {"not_run": "비활성"}}, []
    crit = packs[0] if packs else None
    E = ev["entries"]
    jt_known = TP.parse(j.get("at"), tz) is not None

    def cat(c):
        return [e for e in E if e["category"] == c]
    usable = (TP.AVAILABLE, TP.HYPO)   # v0.3: 판단 시점 없음(NO_JT)은 '당시 확인 가능'을 확정하지 않음 → 시점 미검증 관계로 따로
    direct = [e for e in cat("DIRECT_SUPPORT") if e["time_status"] in usable]
    direct_no_jt = [e for e in cat("DIRECT_SUPPORT") if e["time_status"] == TP.NO_JT]
    direct_time_unknown = [e for e in cat("DIRECT_SUPPORT") if e["time_status"] in (TP.UNKNOWN, TP.TZ_INCOMPARABLE)]
    indirect, oppose = cat("INDIRECT_SUPPORT"), [e for e in cat("EXPLICIT_OPPOSE") if e["time_status"] in usable]
    flags, why = [], {}
    if not jt_known:
        flags.append("TIME_UNVERIFIED")
        why["TIME_UNVERIFIED"] = "판단 시점 없음 — 관계 탐색만, '판단 당시 확인' 아님"
    if not j["disease_cid"]:
        flags.append("JUDGMENT_LINK_FAILED")
        why["JUDGMENT_LINK_FAILED"] = j["link"]["status"]
    elif not ev["has_phenotype_knowledge"]:
        flags.append("KNOWLEDGE_MISSING")
        why["KNOWLEDGE_MISSING"] = f"판단 질환의 표현형 지식 관계 0(전체 관계 소견 {ev['n_profile_findings']})"
    crit_met = crit and crit.get("state") == "MET"
    if direct or crit_met:
        flags.append("SUPPORT_FOUND")
        why["SUPPORT_FOUND"] = f"직접 지지 {len(direct)}" + (" · 진단 기준 충족" if crit_met else "")
    elif direct_no_jt:   # v0.3: 시점 검증 불가 — 의료 관계는 있으나 당시 판단 지지로 확정하지 않음
        flags.append("RELATION_FOUND_TIME_UNVERIFIED")
        why["RELATION_FOUND_TIME_UNVERIFIED"] = f"직접 표현형 관계 {len(direct_no_jt)}(판단 시점 없음 — 당시 지지 미확정)"
    elif j["disease_cid"] and ev["has_phenotype_knowledge"] and not jt_known:
        flags.append("NO_RELATION_FOUND_TIME_UNVERIFIED")
        why["NO_RELATION_FOUND_TIME_UNVERIFIED"] = "판단 시점 없음 · 직접 표현형 관계도 없음"
    elif j["disease_cid"] and ev["has_phenotype_knowledge"]:
        flags.append("PATIENT_EVIDENCE_INSUFFICIENT")
        why["PATIENT_EVIDENCE_INSUFFICIENT"] = f"판단 시점 직접 지지 0(간접 {len(indirect)}, 시점 불명 직접 {len(direct_time_unknown)}, 질환 언급 {len(ev['judgment_mentions'])}은 근거 아님)"
    conflict_src = []
    if oppose:
        conflict_src.append(f"명시적 반대 {len(oppose)}")
    if any(f["status"] in ("MISMATCH", "RECORD_CONFLICT") for f in fc):
        conflict_src.append("인용 근거 불일치·기록 상충")
    if any(e["record_conflict"] for e in E):
        conflict_src.append("환자 기록 상충")
    if any(m.get("dx_status") in ("RULED_OUT", "WITHDRAWN") or m.get("polarity") == "ABSENT" for m in ev["judgment_mentions"]):
        conflict_src.append("기록에 같은 질환 배제·부정 언급")
    if crit and crit.get("refuted"):
        conflict_src.append("진단 기준 기각 규칙 충족")
    if conflict_src:
        flags.append("CONFLICT_FOUND")
        why["CONFLICT_FOUND"] = " · ".join(conflict_src)
    check_src = []
    if any(f["status"] != "MATCH" for f in fc):
        check_src.append("인용 근거 중 미일치")
    if ev["pending"]:
        check_src.append(f"검사 대기 {len(ev['pending'])}")
    if indirect and not direct:
        check_src.append("간접 지지만 있음")
    if direct_time_unknown:
        check_src.append(f"판단 시점 확인 불명 직접 지지 {len(direct_time_unknown)}")
    if any(e["category"] == "NOT_COMPARABLE" for e in E):
        check_src.append("비교 불가 관측 있음")
    if crit and crit.get("state") == "UNDETERMINED":
        check_src.append("진단 기준 미확인 조건 있음")
    if any(f["status"] == "TIME_UNVERIFIED" for f in fc):
        check_src.append("인용 근거 시점 미검증")
    if run.get("status") == "ERROR" or (run.get("status") not in (None, "OK", "NOT_RUN")):   # 2-1 기준 평가 실패 명시
        flags.append("CRITERIA_EVAL_FAILED")
        why["CRITERIA_EVAL_FAILED"] = f"진단 기준 평가 실패: {run.get('status')} {run.get('error') or ''}"[:300]
    if check_src:
        flags.append("NEEDS_FURTHER_CHECK")
        why["NEEDS_FURTHER_CHECK"] = " · ".join(check_src)
    info_gap = {"patient_info_insufficient": bool(j["disease_cid"]) and ev["has_phenotype_knowledge"] and not direct,
                "knowledge_missing": "KNOWLEDGE_MISSING" in flags,
                "concept_link_failed": [x["oid"] for x in ev["excluded"] if x["reason"].startswith("AMBIGUOUS")] + [f["rid"] for f in fc if f["status"] == "CONCEPT_LINK_FAILED"]
                + (["JUDGMENT"] if "JUDGMENT_LINK_FAILED" in flags else []),
                "pending_tests": ev["pending"], "record_conflicts": [e["eid"] for e in E if e["record_conflict"]] + [f["rid"] for f in fc if f["status"] == "RECORD_CONFLICT"],
                "time_unknown": [e["eid"] for e in E if e["time_status"] in (TP.UNKNOWN, TP.TZ_INCOMPARABLE)],
                "criteria_knowledge": (run.get("info") or {}).get("not_run")}
    return {
        "version": VERSION, "case_id": case.get("case_id"),
        "A_judgment": {k: j[k] for k in ("jid", "disease_text", "disease_cid", "stage", "raw", "reasons_status", "link")}
        | {"at": judged_at, "review_at": case.get("review_at") or judged_at, "stated_reasons": [{"rid": r["rid"], "raw": r.get("raw")} for r in j["reasons"]]},
        "B_cited_reason_check": fc,
        "C_independent_evidence": {c: [e for e in E if e["category"] == c] for c in
                                   ("DIRECT_SUPPORT", "INDIRECT_SUPPORT", "EXPLICIT_OPPOSE", "RISK_OR_AUXILIARY", "RELATION_UNCONFIRMED", "NOT_COMPARABLE", "KNOWLEDGE_MISSING")},
        "C_kept_separately": {k: ev[k] for k in ("judgment_mentions", "past_history_same_disease", "after_judgment", "excluded", "other_subject")},
        "D_information_gaps": info_gap,
        "V_validated": validated_view(obs, j.get("at"), tz),
        "E_trace": {"observations": obs, "instances": ev["instances"], "time_policy": ev["time_policy"],
                    "knowledge": {"disease_cid": ev["disease_cid"], "has_phenotype_knowledge": ev["has_phenotype_knowledge"], "n_profile_findings": ev["n_profile_findings"]}},
        "criteria_run": {k: run.get(k) for k in ("status", "request", "info", "input_dropped", "reviews", "error", "hypothesis_leaks", "self_support_violations", "finding_literals")},
        "criteria": packs,
        "judgment_stage_review": stage_review(j, direct, crit, ev),
        "status_flags": flags, "status_why": why, "status_ko": [FLAG_KO[f] for f in flags],
        "counts": {"independent_direct": len(direct), "independent_direct_time_unknown": len(direct_time_unknown), "direct_relation_no_judgment_time": len(direct_no_jt), "independent_indirect": len(indirect),
                   "explicit_oppose": len(oppose), "judgment_mentions_not_counted": len(ev["judgment_mentions"]), "observation_groups": len(E),
                   "observations": len(obs), "excluded": len(ev["excluded"]), "other_subject": len(ev["other_subject"])},
        "sufficiency": "NOT_ASSESSED(근거 개수로 타당성을 판정하지 않음)",
    }


def reevaluate_conditions(ledger, answers, extra_repeat=None):
    """조건 수준 가상 응답 → 같은 평가기(criteria_logic.evaluate_pack)로 기준·최소 결손 재계산. ledger 는 바꾸지 않는다(사본 사용).
    extra_repeat = {조건: n} — n개 이상(COUNT_DISTINCT) 안 검사 조건의 '다른 시점 재검 이상' 가정(값 생성 없음)."""
    run = copy.deepcopy(ledger["criteria_run"])
    return [criteria_logic.evaluate_pack(p["label"], run, extra_status=dict(answers), extra_repeat=extra_repeat) for p in ledger["criteria"]]

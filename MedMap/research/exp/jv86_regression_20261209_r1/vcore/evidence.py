"""의학적 근거 검토 — 판단 질환과 환자 관측(판단 시점까지 확인 가능한 것)을 기존 지식 관계와 대조해 분류.

분류(관측 묶음 1개 = 1항목, 같은 관측에 여러 출처 관계가 붙어도 1):
  DIRECT_SUPPORT     현재 환자 소견(양성) + 동의 개념(EXACT) 일치 + 표현형 관계(PHENO_FREQ/PHENO/UMLS_FINDING)
  INDIRECT_SUPPORT   표현형 관계지만 연결이 상·하위 개념(HIER) 또는 불확실 이름 연결(UNCERTAIN_LINK)
  EXPLICIT_OPPOSE    양성 소견에 지식상 '없음' 관계(PHENO_NOT/UMLS_EXCLUDES, EXACT)
  RISK_OR_AUXILIARY  위험 요인·노출 관계 · 진단 검사 관계(결과 해석 기준은 지식에 없음) · 빈도 높은 소견의 음성(필수조건 아님 — 반대 근거로 쓰지 않음)
  RELATION_UNCONFIRMED 관계 없음 또는 문헌 공출현(LIT)만 — 반대 근거 아님
  NOT_COMPARABLE     불확실 표현·가족/타인 관측·과거 소견·결과 판정 불가 검사
  KNOWLEDGE_MISSING  판단 질환에 표현형 지식이 없어 대조 불가
별도 보관(근거 아님): 같은 질환의 기록 언급(JUDGMENT_MENTION) · 같은 질환의 과거 확정 병력 · 검사 대기 · 판단 이후 정보 · 제외(제목·부정형·비임상·다의)
"""
from __future__ import annotations

from . import instances as INS
from . import kbx
from . import timepolicy as TP


def classify_obs(dcid, o, has_kb):
    """관측 1개 → (분류, 관계 목록, 설명). 판단 질환 dcid 는 연결된 질환 개념."""
    if o.get("subject") != "PATIENT":
        return "NOT_COMPARABLE", [], "환자 본인 관측 아님"
    is_test = o.get("obs_type") in ("lab", "test")
    if not is_test and o.get("polarity") == "UNCERTAIN":
        return "NOT_COMPARABLE", [], "불확실 표현"
    if not is_test and o.get("temporality") == "PAST" and o.get("obs_type") != "disease":
        return "NOT_COMPARABLE", [], "과거 소견(현재 상태 아님)"
    if not has_kb:
        return "KNOWLEDGE_MISSING", [], "판단 질환에 표현형 지식 없음"
    rels = kbx.relations(dcid, o["cid"]) if o.get("cid") else []
    pheno = [r for r in rels if r["kind"] in kbx.PHENO_KINDS]
    neg = [r for r in rels if r["kind"] in kbx.NEG_KINDS and r["match"] == "EXACT"]
    risk = [r for r in rels if r["kind"] in kbx.RISK_KINDS]
    dxt = [r for r in rels if r["kind"] == "DX_TEST"]
    if is_test:
        st = o.get("result_state")
        if dxt or pheno:
            if st in (None, "UNKNOWN"):
                return "NOT_COMPARABLE", dxt + pheno, "관련 검사이나 결과 판정 불가(기준 범위·정성 결과 없음)"
            return "RISK_OR_AUXILIARY", dxt + pheno, f"진단 관련 검사 결과 {st}(지식에 결과 해석 기준 없음 — 지지·반대로 쓰지 않음)"
        return "RELATION_UNCONFIRMED", rels, "지식 관계 없음(검사)"
    if o.get("polarity") == "PRESENT":
        if neg and not [r for r in pheno if r["match"] == "EXACT"]:
            return "EXPLICIT_OPPOSE", neg, "지식상 이 질환에서 '없음'으로 기록된 소견이 있음"
        ex = [r for r in pheno if r["match"] == "EXACT"]
        if ex:
            return "DIRECT_SUPPORT", ex + neg, "표현형 관계(동의 개념 일치)"
        if pheno:
            return "INDIRECT_SUPPORT", pheno, "표현형 관계이나 상·하위 또는 불확실 개념 연결"
        if risk:
            return "RISK_OR_AUXILIARY", risk, "위험 요인·노출 관계"
        return "RELATION_UNCONFIRMED", rels, ("문헌 공출현 관계만" if any(r["kind"] == "LIT" for r in rels) else "지식 관계 없음")
    # 음성 관측
    strong = [r for r in pheno if r["match"] == "EXACT" and r.get("lo") is not None and r["lo"] >= 0.8]
    if strong:
        return "RISK_OR_AUXILIARY", strong, "빈도 높은(≥80%) 소견의 음성 — 필수 조건이 아니므로 반대 근거로 쓰지 않음(참고)"
    return "RELATION_UNCONFIRMED", [r for r in rels if r["match"] == "EXACT"], "음성 관측(지지·반대 관계 없음)"


def review(judgment, obs, tz=None):
    """v0.2: 공통 시점 정책(timepolicy)·공통 인스턴스(instances) 사용. 환자 본인 관측만 근거 분류, 가족·타인은 따로 보관."""
    dcid = judgment.get("disease_cid")
    has_kb = bool(dcid) and kbx.has_phenotype_knowledge(dcid)
    out = {"disease_cid": dcid, "has_phenotype_knowledge": has_kb, "n_profile_findings": len(kbx.profile(dcid)) if dcid else 0,
           "entries": [], "judgment_mentions": [], "past_history_same_disease": [], "pending": [], "after_judgment": [], "excluded": [],
           "other_subject": [], "time_policy": {"judgment_at": judgment.get("at"), "timezone": tz}}
    pool = []
    for o in TP.annotate(obs, judgment.get("at"), tz):
        t = o["time_status"]
        if o.get("excluded"):
            out["excluded"].append({"oid": o["oid"], "name": o.get("name"), "reason": o["excluded"], "source": o.get("source")})
            continue
        if t == TP.ORDER_INVALID:   # v0.2(JV): 시각 순서 비정상 관측은 근거 장부에서 제외(삭제 아님, 사유 보존)
            out["excluded"].append({"oid": o["oid"], "name": o.get("name"), "reason": "TIME_ORDER_INVALID(결과 확인 시각 < 채취 시각)", "source": o.get("source")})
            continue
        if t == TP.AFTER:
            out["after_judgment"].append({"oid": o["oid"], "name": o.get("name"), "available_at": o.get("available_at"), "subject": o.get("subject")})
            continue
        if o.get("subject") != "PATIENT":   # 가족·타인 관측: 환자 근거로 쓰지 않음(가족력은 따로 표현)
            out["other_subject"].append({"oid": o["oid"], "name": o.get("name"), "subject": o.get("subject"), "polarity": o.get("polarity"),
                                         "obs_type": o.get("obs_type"), "time_status": t,
                                         "note": "가족력 — 위험 요인 정보일 수 있으나 환자 본인 관측 아님" if o.get("subject") == "FAMILY" else "타인 관측"})
            continue
        if o.get("obs_type") in ("lab", "test") and o.get("test_status") in ("PENDING", "NOT_DONE"):
            out["pending"].append({"oid": o["oid"], "name": o.get("name"), "status": o["test_status"], "lab_group": o.get("lab_group"), "time_status": t})
            continue
        if o.get("obs_type") == "disease" and dcid and kbx.is_same_disease(dcid, o.get("cid")):
            rec = {"oid": o["oid"], "name": o.get("name"), "polarity": o.get("polarity"), "dx_status": o.get("dx_status"), "temporality": o.get("temporality"),
                   "time_status": t, "source": o.get("source")}
            if o.get("temporality") == "PAST" and o.get("polarity") == "PRESENT":
                out["past_history_same_disease"].append(rec)
            else:
                out["judgment_mentions"].append(rec)
            continue
        pool.append(o)
    byid = {o["oid"]: o for o in pool}
    insts = INS.build(pool, tz)
    for i, ((subj, tgt), its) in enumerate(sorted(INS.by_target(insts).items(), key=lambda kv: str(kv[0]))):
        rep_i, changed, no_time = INS.latest(its, tz)
        o = byid[rep_i["rep"]["oid"]]
        cat, rels, why = classify_obs(dcid, o, has_kb) if dcid else ("NOT_COMPARABLE", [], "판단 질환 연결 실패")
        all_rels = kbx.relations(dcid, o["cid"]) if (dcid and o.get("cid")) else []
        conflict = rep_i["status"] == "CONFLICT"
        if conflict:
            cat, why = "NOT_COMPARABLE", f"기록 상충 — 같은 관측({rep_i['id'][0]}:{rep_i['id'][1]})에 해소되지 않은 서로 다른 값 {rep_i.get('conflict_values')}"
        elif no_time:
            cat, why = "NOT_COMPARABLE", "기록마다 값이 다르나 같은 관측인지 확인할 시각·검체 식별 없음(상충으로 판정하지 않음)"
        elif changed:
            why += " · 시점별 변화(판단 시점 기준 최신 관측 사용)"
        if rep_i["status"] == "RESOLVED":
            why += f" · 정정·최종 결과로 해소({rep_i['resolution']['rule']})"
        if o.get("nonclinical_candidate"):
            why += " · 비임상 후보(일반 의미 유형 + 질환 관계 0)"
        members = [m for x in its for m in x["members"]]
        out["entries"].append({
            "eid": f"E{i + 1:03d}", "category": cat, "why": why, "concept": o.get("cid"), "name": o.get("name"), "obs_type": o.get("obs_type"),
            "polarity": o.get("polarity"), "result_state": o.get("result_state"), "value": o.get("value"), "unit": o.get("unit"),
            "representative_oid": o["oid"], "time_status": o["time_status"], "record_conflict": conflict, "conflict_values": rep_i.get("conflict_values"),
            "resolution": rep_i.get("resolution"), "changed_over_time": bool(changed), "time_unknown_disagreement": bool(no_time),
            "nonclinical_candidate": bool(o.get("nonclinical_candidate")), "hypothetical": any(byid[m].get("origin") == "HYPOTHETICAL" for m in members),
            "observation_ids": members, "n_mentions": len(members), "n_instances": len(its),
            "observed_at": sorted({str(byid[m].get("observed_at")) for m in members}), "sources": [byid[m].get("source") for m in members],
            "relations_basis": [{k: r[k] for k in ("match", "kind", "origin", "src", "x", "x_name", "band")} for r in rels],
            "relations_all": [{k: r[k] for k in ("match", "kind", "origin", "src", "x", "x_name", "band")} for r in all_rels],
            "relation_origins": sorted({r["origin"] for r in all_rels}), "n_relations": len(all_rels)})
    out["instances"] = [{"key": [str(x) for x in i["key"]], "members": i["members"], "status": i["status"], "resolution": i["resolution"],
                         "conflict_values": i.get("conflict_values")} for i in insts]
    return out

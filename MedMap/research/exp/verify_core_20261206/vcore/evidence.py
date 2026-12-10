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

from . import kbx
from .judgment import ts


def _canon(o):
    """같은 관측 대상 묶음 키(시점·극성 무관 — 같은 대상의 반복 관측은 독립 근거 여럿이 아님)."""
    if o.get("obs_type") in ("lab", "test") and o.get("lab_group"):
        return ("LAB", o["lab_group"])
    return ("C", min(kbx.same(o["cid"])) if o.get("cid") else o["oid"])


def _state(o):
    return o.get("polarity") if o.get("obs_type") not in ("lab", "test") else (o.get("result_state"), o.get("value"))


def _representative(os_):
    """판단 시점까지의 관측 중 최신 것. 같은 관측 시각에 서로 다른 값이 있으면 상충."""
    by_t = {}
    for x in os_:   # 같은 관측 판정: 관측 시각이 명시되고 같을 때만(시각 없는 서술 기록은 한 기록 안에도 여러 시점이 섞임 — 상충으로 보지 않음)
        if x.get("observed_at"):
            by_t.setdefault(str(x["observed_at"]), []).append(x)
    conflict = [t for t, xs in by_t.items() if len({str(_state(x)) for x in xs}) > 1]
    rep = sorted(os_, key=lambda x: (str(x.get("observed_at") or ""), x["oid"]))[-1]
    changed = len({str(_state(x)) for x in os_}) > 1 and not conflict
    no_time_disagree = changed and any(not x.get("observed_at") for x in os_)
    return rep, conflict, changed, no_time_disagree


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


def review(judgment, obs):
    dcid = judgment.get("disease_cid")
    jt = ts(judgment.get("at"))
    has_kb = bool(dcid) and kbx.has_phenotype_knowledge(dcid)
    out = {"disease_cid": dcid, "has_phenotype_knowledge": has_kb, "n_profile_findings": len(kbx.profile(dcid)) if dcid else 0,
           "entries": [], "judgment_mentions": [], "past_history_same_disease": [], "pending": [], "after_judgment": [], "excluded": [], "hypothetical": []}
    groups = {}
    for o in obs:
        at = ts(o.get("available_at") or o.get("observed_at"))
        if o.get("excluded"):
            out["excluded"].append({"oid": o["oid"], "name": o.get("name"), "reason": o["excluded"], "source": o.get("source")})
            continue
        if jt and at and at > jt and o.get("origin") != "HYPOTHETICAL":
            out["after_judgment"].append({"oid": o["oid"], "name": o.get("name"), "available_at": o.get("available_at")})
            continue
        if o.get("obs_type") in ("lab", "test") and o.get("test_status") in ("PENDING", "NOT_DONE"):
            out["pending"].append({"oid": o["oid"], "name": o.get("name"), "status": o["test_status"], "lab_group": o.get("lab_group")})
            continue
        if o.get("obs_type") == "disease" and dcid and kbx.is_same_disease(dcid, o.get("cid")):
            rec = {"oid": o["oid"], "name": o.get("name"), "polarity": o.get("polarity"), "dx_status": o.get("dx_status"), "temporality": o.get("temporality"),
                   "subject": o.get("subject"), "source": o.get("source")}
            if o.get("temporality") == "PAST" and o.get("polarity") == "PRESENT" and o.get("subject") == "PATIENT":
                out["past_history_same_disease"].append(rec)   # 과거 확정 병력 — 출처·의미 보존(현재 판단의 독립 근거로 세지 않음)
            else:
                out["judgment_mentions"].append(rec)          # 질환명 언급 — 독립 환자 근거 아님
            continue
        key = _canon(o)
        groups.setdefault(key, []).append(o)
    for i, (key, os_) in enumerate(sorted(groups.items(), key=lambda kv: str(kv[0]))):
        o, conflict, changed, no_time = _representative(os_)
        cat, rels, why = classify_obs(dcid, o, has_kb) if dcid else ("NOT_COMPARABLE", [], "판단 질환 연결 실패")
        all_rels = kbx.relations(dcid, o["cid"]) if (dcid and o.get("cid")) else []
        if conflict:
            cat, why = "NOT_COMPARABLE", f"기록 상충 — 같은 관측 시각({', '.join(conflict)})에 서로 다른 값"
        elif no_time:
            cat, why = "NOT_COMPARABLE", "기록마다 값이 다르나 관측 시각 없음 — 같은 관측인지 확인 불가(상충으로 판정하지 않음)"
        elif changed:
            why += " · 시점별 변화(판단 시점 기준 최신 관측 사용)"
        if o.get("nonclinical_candidate"):
            why += " · 비임상 후보(일반 의미 유형 + 질환 관계 0)"
        out["entries"].append({
            "eid": f"E{i + 1:03d}", "category": cat, "why": why, "concept": o.get("cid"), "name": o.get("name"), "obs_type": o.get("obs_type"),
            "polarity": o.get("polarity"), "result_state": o.get("result_state"), "value": o.get("value"), "unit": o.get("unit"),
            "representative_oid": o["oid"], "record_conflict": bool(conflict), "changed_over_time": bool(changed), "time_unknown_disagreement": bool(no_time),
            "nonclinical_candidate": bool(o.get("nonclinical_candidate")),
            "observation_ids": [x["oid"] for x in os_], "n_mentions": len(os_), "hypothetical": any(x.get("origin") == "HYPOTHETICAL" for x in os_),
            "observed_at": sorted({str(x.get("observed_at")) for x in os_}), "sources": [x.get("source") for x in os_],
            "relations_basis": [{k: r[k] for k in ("match", "kind", "origin", "src", "x", "x_name", "band")} for r in rels],
            "relations_all": [{k: r[k] for k in ("match", "kind", "origin", "src", "x", "x_name", "band")} for r in all_rels],
            "relation_origins": sorted({r["origin"] for r in all_rels}), "n_relations": len(all_rels)})
    return out

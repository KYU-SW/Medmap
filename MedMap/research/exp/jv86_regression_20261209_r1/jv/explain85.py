"""85회차 판단 검증 4축 + 검증 가능한 설명 주장(지시 5·14절).

입력 = run2 출력(공통 근거 장부) + bidir.analyze(양방향 효과) + acquire.plan(확인 계획). 새 판정을 하지 않는다 — 이미 계산된 필드를 4축으로 정리하고,
설명을 '주장(claim) 단위 구조'로 만든 뒤 자연어는 그 구조에서만 조립한다(문장 생성 모델 없음).
축 1 FACT     : 의료진 인용 사실 ↔ 환자 기록(cited_fact_checks)
축 2 SUPPORT  : 확인된 관측이 현재 가설과 맺는 의료적 관계(evidence_value — 직접 진단 근거·비특이 의심 계기·위험인자·일반 관련·반박·관계 미확인)
축 3 STAGE    : 현재 단계(의심·확정·배제)의 충분성(states·진단 기준 상태·부족 이유)
축 4 DISCRIM  : 대안 질환별 구별 상태(양방향 구별 — 출처 구별·배제·공통 소견·개별 해결·관계 미확인)
한 축의 결과로 다른 축을 대신하지 않는다(예: 인용 사실 일치 ≠ 의료적 지지 ≠ 단계 충분 ≠ 대안 구별).
check_claims(): 주장마다 근거(관측 식별자·장부 상태·지식 라벨)를 다시 대조해 오류 유형을 돌려준다(지시 14절 오류 목록 중 자동 검사 가능한 것)."""
from __future__ import annotations

import re

DIRECT = {"DIRECT_DIAGNOSTIC"}
NONSPEC = {"NONSPECIFIC_TRIGGER", "GENERAL_SUPPORT", "INDIRECT"}
DISC_BASIS = {"VERIFIED_FAVORS_CURRENT", "VERIFIED_FAVORS_ALT", "EXCLUDES_CURRENT", "EXCLUDES_ALT", "REFUTES_CURRENT", "REFUTES_ALT"}


def axis_fact(o):
    cf = o.get("cited_fact_checks") or []
    if not cf:
        return {"status": "NO_CITED_REASON", "items": [], "why": "의료진 인용 근거 미기재 — 사실 검증 대상 없음(평가 불가와 구분)"}
    st = [c["status"] for c in cf]
    if any(s in ("MISMATCH", "RECORD_CONFLICT") for s in st):
        s = "CONFLICT"
    elif all(s == "MATCH" for s in st):
        s = "CONSISTENT"
    else:
        s = "PARTLY_UNCONFIRMED"
    return {"status": s, "items": [{"cited_id": i, "raw": c["raw"], "status": c["status"], "why": c.get("why")} for i, c in enumerate(cf)]}


def axis_support(o):
    ev = o.get("evidence_value") or []
    cls = {e["value_class"] for e in ev}
    if "EXPLICIT_REFUTE" in cls:
        s = "HAS_REFUTING_EVIDENCE"
    elif cls & DIRECT:
        s = "DIRECT_DIAGNOSTIC_EVIDENCE"
    elif cls & NONSPEC:
        s = "NONSPECIFIC_ONLY"
    elif "RISK_FACTOR" in cls:
        s = "RISK_FACTOR_ONLY"
    elif cls & {"UNKNOWN_RELATION"}:
        s = "RELATION_UNKNOWN"
    else:
        s = "NO_EVIDENCE"
    return {"status": s, "refuting_present": "EXPLICIT_REFUTE" in cls,
            "items": [{"eid": e["eid"], "name": e["name"], "oids": e["oids"], "relation": e["value_class"], "criteria_leaves": e.get("criteria_leaves")} for e in ev]}


def axis_stage(o):
    S = set(o.get("states") or [])
    st = (o.get("judgment") or {}).get("stage")
    if {"HOLD", "KNOWLEDGE_MISSING", "TIME_UNVERIFIABLE", "SYSTEM_ERROR"} & S and "SUPPORTED" not in S:
        v = "UNDETERMINABLE"
    elif "CONTRARY_EVIDENCE" in S:
        v = "CONTRADICTED" if "SUPPORTED" not in S else "SUFFICIENT_WITH_CONFLICT"
    elif "SUPPORTED" in S:
        v = "SUFFICIENT"
    else:
        v = "INSUFFICIENT"
    return {"stage": st, "verdict": v, "states": sorted(S), "criteria_state": (o.get("sufficiency") or {}).get("criteria_state"),
            "refuted": (o.get("sufficiency") or {}).get("refuted"), "reasons": [r["code"] for r in o.get("reasons") or []],
            "note": "진단 기준 충족 ≠ 임상 확정 · 기준 불충족 ≠ 배제"}


def axis_discrimination(an, o=None):
    """대안·동반 질환별 구별 상태. 분석 항목이 없는 대안(지식 묶음 밖 등)도 빠뜨리지 않고 '구별 지식 부족'으로 둔다."""
    out = {}
    for a in ((o or {}).get("alternatives") or []) + ((o or {}).get("comorbidity") or []):
        out[a["disease"]] = {"alt": a["disease"], "label": a.get("label"), "role": a.get("role"), "discriminating_keys": [], "individual_keys": [],
                             "common_keys": [], "unknown_keys": [], "tool_keys": []}
    for it in (an or {}).get("items") or []:
        for pr in it.get("pairs") or []:
            d = pr["D1"]
            a = out.setdefault(pr["alt"], {"alt": pr["alt"], "role": pr.get("role"), "discriminating_keys": [], "individual_keys": [], "common_keys": [],
                                           "unknown_keys": [], "tool_keys": []})
            lab = set(d["labels"])
            if d.get("discriminates"):
                a["discriminating_keys"].append(it["key"])
            elif lab & {"COMMON_SUPPORT", "POSITIVE_IN_BOTH"}:
                a["common_keys"].append(it["key"])
            elif lab & {"CURRENT_INDEPENDENT_SUPPORT", "ALT_INDEPENDENT_SUPPORT", "BOTH_RESOLVE_LIMITED"} or d.get("resolves_alt") or d.get("resolves_current"):
                a["individual_keys"].append(it["key"])
            else:
                a["unknown_keys"].append(it["key"])
            if "GUIDELINE_DIFFERENTIAL_TOOL" in lab:
                a["tool_keys"].append(it["key"])
    for a in out.values():
        a["status"] = ("DISCRIMINABLE_WITH_SOURCED_KNOWLEDGE" if a["discriminating_keys"] else
                       "INDIVIDUAL_EVALUATION_ONLY" if a["individual_keys"] else
                       "SHARED_FINDINGS_ONLY" if a["common_keys"] else "DISCRIMINATION_KNOWLEDGE_MISSING")
    return sorted(out.values(), key=lambda x: x["alt"])


def axes(o, an=None):
    return {"FACT": axis_fact(o), "SUPPORT": axis_support(o), "STAGE": axis_stage(o), "DISCRIM": axis_discrimination(an, o)}


# ---------------- 설명 주장 ----------------
def claims(o, an=None, pl=None):
    """설명 = 주장 목록. 각 주장: type · obs_ids · cited_id · disease · comparator · relation · condition · state · conclusion · uncertainty · source · text."""
    dz = ((o.get("_ledger") or {}).get("criteria") or [{}])[0].get("disease") or (o.get("judgment") or {}).get("disease_cid")
    C = []
    ax = axes(o, an)
    for f in ax["FACT"]["items"]:
        C.append({"type": "CITED_FACT", "cited_id": f["cited_id"], "obs_ids": [], "disease": dz, "conclusion": f["status"],
                  "text": f"인용 '{f['raw']}': {f['status']}"})
    for e in ax["SUPPORT"]["items"]:
        C.append({"type": "MEDICAL_RELATION", "obs_ids": e["oids"], "disease": dz, "relation": e["relation"], "condition": e.get("criteria_leaves"),
                  "conclusion": e["relation"], "text": f"{e['name']} → {dz}: {e['relation']}"})
    s = ax["STAGE"]
    C.append({"type": "STAGE_SUFFICIENCY", "obs_ids": [], "disease": dz, "state": s["criteria_state"], "condition": s["reasons"],
              "conclusion": s["verdict"], "uncertainty": s["note"], "text": f"단계 {s['stage']}: {s['verdict']} (기준 {s['criteria_state']}, 이유 {s['reasons']})"})
    for it in (an or {}).get("items") or []:
        for pr in it.get("pairs") or []:
            d = pr["D1"]
            C.append({"type": "DISCRIMINATION", "key": it["key"], "obs_ids": [], "disease": dz, "comparator": pr["alt"], "relation": d["labels"],
                      "conclusion": d["discrimination"], "discriminates": d.get("discriminates"),
                      "source": sorted({x["source"]["id"] for x in d.get("verified", []) if x.get("source")}) or None,
                      "text": f"{it['key']}: {dz} vs {pr['alt']} — 구별 {d['discrimination']} {d['labels']}"})
    for q in (pl or {}).get("questions") or []:
        C.append({"type": "QUESTION_NEED", "key": q["key"], "method": q.get("method"), "addresses": q.get("addresses"), "conclusion": "NEEDED",
                  "uncertainty": q.get("cannot_resolve"), "text": f"질문/기록 {q['key']}({q.get('method_q')}): {q.get('addresses')}"})
    for t in (pl or {}).get("tests") or []:
        C.append({"type": "TEST_NEED", "key": t["key"], "keys": t.get("keys"), "test_status": t["test_status"], "kind": t.get("kind"),
                  "condition": t.get("applicability"), "addresses": t.get("addresses"), "conclusion": t["test_status"], "source": t.get("sources"),
                  "text": f"검사 {t.get('names')}: {t['test_status']} — {t.get('why')}"})
    return C


NEG_EXCL = re.compile(r"배제(?!\s*아님)(?!\s*근거 아님)")


def check_claims(C, o, an=None, pl=None):
    """주장 ↔ 계산·장부 대조 → 오류 [(유형, 주장 번호, 설명)]. 유형은 지시 14절 목록 이름."""
    led = o.get("_ledger") or {}
    usable = {x["oid"] for x in (led.get("V_validated") or {}).get("usable", [])}
    after = {x["oid"] for x in (led.get("C_kept_separately") or {}).get("after_judgment", [])}
    if isinstance(led.get("E_trace"), dict):
        after |= {x["oid"] for x in led["E_trace"].get("after_judgment", [])}
    from vcore import record as REC
    pend_concepts = set()
    for x in (led.get("V_validated") or {}).get("pending", []):
        if x.get("b09_test") and REC.canonical_test_state(x) in REC.TS_RESULT_AWAITED:
            from vcore import mds as _m
            pend_concepts |= set(_m.concept_of_short(x["b09_test"]))
    from vcore import mds   # 검사 코드 → 검사 개념(정확 대조 — 문자열 포함 관계로 같은 검사라 하지 않음)
    resulted_concepts = set()
    for x in (led.get("V_validated") or {}).get("usable", []):
        if x.get("obs_type") in ("lab", "test") and x.get("b09_test"):
            resulted_concepts |= set(mds.concept_of_short(x["b09_test"]))
    bykey = {it["key"]: it for it in (an or {}).get("items") or []}
    E = []
    for i, c in enumerate(C):
        for oid in c.get("obs_ids") or []:
            if oid in after:
                E.append(("FUTURE_INFO_AS_EVIDENCE", i, oid))
            elif oid not in usable:
                E.append(("FACT_NOT_IN_RECORD", i, oid))
        if c["type"] == "DISCRIMINATION":
            lab = set(c["relation"])
            if c["conclusion"] in ("STRONG", "MODERATE") and not lab & DISC_BASIS:
                E.append(("GENERAL_RELATION_AS_STRONG_DISCRIMINATION", i, c["key"]))
            if "ALT_RELATION_UNKNOWN" in lab and c["conclusion"] in ("STRONG", "MODERATE") and not lab & DISC_BASIS:
                E.append(("KNOWLEDGE_GAP_AS_DISCRIMINATION", i, c["key"]))
            it = bykey.get(c["key"]) or {}
            for dzx, effs in (it.get("effects") or {}).items():
                for a, e in effs.items():
                    if e.get("refute") and not (e.get("exclude") or e.get("med_refute")):
                        E.append(("NOT_MET_AS_EXCLUSION", i, f"{dzx}={a}"))
        if c["type"] == "MEDICAL_RELATION" and c["relation"] == "RISK_FACTOR" and c["conclusion"] in ("DIRECT_DIAGNOSTIC",):
            E.append(("RISK_FACTOR_AS_CONFIRMATION", i, c.get("obs_ids")))
        if c["type"] == "STAGE_SUFFICIENCY" and c["conclusion"] == "SUFFICIENT" and (o.get("judgment") or {}).get("stage") in ("CONFIRMED", "DIAGNOSED") \
                and c.get("state") != "MET":
            E.append(("CONFIRMED_WITHOUT_CRITERIA", i, c.get("state")))
        if c["type"] == "TEST_NEED":
            kc = {cc for k in (c.get("keys") or [c["key"]]) if k.startswith("LAB:") for cc in k[4:].split("|")}
            if c["test_status"] == "RESULT_CHECK" and not (kc & pend_concepts):
                E.append(("TEST_STATE_MISMATCH", i, c["key"]))
            key_concepts = {cc for k in (c.get("keys") or [c["key"]]) if k.startswith("LAB:") for cc in k[4:].split("|")}
            if c.get("kind") == "NEW_TEST_REVIEW" and c["test_status"] in ("CURRENT_REVIEW", "CONDITIONAL") and key_concepts & resulted_concepts:
                E.append(("EXISTING_TEST_AS_NEW", i, c["key"]))
            if any(v == "F" for a in (c.get("condition") or []) for v in (a or {}).values()) and c["test_status"] != "NOT_APPLICABLE":
                E.append(("APPLICABILITY_IGNORED", i, c["key"]))
        if c["type"] == "QUESTION_NEED" and c.get("method") == "TEST":
            E.append(("TEST_AS_QUESTION", i, c["key"]))
        if NEG_EXCL.search(c.get("text") or "") and c["type"] != "TEST_NEED" and not any(x in set(c.get("relation") or []) for x in ("EXCLUDES_CURRENT", "EXCLUDES_ALT")) \
                and c["type"] == "DISCRIMINATION":
            E.append(("TEXT_CLAIMS_EXCLUSION", i, c["text"][:80]))
    return E


def render(C):
    """자연어 설명 = 주장 text 를 순서대로(새 내용 없음). 주장과 다른 문장이 끼지 않음을 보장하기 위해 주장에서만 조립."""
    return [c["text"] for c in C]

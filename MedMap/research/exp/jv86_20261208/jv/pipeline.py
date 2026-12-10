"""통합 판단 검증 파이프라인 JV v0.1 (82회차, 2026-12-07) — vcore v0.3 재사용(원본 무수정, import 만).

흐름: 입력(의료진 판단 + 독립 관측) → vcore.verify(사실 대조·B19 지식 관계·BASE-10B 기준·최소 결손·단계 검토)
     → 상태(다중) → 부족 원인(D1–D11) → 대안·동반 질환(E) → 질문·기록 확인(F) → 검사 검토(G) → 설명(H) → 실제 응답 반영(update)
출력 = 공통 계약(지시 6절 23항목, 키 = CONTRACT_KEYS). 확률·민감도·비용을 만들지 않음 — 출처 있는 지식 묶음(BASE-10B YAML)과 B19 지식 관계만.
상태 알고리즘 변형(같은 장부 위, 비교용):
  B0 KEEP   : 항상 '뒷받침됨'(의료진 판단 유지)
  B1 COUNT  : 지지(직접+간접) > 반대 → 뒷받침, 반대 > 0 → 상충, 그 외 일부 근거/부족
  B3 CRIT   : BASE-10B 기준 상태만(MET=뒷받침, NOT_MET=상충, 미결정=일부) — 단계 무관
  B7 V03    : v0.3 상태 플래그 대응(SUPPORT_FOUND=뒷받침, CONFLICT_FOUND=상충, 부족=일부, 지식 부족, 시점 미검증)
  JV        : 판단 단계 조건부 논증(Claude 제안) — 의심/확정/배제마다 다른 충분 조건 + 인용 사실 문제·반대 근거·시점·지식 부족을 별도 상태로 병존
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

V3 = Path(__file__).resolve().parents[1]   # v0.2: 같은 작업 공간의 공통 코어(vcore 사본, 직접 수정)
if str(V3) not in sys.path:
    sys.path.insert(0, str(V3))
from vcore import core, mds, qvalue, kbx  # noqa: E402

VERSION = "jv-0.1.0"
STATES = {
    "SUPPORTED": "현재 근거로 판단 단계가 뒷받침됨",
    "PARTIAL": "일부 근거가 있으나 충분하지 않음",
    "NO_SUPPORT": "판단을 뒷받침하는 근거를 찾지 못함",
    "CITED_CONFLICT": "인용한 사실이 기록과 상충함",
    "CONTRARY_EVIDENCE": "의료진 판단과 상충하는 근거 존재",
    "TIME_UNVERIFIABLE": "판단 시점 검증 불가",
    "KNOWLEDGE_MISSING": "적용 가능한 의료 지식 부족",
    "NO_CITED_REASON": "의료진의 인용 근거 미기재",
    "HOLD": "판단 보류",
    "NOT_APPLICABLE": "기준 적용 대상 아님",
    "SYSTEM_ERROR": "시스템 계산 오류",
}
REASONS = {
    "D1": "의료진이 인용한 사실을 확인할 수 없음", "D2": "인용한 사실이 실제 기록과 상충함", "D3": "현재 소견의 질환 특이성이 부족함",
    "D4": "진단 기준의 중요한 조건이 미확인임", "D5": "확정 또는 배제 단계의 요구 조건이 부족함", "D6": "독립적인 객관적 근거가 부족함",
    "D7": "기존 근거가 중복되거나 독립적이지 않음", "D8": "다른 질환에서도 같은 소견이 나타날 수 있음", "D9": "현재 판단과 상충하는 관측이 있음",
    "D10": "현재 의료 지식으로는 관련성을 판단할 수 없음", "D11": "판단 시점에 해당 정보가 이용 가능했는지 확인할 수 없음",
}
CONTRACT_KEYS = ["judgment", "cited_fact_checks", "support", "oppose", "indirect_and_risk", "states", "sufficiency", "reasons", "missing_conditions",
                 "knowledge_gaps", "alternatives", "comorbidity", "shared_evidence", "differential_evidence", "questions", "record_checks", "tests",
                 "urgent", "explanation", "sources", "limits", "version", "variant"]
CITE_PROBLEM = {"UNCONFIRMED_AT_TIME": "D1", "CONCEPT_LINK_FAILED": "D1", "NOT_COMPARABLE": "D1", "MISMATCH": "D2", "TIME_UNVERIFIED": "D11", "LATER_VALUE_MATCH": "D11"}
PACKS = None


def packs():
    global PACKS
    if PACKS is None:
        P = mds.packs()
        PACKS = {v["disease"]: v for v in P.values()}
    return PACKS


def _pack_of(led):
    c = (led.get("criteria") or [None])[0]
    return packs().get(c["disease"]) if c else None, c


def _leaf_status(crit):
    """기준 평가에서 조건별 현재 상태(T/F/U). sat/unsat 경로에 안 나오는 결정 조건은 outcomes 키에 없음 → 결정된 것으로 보고 별도 표시 안 함."""
    ce = (crit or {}).get("criteria_eval") or {}
    unknown = set(ce.get("unknown_leaves") or [])
    return unknown, set(ce.get("conflict_leaves") or [])


def _true_leaves(crit, pack):
    """현재 참(T)인 기준·기각 조건 — BASE-10B 실행 결과(reviews)·vcore 상태에서. vcore 가 내보내는 leaf 상태 사용."""
    out = set()
    for key in ("criteria_eval", "refuting_eval"):
        ce = (crit or {}).get(key) or {}
        for k, v in (ce.get("leaf_states") or {}).items():
            if v == "T":
                out.add(k)
    return out


def leaf_states(led):
    """vcore 기준 평가 입력 상태(조건 → T/F/U/C). evaluate_pack 이 쓰는 상태를 criteria_run 에서 재구성."""
    from vcore import criteria_logic as CL
    pk, crit = _pack_of(led)
    if not crit:
        return {}
    run = led["criteria_run"]
    root, lvs = mds.build_tree(pk, "criteria")
    st = {n: CL.leaf_status(lvs[n], run) for n in mds.leaf_names(root) if n in lvs}
    if pk.get("refuting"):
        r2, l2 = mds.build_tree(pk, "refuting")
        st.update({n: CL.leaf_status(l2[n], run) for n in mds.leaf_names(r2) if n in l2})
    return {k: (v[0] if isinstance(v, tuple) else v) for k, v in st.items()}


# ---------------- 상태 ----------------
def _ev(led):
    C = led["C_independent_evidence"]
    return {k: C.get(k) or [] for k in ("DIRECT_SUPPORT", "INDIRECT_SUPPORT", "EXPLICIT_OPPOSE", "RISK_OR_AUXILIARY", "RELATION_UNCONFIRMED", "NOT_COMPARABLE", "KNOWLEDGE_MISSING")}


def _at_judgment(items):
    return [e for e in items if e.get("time_status") in ("AVAILABLE_AT_JUDGMENT", None)]


def states_of(led, variant="JV", lstates=None):
    j = led["A_judgment"]
    st = j["stage"]
    ev = _ev(led)
    pk, crit = _pack_of(led)
    cs = (crit or {}).get("state")
    refuted = bool((crit or {}).get("refuted"))
    cited = led["B_cited_reason_check"]
    flags = set(led.get("status_flags") or [])
    no_jt = j.get("at") is None
    d, ind, opp, risk = (_at_judgment(ev[k]) for k in ("DIRECT_SUPPORT", "INDIRECT_SUPPORT", "EXPLICIT_OPPOSE", "RISK_OR_AUXILIARY"))
    if no_jt:   # 판단 시각이 없으면 vcore 는 직접 관계를 '시점 미검증'으로 둠 — 관계 자체는 집계(상태는 HOLD 로)
        d = ev["DIRECT_SUPPORT"] + [e for e in ev["INDIRECT_SUPPORT"] if False]
    S = set()
    if variant == "B0":
        return ["SUPPORTED"]
    if variant == "B1":
        sup, o = len(ev["DIRECT_SUPPORT"]) + len(ev["INDIRECT_SUPPORT"]), len(ev["EXPLICIT_OPPOSE"])
        if o:
            S.add("CONTRARY_EVIDENCE")
        S.add("SUPPORTED" if sup > o else ("PARTIAL" if sup else "NO_SUPPORT"))
        return sorted(S)
    if variant == "B3":
        if not crit:
            return ["KNOWLEDGE_MISSING"]
        return [{"MET": "SUPPORTED", "NOT_MET": "CONTRARY_EVIDENCE"}.get(cs, "PARTIAL")]
    if variant == "B7":
        m = {"SUPPORT_FOUND": "SUPPORTED", "CONFLICT_FOUND": "CONTRARY_EVIDENCE", "PATIENT_EVIDENCE_INSUFFICIENT": "PARTIAL",
             "KNOWLEDGE_MISSING": "KNOWLEDGE_MISSING", "TIME_UNVERIFIED": "TIME_UNVERIFIABLE", "CRITERIA_EVAL_FAILED": "SYSTEM_ERROR"}
        S = {m[f] for f in flags if f in m}
        if any(c["status"] == "MISMATCH" for c in cited):
            S.add("CITED_CONFLICT")
        return sorted(S or {"HOLD"})
    # ---- JV ----
    # 82회차 수정: NOT_RUN(기준 지식 묶음 없음·판단 연결 실패)은 계산 오류가 아님
    if led["criteria_run"].get("status") not in (None, "OK", "NO_CRITERIA_KNOWLEDGE", "SKIPPED", "NOT_RUN") or "CRITERIA_EVAL_FAILED" in flags:
        S.add("SYSTEM_ERROR")
    if no_jt:
        S.add("TIME_UNVERIFIABLE")
    if not j.get("stated_reasons"):
        S.add("NO_CITED_REASON")
    if any(c["status"] == "MISMATCH" for c in cited) or any(c.get("record_comparison") == "MISMATCH" for c in cited):
        S.add("CITED_CONFLICT")
    has_kb = not ev["KNOWLEDGE_MISSING"] and "KNOWLEDGE_MISSING" not in flags and "JUDGMENT_LINK_FAILED" not in flags
    if not crit and not has_kb:
        S.add("KNOWLEDGE_MISSING")
    ls = lstates if lstates is not None else leaf_states(led)
    crit_leaf_T = {k for k, v in ls.items() if v == "T"} if crit else set()
    crit_names = set(mds.leaf_names(mds.build_tree(pk, "criteria")[0])) if crit else set()
    partial_crit = bool(crit_leaf_T & crit_names)
    if st in ("RULED_OUT", "WITHDRAWN"):
        if d or cs == "MET":
            S.add("CONTRARY_EVIDENCE")
        if refuted and not (d or cs == "MET"):
            S.add("SUPPORTED")
        elif crit and pk.get("refuting"):
            S.add("PARTIAL")       # 기준 불충족 ≠ 배제: 기각 조합 미충족
        elif crit:
            S.add("KNOWLEDGE_MISSING")   # 출처 있는 기각 조합 없음 → 배제 충분성 판정 불가
            S.add("HOLD")
        else:
            S.add("HOLD")
    else:
        if opp or refuted:
            S.add("CONTRARY_EVIDENCE")
        if st == "CONFIRMED":
            if cs == "MET" and not refuted:
                S.add("SUPPORTED")
            elif not crit:
                S.add("HOLD")
                S.add("KNOWLEDGE_MISSING")
            elif d or partial_crit or ind or risk:
                S.add("PARTIAL")
            else:
                S.add("NO_SUPPORT")
        else:   # SUSPECTED·WORKING·UNSPECIFIED
            if d or partial_crit or cs == "MET":
                S.add("SUPPORTED")
            elif ind or risk:
                S.add("PARTIAL")
            elif not has_kb and not crit:
                S.add("HOLD")
            else:
                S.add("NO_SUPPORT")
    if no_jt and "SUPPORTED" in S:   # 시점 미검증이면 '당시 뒷받침' 확정 안 함
        S.discard("SUPPORTED")
        S.add("HOLD")
    return sorted(S)


# ---------------- 부족 원인 ----------------
def reasons_of(led, states, lstates, alt_support_concepts=None):
    j = led["A_judgment"]
    ev = _ev(led)
    pk, crit = _pack_of(led)
    out = []
    for c in led["B_cited_reason_check"]:
        s = c["status"]
        code_ = CITE_PROBLEM.get(s)
        if s == "UNCONFIRMED_AT_TIME" and "대기" in (c.get("why") or ""):
            code_ = "D1"
        if s == "UNCONFIRMED_AT_TIME" and ("확인 가능했는지 불명" in (c.get("why") or "") or "판단 이후" in (c.get("why") or "")):
            code_ = "D11"
        # 82회차 수정: vcore factcheck 는 '확인 가능 시각 없음'을 '대기'보다 먼저 판정 — 대기 검사(결과 시각이 원래 없음)는 D1(검사 대기)
        if s == "UNCONFIRMED_AT_TIME" and any(o.get("test_status") in ("PENDING", "NOT_DONE") for o in (c.get("time_unknown") or []) + (c.get("matched_observations") or [])):
            code_ = "D1"
            c = dict(c, why="인용 검사 결과 대기·미시행 — 결과 없음(음성 아님)")
        if code_:
            out.append({"code": code_, "what": c.get("raw"), "why": c.get("why"), "source": "기록 대조(vcore factcheck)"})
    d = _at_judgment(ev["DIRECT_SUPPORT"])
    ind = _at_judgment(ev["INDIRECT_SUPPORT"]) + _at_judgment(ev["RISK_OR_AUXILIARY"])
    if not d and ind:
        out.append({"code": "D3", "what": [e["name"] for e in ind], "why": "지지가 상·하위 개념·위험인자·검사 관계뿐(직접 표현형 관계 없음)", "source": "B19 지식 관계"})
    if crit:
        ce = crit.get("criteria_eval") or {}
        if crit.get("state") == "UNDETERMINED":
            # v0.2(3-2 수정): 개수상 최소 경로 교집합을 '필수'로 부르지 않음 — 공통 criterion_roles(의미론·전체 경로) 사용
            from vcore import criteria_logic as CL
            ro = CL.criterion_roles(ce) or {}
            sat = ce.get("sat_paths") or []
            out.append({"code": "D4", "what": sorted({k for p in sat for k in p}),
                        "necessary": ro.get("necessary_all", []), "necessary_exact": ro.get("exact"),
                        "min_path_common_not_necessary": ro.get("necessary_min_only", []),
                        "alternative_path": sorted(ro.get("path_specific", {})), "substitutes": ro.get("substitutes", {}),
                        "helpful_aux": ro.get("helpful_aux", []), "sat_paths": sat,
                        "why": "진단 기준 충족 경로의 미확인 조건" + ("" if ro.get("exact") else " — 경로 탐색 불완전·근사: 필수 조건을 정확히 계산했다고 주장하지 않음"),
                        "source": (crit.get("definition_source") or {}).get("id")})
    st = j["stage"]
    if st == "CONFIRMED" and (not crit or crit.get("state") != "MET"):
        out.append({"code": "D5", "what": "확정 단계", "why": "확정 단계인데 출처 기준 충족이 확인되지 않음", "source": (crit or {}).get("definition_source", {}).get("id") if crit else None})
    if st in ("RULED_OUT", "WITHDRAWN") and not (crit or {}).get("refuted"):
        out.append({"code": "D5", "what": "배제 단계", "why": "배제 단계인데 출처 기각 조합 충족 없음(기준 불충족 ≠ 배제)", "source": None})
    objective = [e for e in d + ind if e.get("obs_type") in ("lab", "test")]
    crit_T = {k for k, v in (lstates or {}).items() if v == "T"}
    if not objective and not crit_T and "SUPPORTED" not in states:
        out.append({"code": "D6", "what": None, "why": "검사·영상 등 객관적 근거 없음", "source": None})
    oids = [o["oid"] for c in led["B_cited_reason_check"] for o in c.get("matched_observations") or []]
    if len(oids) != len(set(oids)):
        out.append({"code": "D7", "what": sorted({x for x in oids if oids.count(x) > 1}), "why": "여러 인용이 같은 관측 하나를 가리킴(독립 근거 아님)", "source": "기록 대조"})
    if alt_support_concepts:
        sh = [e["name"] for e in d + ind if e.get("concept") in alt_support_concepts]
        if sh:
            out.append({"code": "D8", "what": sh, "why": "같은 소견이 대안 질환도 지지(B19 지식 관계)", "source": "B19 지식 관계"})
    opp = _at_judgment(ev["EXPLICIT_OPPOSE"])
    if opp or (crit or {}).get("refuted"):
        out.append({"code": "D9", "what": [e["name"] for e in opp] + (["기각 조합 충족"] if (crit or {}).get("refuted") and st not in ("RULED_OUT", "WITHDRAWN") else []),
                    "why": "판단과 상충하는 관측", "source": "B19 지식(없음 관계)·BASE-10B 기각 조합"})
    if "KNOWLEDGE_MISSING" in states or (ev["RELATION_UNCONFIRMED"] and not d and not ind and not crit_T):
        out.append({"code": "D10", "what": [e["name"] for e in ev["RELATION_UNCONFIRMED"]], "why": "관계 미확인(반대 근거 아님) 또는 지식 없음", "source": "B19 지식"})
    if j.get("at") is None:
        out.append({"code": "D11", "what": "판단 시각 없음", "why": "판단 시각이 없어 당시 이용 가능 정보를 확정할 수 없음", "source": None})
    # 같은 코드 중복 제거(첫 항목 유지)
    seen, res = set(), []
    for r in out:
        k = (r["code"], str(r.get("what")))
        if k not in seen:
            seen.add(k)
            res.append(r)
    return res


# ---------------- 대안·동반 질환 ----------------
EN = {"MM:COPD": "copd", "MM:COPD_EXACERBATION": "copd exacerbation", "MM:HEART_FAILURE": "heart failure", "MM:IRON_DEFICIENCY": "iron deficiency",
      "MM:IRON_DEFICIENCY_ANEMIA": "iron deficiency anemia", "MM:LUNG_CANCER": "lung carcinoma", "MM:MYOCARDIAL_INFARCTION": "acute myocardial infarction",
      "MM:PE": "pulmonary embolism", "MM:PNEUMONIA": "pneumonia", "MM:T2D": "type 2 diabetes mellitus"}   # 82회차 수정: 한국어 첫 라벨은 vcore 판단 연결 실패(NOT_RUN)


def _alt_case(case, dz):
    c = copy.deepcopy(case)
    c["judgment"] = {"disease_cid": None, "disease_text": EN.get(dz, dz), "stage": "SUSPECTED", "at": case["judgment"].get("at"), "reasons": []}
    return c


def alternatives(case, led, states, mode="SCAN"):
    """E0 LIST: 판단 질환 지식 묶음의 감별 목록(when_any 소견이 환자에게 있을 때) + 동반 목록(coexistence)
       E2 SCAN: E0 + 모든 지식 묶음에 같은 관측을 넣어 각 질환의 독립 지지·기준 상태를 계산(전체 관측 사용 — 미설명 소견만 쓰지 않음)
       후보 정보: 공유 근거 · 후보 특이 근거 · 현재 질환 특이 근거 · 상충 · 역할(대체/동반 검토)."""
    pk, crit = _pack_of(led)
    cur = pk["disease"] if pk else None
    # v0.2: 원 입력이 아니라 검증된 공통 입력(led V_validated.usable) — 판단 이후·가족·불확실·제외·대기 관측이 감별 목록 조건을 켜지 않음
    pos_codes = {o.get("b09_code") for o in led["V_validated"]["usable"] if o.get("polarity") in (None, "PRESENT") and o.get("b09_code")}
    cand = {}
    if pk:
        for dd in pk.get("differential") or []:
            if not dd.get("when_any") or pos_codes & set(dd["when_any"]):
                cand[dd["candidate"]] = {"from": "LIST_DIFFERENTIAL", "why_ko": dd.get("why_ko"), "source": dd.get("source")}
        for cx in pk.get("coexistence") or []:
            cand.setdefault(cx["with"], {"from": "LIST_COEXISTENCE", "why_ko": cx.get("note_ko"), "source": cx.get("source")})
    if mode == "SCAN":
        for dz in packs():
            if dz != cur and dz not in cand:
                cand[dz] = {"from": "SCAN", "why_ko": None, "source": None}
    ev_cur = _ev(led)
    cur_items = _at_judgment(ev_cur["DIRECT_SUPPORT"]) + _at_judgment(ev_cur["INDIRECT_SUPPORT"])
    cur_sup = {e["concept"] for e in cur_items}
    nm = {e["concept"]: e.get("name") for e in cur_items}
    out, alt_sup_all = [], set()
    cur_ok = "SUPPORTED" in states and not ({"CONTRARY_EVIDENCE", "CITED_CONFLICT"} & set(states))
    for dz, meta in cand.items():
        if dz not in packs():
            out.append({"disease": dz, "role": "LISTED_NOT_SUPPORTED_BY_ENGINE", "from": meta["from"], "why": meta["why_ko"], "source": meta["source"],
                        "independent_support": [], "criteria_state": None})
            continue
        L2 = core.verify(_alt_case(case, dz), obs=led["E_trace"]["observations"])   # v0.2: 같은 관측 장부 재사용(원 입력 재해석 안 함)
        e2 = _ev(L2)
        sup2 = _at_judgment(e2["DIRECT_SUPPORT"]) + _at_judgment(e2["INDIRECT_SUPPORT"])
        c2 = (L2.get("criteria") or [{}])[0]
        ls2 = leaf_states(L2)
        crit_T2 = sorted(k for k, v in ls2.items() if v == "T")
        has_own = bool(_at_judgment(e2["DIRECT_SUPPORT"])) or c2.get("state") == "MET" or bool(crit_T2)
        if meta["from"] == "SCAN" and not has_own:
            continue   # 전체 탐색 후보는 독립 지지가 있을 때만(근거 없는 후보 억제)
        s2 = {e["concept"] for e in sup2}
        nm.update({e["concept"]: e.get("name") for e in sup2})
        alt_sup_all |= s2
        role = ("COMORBIDITY_REVIEW" if (cur_ok and has_own) else ("ALTERNATIVE" if has_own else "DIFFERENTIAL_TO_CONSIDER"))
        if meta["from"] == "LIST_COEXISTENCE" and not has_own:
            role = "COEXISTENCE_POSSIBLE_UNSUPPORTED"
        out.append({"disease": dz, "label": packs()[dz].get("label_ko"), "role": role, "from": meta["from"], "why": meta["why_ko"], "source": meta["source"],
                    "criteria_state": c2.get("state"), "criteria_true_leaves": crit_T2, "independent_support": sorted(e["name"] for e in _at_judgment(e2["DIRECT_SUPPORT"])),
                    "shared_with_current": sorted(nm.get(x) or x for x in s2 & cur_sup), "candidate_specific": sorted(nm.get(x) or x for x in s2 - cur_sup),
                    "current_specific": sorted(nm.get(x) or x for x in cur_sup - s2),
                    "contrary_for_candidate": sorted(e["name"] for e in _at_judgment(e2["EXPLICIT_OPPOSE"]))})
    return out, alt_sup_all


# ---------------- 질문·기록 확인·검사 ----------------
def _cand_out(c):
    return {"key": c["cid_key"], "label": c.get("label"), "leaf": c.get("leaf"), "method": c.get("method"), "how": c.get("how"), "roles": c.get("roles"),
            "reason": qvalue.explain(c), "by_answer": {a: (r or {}).get("criteria_state") for a, r in ((c.get("simulation") or {}).get("by_answer") or {}).items()},
            "source": c.get("source_ref"), "tied_with": c.get("tied_with")}


def questions_and_tests(case, led, states, lstates, test_mode="G1"):
    pk, crit = _pack_of(led)
    st_ = led["A_judgment"]["stage"]
    cs_, ref_ = (crit or {}).get("state"), bool((crit or {}).get("refuted"))
    # 82회차 수정: 인용 오류(CITED_CONFLICT)는 검사 필요성과 무관 — 기준이 이미 결정됐으면 검사·질문 불필요(인용 문제는 기록 확인·설명으로)
    clean = not ({"CONTRARY_EVIDENCE", "HOLD", "TIME_UNVERIFIABLE"} & set(states))
    # 검증 목표 달성 = 질문·검사 불필요: 의심·확정 단계에서 출처 기준 충족, 배제 단계에서 기각 조합 충족(상충 없음)
    no_need = clean and ((st_ in ("SUSPECTED", "WORKING", "UNSPECIFIED", "CONFIRMED") and cs_ == "MET" and not ref_)
                         or (st_ in ("RULED_OUT", "WITHDRAWN") and ref_ and "SUPPORTED" in states))
    sel = qvalue.select(case, led) if crit else {"ranked": []}
    qs, recs, tests_v = [], [], []
    for c in sel["ranked"]:
        o = _cand_out(c)
        if c.get("method") == "PATIENT_QUESTION":
            qs.append(o)
        elif c.get("method") in ("RECORD_CHECK", "RESULT_CHECK"):
            recs.append(o)
        elif c.get("method") == "TEST_ORDER":
            tests_v.append(o)
    from vcore import record as REC   # 85회차(4-4): 정식 검사 상태 — 결과 대기와 주문·시행 대기를 구분
    pending = [o for o in led["V_validated"]["pending"] if REC.canonical_test_state(o) in REC.TS_RESULT_AWAITED]
    ordered = [o for o in led["V_validated"]["pending"] if REC.canonical_test_state(o) in REC.TS_ORDER_UNVERIFIED]
    for o in ordered:
        recs.insert(0, {"key": f"ORDERED:{o.get('b09_test') or o.get('b09_code') or o.get('name')}", "label": o.get("name"), "method": "RECORD_CHECK",
                        "how": "주문 검사의 시행 여부 확인(기록) — 결과 대기로 단정하지 않음", "reason": f"검사 상태 {REC.canonical_test_state(o)} — 실제 시행 여부 미확인", "source": None})
    for o in pending:
        recs.insert(0, {"key": f"PENDING:{o.get('b09_test') or o.get('b09_code') or o.get('name')}", "label": o.get("name"), "method": "RESULT_CHECK",
                        "how": "대기 중 검사 결과 확인(새 검사 아님)", "reason": "이미 시행된 검사의 결과 대기 — 결과 확인 후 재평가", "source": None})
    tests = []
    if pk:
        known = lstates or {}
        for it in pk.get("info_items") or []:
            if it.get("purpose") not in ("CRITERIA",):
                continue
            res = [x for x in it.get("resolves") or []]
            unk = [x for x in res if known.get(x, "U") in ("U", "C")]
            if test_mode == "G1" and res and not unk:
                continue   # 이미 결정된 조건만 푸는 검사 = 불필요
            req = it.get("requires_true") or []
            req_state = {x: known.get(x, "U") for x in req}
            if test_mode == "G1" and any(v == "F" for v in req_state.values()):
                continue   # 적용 조건 불충족
            appl = "충족" if all(v == "T" for v in req_state.values()) else ("조건 없음" if not req else "적용 조건 미확인 — 판단 보류")
            if it.get("requires_uncertain") and test_mode == "G1" and any(known.get(x, "U") not in ("U", "C") for x in it["requires_uncertain"]):
                continue
            meaning = {}
            ce = (crit or {}).get("criteria_eval") or {}
            for x in unk:
                oc = (ce.get("outcomes") or {}).get(x) or {}
                meaning[x] = {v: (oc.get(v) or {}).get("state") for v in "TF"} if oc else None
            in_ref = set()
            if pk.get("refuting"):
                in_ref = set(mds.leaf_names(mds.build_tree(pk, "refuting")[0]))
            limits = []
            for x in unk:
                if x not in in_ref:
                    limits.append(f"{x}: 음성·불충족이어도 그것만으로 배제 근거 아님(출처 기각 조합에 없음)")
                for v in "TF":
                    if meaning.get(x) and meaning[x].get(v) == "UNDETERMINED":
                        limits.append(f"{x}={v}: 단독으로 기준을 결정하지 못함")
            pend = any((o.get("b09_test") or o.get("b09_code")) and any(str(o.get("b09_test") or o.get("b09_code")) in str(r) for r in res) for o in pending)
            tests.append({"id": it["id"], "name": it.get("item_ko"), "resolves": res, "unresolved": unk, "applicability": appl, "requires_state": req_state,
                          "expected_by_result": meaning, "limits": limits, "burden": "출처 지식에 부담·위험 정보 없음(미기재)", "source": it.get("source"),
                          "status": "RESULT_PENDING" if pend else "NEW_TEST_REVIEW"})
    if no_need:
        qs, tests = [], []   # 정상 판단: 불필요한 질문·검사 없이 종료(기록 확인은 유지)
    return qs, recs, tests, tests_v


def urgent_items(led, lstates):
    pk, _ = _pack_of(led)
    out = []
    if not pk:
        return out
    for key in ("severity", "safety"):
        for s in pk.get(key) or []:
            lits = s.get("all_of") or []
            if lits and all(lstates.get(x) == "T" or _code_present(led, x) for x in lits):
                out.append({"id": s["id"], "label": s.get("label_ko"), "kind": key, "action": "질문보다 우선 — 의료진 즉시 검토", "source": s.get("source")})
    return out


def _code_present(led, code):
    return any(o.get("b09_code") == code and o.get("polarity") in (None, "PRESENT") for o in led["V_validated"]["usable"])   # v0.2: 검증된 공통 입력


# ---------------- 설명 ----------------
def explain(out):
    S = out["states"]
    return {
        "A_verdict": [STATES[s] for s in S],
        "B_cited_facts": [f"{c['raw']}: {c['status']} — {c['why']}" for c in out["cited_fact_checks"]],
        "C_evidence": {"지지": [e["name"] for e in out["support"]], "상충": [e["name"] for e in out["oppose"]]},
        "D_missing": [f"{r['code']} {REASONS[r['code']]}: {r.get('what')}" for r in out["reasons"]],
        "E_alternatives": [f"{a.get('label') or a['disease']} ({a['role']})" for a in out["alternatives"]],
        "F_questions": [f"{q['label']}: {q['reason']}" for q in out["questions"]],
        "G_remaining": [l for t in out["tests"] for l in t["limits"]],
        "H_tests": [f"{t['name']}: {t['unresolved']} 해결 · 적용 {t['applicability']}" for t in out["tests"]],
        "I_test_meaning": {t["id"]: t["expected_by_result"] for t in out["tests"]},
        "J_cannot_judge": [STATES[s] for s in S if s in ("TIME_UNVERIFIABLE", "KNOWLEDGE_MISSING", "HOLD", "SYSTEM_ERROR")],
    }


def _postprocess_cited(case, led):
    """82회차 수정: 인용 값이 판단 시점 기록과 다르지만 '판단 이후 확인된 같은 관측 값'과 일치하면 MISMATCH 가 아니라
    LATER_VALUE_MATCH(기록 시점 확인 필요, D11) — 판단 이후 정보로 당시 판단을 틀렸다고 하지 않는다. vcore 원 판정은 vcore_status 로 보존."""
    rs = (case.get("judgment") or {}).get("reasons") or []
    out = []
    for i, c in enumerate(led["B_cited_reason_check"]):
        c = dict(c)
        r = rs[i] if i < len(rs) else {}
        v = r.get("value") if isinstance(r, dict) else None
        if c["status"] == "MISMATCH" and v is not None and any(o.get("value") == v and (r.get("unit") in (None, o.get("unit"))) for o in c.get("later_info") or []):
            c["vcore_status"], c["status"] = c["status"], "LATER_VALUE_MATCH"
            c["why"] = f"인용 값 {v} 은 판단 시점 기록과 다르나 판단 이후 확인된 같은 검사 값과 일치 — 기록 시점 확인 필요(당시 오류로 판정 안 함)"
        out.append(c)
    led = dict(led)
    led["B_cited_reason_check"] = out
    return led


# ---------------- 진입점 ----------------
def run(case, variant="JV", alt_mode="SCAN", test_mode="G1", light=False):
    """light=True: 상태·사실 대조·부족 원인만(대안·질문·검사 생략 — 대규모 실제 자료 통제 평가용 속도)."""
    led = core.verify(case)
    if variant == "JV":
        led = _postprocess_cited(case, led)
    ls = leaf_states(led)
    S = states_of(led, variant, ls)
    full = variant == "JV" and not light
    alts, alt_sup = alternatives(case, led, S, alt_mode) if full else ([], set())
    R = reasons_of(led, S, ls, alt_sup) if variant == "JV" else []
    qs, recs, tests, tests_v = questions_and_tests(case, led, S, ls, test_mode) if full else ([], [], [], [])
    ev = _ev(led)
    pk, crit = _pack_of(led)
    out = {
        "version": VERSION, "variant": variant,
        "judgment": {k: led["A_judgment"].get(k) for k in ("disease_text", "disease_cid", "stage", "at", "reasons_status")},
        "cited_fact_checks": [{"raw": c.get("raw"), "status": c["status"], "record_comparison": c.get("record_comparison"), "why": c.get("why")} for c in led["B_cited_reason_check"]],
        "support": _at_judgment(ev["DIRECT_SUPPORT"]), "oppose": _at_judgment(ev["EXPLICIT_OPPOSE"]),
        "indirect_and_risk": _at_judgment(ev["INDIRECT_SUPPORT"]) + _at_judgment(ev["RISK_OR_AUXILIARY"]),
        "states": S, "sufficiency": {"criteria_state": (crit or {}).get("state"), "refuted": (crit or {}).get("refuted"), "leaf_states": ls},
        "reasons": R,
        "missing_conditions": next((r for r in R if r["code"] == "D4"), None),
        "knowledge_gaps": [r for r in R if r["code"] == "D10"],
        "alternatives": [a for a in alts if a["role"] in ("ALTERNATIVE", "DIFFERENTIAL_TO_CONSIDER", "LISTED_NOT_SUPPORTED_BY_ENGINE")],
        "comorbidity": [a for a in alts if a["role"] in ("COMORBIDITY_REVIEW", "COEXISTENCE_POSSIBLE_UNSUPPORTED")],
        "shared_evidence": {a["disease"]: a.get("shared_with_current") for a in alts},
        "differential_evidence": {a["disease"]: {"candidate": a.get("candidate_specific"), "current": a.get("current_specific")} for a in alts},
        "questions": qs, "record_checks": recs, "tests": tests, "test_candidates_from_value": tests_v,
        "urgent": urgent_items(led, ls),
        "sources": {"criteria": (crit or {}).get("definition_source"), "knowledge": "B19 지식 관계(vcore evidence) · BASE-10B 지식 묶음"},
        "limits": ["확률·민감도·비용을 쓰지 않음(출처 없음)", "임상 전문가 검증 아님"] + (["판단 시각 없음"] if led["A_judgment"].get("at") is None else []),
        "_ledger": led,
    }
    out["explanation"] = explain(out)
    return out


def update(case, prev, observations, review_at, **kw):
    """실제 응답·검사 결과 반영: 새 검토 시점의 별도 결과 생성(이전 결과 보존). 가상 응답과 섞지 않음(origin=STRUCTURED, 실제)."""
    c2 = copy.deepcopy(case)
    c2["observations"] = list(c2.get("observations") or []) + [dict(o, origin=o.get("origin") or "REAL_FOLLOWUP") for o in observations]
    c2["judgment"] = dict(c2["judgment"], review_at=review_at)
    c2["review_at"] = review_at
    new = run(c2, **kw)
    ch = {"states": {"before": prev["states"], "after": new["states"]},
          "criteria": {"before": prev["sufficiency"]["criteria_state"], "after": new["sufficiency"]["criteria_state"]},
          "leaf_changes": {k: {"before": prev["sufficiency"]["leaf_states"].get(k), "after": v} for k, v in new["sufficiency"]["leaf_states"].items()
                           if prev["sufficiency"]["leaf_states"].get(k) != v},
          "caused_by": [o.get("name") or o.get("b09_test") or o.get("b09_code") for o in observations]}
    return {"previous": prev, "updated": new, "changes": ch}


def cited_only_ledger(case, led):
    """JV v0.2: 의료진 인용 근거와 기록으로 일치(MATCH)한 관측만 남긴 같은 사례의 장부 — '판단의 이유'만으로 단계가 뒷받침되는지 계산용.
    관측은 같은 근거 장부(E_trace)에서 고름(원 입력 재해석 없음). 인용이 없으면 None."""
    cited = led["B_cited_reason_check"]
    if not cited:
        return None, None
    keep = {o["oid"] for c in cited if c["status"] == "MATCH" for o in c.get("matched_observations") or []}
    obs = [o for o in led["E_trace"]["observations"] if o["oid"] in keep]
    L2 = core.verify(case, obs=obs)
    return L2, leaf_states(L2)


# ======================= JV v0.2 통합 진입점 =======================
VERSION2 = "jv-0.2.0-dev"
STATES["RELATED_UNCLEAR"] = "관련 근거는 있으나 판단 단계 충분성 판단이 어려움"
REASONS["D12"] = "인용 근거만으로는 판단 단계가 뒷받침되지 않음(다른 기록 근거로는 뒷받침될 수 있음)"
STATE_ALGO = "V4"     # 판단 상태 = V4(지침 단계 논리 + 실제 기록 구별력) — 비교 결과(docs/VALIDITY_EVAL_R2_TABLES.md)에서 V1·V5·V6 과 같은 정답률, 가장 단순
EXPLAIN_ALGO = "V6"   # 설명용 논증 그래프(공격 종류: 전제·추론·결론) — 상태가 V4 와 다르면 consistency 경고


def run2(case, alt_mode="B19", test_mode="G1", light=False, state_algo=None):
    """JV v0.2: 공통 장부 1개 → A 사실·B 근거 가치·C 단계 충분성(V0–V6) → 부족 이유 → 대안·동반 → 구별 질문·검사 → 설명."""
    from . import differential as DF
    from . import validity as VAL
    led = _postprocess_cited(case, core.verify(case))
    ls = leaf_states(led)
    v0 = states_of(led, "JV", ls)
    cl = cited_only_ledger(case, led)
    A = VAL.assess(led, ls, v0, cited=cl)
    sa = state_algo or STATE_ALGO
    S = A["C"][sa]["states"]
    alts, alt_summ = (DF.compare(case, led, S, A["B_evidence"], alt_mode) if not light else ([], {}))
    alt_concepts = set()
    for a in alts:
        if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW") and a.get("cid"):
            sup, _n = DF._support(a["cid"], led["V_validated"]["usable"])
            alt_concepts |= set(sup)
    R = reasons_of(led, S, ls, alt_concepts)
    R = [r for r in R if r["code"] != "D3"]   # v0.2: D3 = 근거 가치(B) 기반 판정으로 교체(상·하위 관계 여부가 아니라 비특이·구별력)
    if A["D3"]["flag"] and "SUPPORTED" in S or A["D3"]["flag"] and "RELATED_UNCLEAR" in S:
        R.append({"code": "D3", "what": A["D3"]["evidence"], "why": "지지 근거가 비특이 의심 계기·일반 관계뿐 — 기준 조건·실제 기록 구별력(LR+ 하한 ≥ 2) 근거 없음", "source": "지침 compatible·B19 sc_lik"})
    co = A["C"][sa].get("cited_only_states")
    if co and "SUPPORTED" in S and "SUPPORTED" not in co and "NO_CITED_REASON" not in co:
        R.append({"code": "D12", "what": co, "why": "의료진이 인용한(기록과 일치한) 근거만으로는 이 판단 단계가 뒷받침되지 않음", "source": "인용 근거 장부 재평가"})
    if light:
        qs = recs = tests = tests_v = []
        dq, dt = [], []
    else:
        qs, recs, tests, tests_v = questions_and_tests(case, led, S, ls, test_mode)
        dq = DF.distinguishing_items(case, led, S, alts)
        dt = DF.distinguishing_tests(led, alts)
        clean = not ({"CONTRARY_EVIDENCE", "HOLD", "TIME_UNVERIFIABLE", "CITED_CONFLICT"} & set(S))
        if clean and "SUPPORTED" in S and not [a for a in alts if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")] and not [t for t in tests]:
            dq, dt = [], []
    ev = A["B_evidence"]
    pk, crit = _pack_of(led)
    xarg = (A["C"].get(EXPLAIN_ALGO) or {}).get("argument") or {}
    out = {
        "version": VERSION2, "variant": "JV2", "state_algorithm": sa,
        "judgment": {k: led["A_judgment"].get(k) for k in ("disease_text", "disease_cid", "stage", "at", "reasons_status")},
        "cited_fact_checks": [{"raw": c.get("raw"), "status": c["status"], "record_comparison": c.get("record_comparison"), "why": c.get("why")} for c in led["B_cited_reason_check"]],
        "evidence_value": ev,
        "states": S, "states_by_algorithm": {a: A["C"][a]["states"] for a in A["C"]},
        "cited_only_states": co,
        "state_trace": A["C"][sa].get("trace"),
        "argument": {"target": xarg.get("target"), "explain": xarg.get("explain"), "attacks": xarg.get("attacks"),
                     "consistent_with_state": A["C"].get(EXPLAIN_ALGO, {}).get("states") == S,
                     "argument_states": A["C"].get(EXPLAIN_ALGO, {}).get("states")},
        "sufficiency": {"criteria_state": (crit or {}).get("state"), "refuted": (crit or {}).get("refuted"), "leaf_states": ls},
        "reasons": R,
        "missing_conditions": next((r for r in R if r["code"] == "D4"), None),
        "knowledge_gaps": [r for r in R if r["code"] == "D10"],
        "alternatives": [{k: v for k, v in a.items() if k != "_alt_led"} for a in alts if a["role"] in ("A_ALTERNATIVE", "D_KNOWLEDGE_LIMITED")],
        "comorbidity": [{k: v for k, v in a.items() if k != "_alt_led"} for a in alts if a["role"] == "B_COMORBIDITY_REVIEW"],
        "shared_only_count": sum(1 for a in alts if a["role"] == "C_SHARED_ONLY"),
        "alternative_summary": alt_summ,
        "questions": [dict(q, purpose="VERIFY_CURRENT", resolution=DF.resolution_method(q)) for q in qs],
        "distinguishing_questions": [dict(q, purpose="DISTINGUISH_ALTERNATIVE", resolution=DF.resolution_method(q)) for q in dq],
        "record_checks": recs, "tests": [dict(t, purpose="VERIFY_CURRENT") for t in tests], "distinguishing_tests": dt,
        "test_candidates_from_value": tests_v,
        "urgent": urgent_items(led, ls),
        "sources": {"criteria": (crit or {}).get("definition_source"), "knowledge": "B19 지식 관계 · BASE-10B 지식 묶음 · B19 sc_lik(실제 기록 통계) · knowledge/leaf_roles.yaml"},
        "limits": ["확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)", "임상 전문가 검증 아님"]
                  + (["판단 시각 없음"] if led["A_judgment"].get("at") is None else []),
        "_ledger": led, "_alts_full": alts,   # 84회차: 양방향 구별·확인 계획이 같은 대안 장부를 재사용(재계산 안 함)
    }
    if not out["argument"]["consistent_with_state"]:   # 숨기지 않음: 단계 규칙(V4)과 논증 계산(V6) 결과가 다르면 둘 다 표시하고 의료진 검토 표시
        out["limits"].append(f"판단 상태 계산 불일치 — 단계 규칙 {S} vs 논증 {out['argument']['argument_states']}(의료진 검토 필요)")
    out["explanation"] = explain2(out)
    return out


def explain2(out):
    """설명 = 계산 결과에서만 조립(문장 생성 없음). 각 항목은 out 의 필드를 그대로 가리킨다."""
    S = out["states"]
    ev = out["evidence_value"]
    return {
        "A_verdict": [STATES.get(s, s) for s in S],
        "A_trace": out.get("state_trace"),
        "B_cited_facts": [f"{c['raw']}: {c['status']} — {c['why']}" for c in out["cited_fact_checks"]],
        "C_evidence_value": [f"{e['name']}: {e['value_class']}" + (f" (실제 기록 LR+ {e['stat']['lr_pos']} {e['stat']['lr_pos_ci']}, {e['stat']['band_lower']})" if (e.get("stat") or {}).get("lr_pos") else "")
                             + (f" · 지침 역할 {e['guideline_roles']}" if e["guideline_roles"] else "") for e in ev],
        "D_missing": [f"{r['code']} {REASONS.get(r['code'], '')}: {r.get('what')}" for r in out["reasons"]],
        "D_paths": (out.get("missing_conditions") or {}).get("sat_paths"),
        "E_alternatives": [f"{a.get('label') or a['disease']} ({a['role']}) 공유 {a.get('shared')} · 후보 특이 {a.get('candidate_specific')}" for a in out["alternatives"] + out["comorbidity"]],
        "F_questions": [f"[현재 판단 검증] {q['label']}: {q['reason']}" for q in out["questions"]] + [f"[{q['pair'][0]} vs {q['pair'][1]}] {q['item']}: {q['why']}" for q in out["distinguishing_questions"]],
        "G_tests": [f"[현재] {t['name']}: {t['unresolved']} · 적용 {t['applicability']}" for t in out["tests"]] + [f"[구별 {t['distinguish'][1]}] {t['name']}: 적용 {t['applicability']}" for t in out["distinguishing_tests"]],
        "H_argument": [f"{r['argument']} {r['label']} 규칙 {r['rule']} 전제 {r['premises']} 공격 {[(x['kind'], x['why']) for x in r['attacked_by']]}" for r in (out["argument"].get("explain") or [])],
        "I_cannot_judge": [STATES.get(s, s) for s in S if s in ("TIME_UNVERIFIABLE", "KNOWLEDGE_MISSING", "HOLD", "SYSTEM_ERROR", "RELATED_UNCLEAR")],
    }


def update2(case, prev, observations, review_at, **kw):
    """실제 응답·검사 결과 반영(JV v0.2): 새 검토 시점의 별도 결과(이전 결과 보존). 원 사례 입력은 바꾸지 않음(사본)."""
    c2 = copy.deepcopy(case)
    c2["observations"] = list(c2.get("observations") or []) + [dict(o, origin=o.get("origin") or "REAL_FOLLOWUP") for o in observations]
    c2["review_at"] = review_at
    new = run2(c2, **kw)
    ch = _update_changes(prev, new, observations)
    return {"previous": prev, "updated": new, "changes": ch}


def _update_changes(prev, new, observations):
    return {"states": {"before": list(prev["states"]), "after": list(new["states"])},
          "criteria": {"before": prev["sufficiency"]["criteria_state"], "after": new["sufficiency"]["criteria_state"]},
          "leaf_changes": {k: {"before": prev["sufficiency"]["leaf_states"].get(k), "after": v} for k, v in new["sufficiency"]["leaf_states"].items()
                           if prev["sufficiency"]["leaf_states"].get(k) != v},
          "alternatives_before": [a["disease"] for a in prev["alternatives"] + prev["comorbidity"]],
          "alternatives_after": [a["disease"] for a in new["alternatives"] + new["comorbidity"]],
          "caused_by": [o.get("name") or o.get("b09_test") or o.get("b09_code") for o in observations]}


# ---------------- 85회차: 단일 실행 경로(연구 평가·제품 서버 공용) ----------------
def verify_full(case, policy="T2", new_observations=None, review_at=None, *, reuse_updated_run=False, **kw):
    """의료진 판단 + 환자 기록 → run2(사실·근거·단계·이유·대안) → bidir(양방향 구별) → acquire(질문·검사) → 4축 → 설명 주장 → 주장 검사 → 계약 검사.
    new_observations 가 있으면 실제 응답·검사 결과 반영(update2 — 이전 결과 보존) 후 같은 경로를 다시 실행하고 바뀐 이유를 함께 돌려준다.
    policy: T2(현재 판단 문제만) · T3(+대안·동반 구별). 평가 도구·제품 서버는 이 함수 하나만 호출한다.
    재사용 경로는 일시적 작업 실패 등 예외 발생 시 기존 경로와 동일한 실패를 보장하지 않는다."""
    from . import acquire as AQ, bidir as B, contract85 as CT, explain85 as X

    def once(c):
        o = run2(c, **kw)
        led = o["_ledger"]
        has = bool(((led.get("criteria") or [{}])[0]).get("disease"))
        alts = [a for a in o.get("_alts_full") or [] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
        an = B.analyze(c, led, alts) if has else {"status": "NO_CURRENT_PACK", "items": []}
        pl = AQ.plan(c, o, policy, an=an if policy == "T3" else None)
        ax = X.axes(o, an)
        C = X.claims(o, an, pl)
        return {"case": c, "run": o, "analysis": an, "plan": pl, "axes": ax, "claims": C, "claim_errors": X.check_claims(C, o, an, pl),
                "contract_violations": CT.check_all(c, o, pl, an), "explanation_text": X.render(C), "policy": policy}
    first = once(case)
    if not new_observations:
        return first
    reuse = reuse_updated_run and isinstance(new_observations, (list, tuple))
    if not reuse:
        u = update2(case, first["run"], new_observations, review_at, **kw)
    c2 = copy.deepcopy(case)
    c2["observations"] = list(c2.get("observations") or []) + [dict(o, origin=o.get("origin") or "REAL_FOLLOWUP") for o in new_observations]
    c2["review_at"] = review_at
    second = once(c2)
    if reuse:
        ch = _update_changes(first["run"], second["run"], new_observations)
    else:
        ch = dict(u["changes"])
    ch["axes"] = {k: {"before": first["axes"][k].get("status") or first["axes"][k].get("verdict"), "after": second["axes"][k].get("status") or second["axes"][k].get("verdict")}
                  for k in ("FACT", "SUPPORT", "STAGE")}
    ch["tests_before"] = [(t["key"], t["test_status"]) for t in first["plan"]["tests"]]
    ch["tests_after"] = [(t["key"], t["test_status"]) for t in second["plan"]["tests"]]
    ch["why"] = [f"{k}: {v['before']} → {v['after']}" for k, v in ch["leaf_changes"].items()] or ["기준 조건 변화 없음"]
    return dict(second, previous=first, changes=ch)


def public_view(r):
    """verify_full 결과 → 외부(제품 API·보고서) 표시용(내부 장부·대안 장부 제외, 효과 표는 요약)."""
    def strip(x):
        o = {k: v for k, v in x["run"].items() if not k.startswith("_")}
        an = {"status": x["analysis"].get("status"), "current": x["analysis"].get("current"), "alternatives": x["analysis"].get("alternatives"),
              "items": [{"key": it["key"], "status": it["status"], "answers": [str(a) for a in it["answers"]],
                         "pairs": [{"alt": pr["alt"], "role": pr["role"], "D1": pr["D1"], "D2": pr["D2"]} for pr in it["pairs"]]}
                        for it in x["analysis"].get("items") or []]}
        return {"policy": x["policy"], "run": o, "analysis": an, "plan": x["plan"], "axes": x["axes"], "claims": x["claims"],
                "claim_errors": x["claim_errors"], "contract_violations": x["contract_violations"], "explanation_text": x["explanation_text"]}
    out = strip(r)
    if r.get("previous"):
        out["previous"] = strip(r["previous"])
        out["changes"] = r["changes"]
    return out

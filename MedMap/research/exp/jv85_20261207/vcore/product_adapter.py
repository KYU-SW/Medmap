"""제품 판단 검토 요청(cdss-integration api_cdss.ReviewBody, POST /v1/integration/cdss/review) → 검증 코어 case 변환.
제품 파일은 수정하지 않는다(이 모듈은 같은 JSON 형식을 읽기만). 대응표는 기존 criteria_b09_bridge 의 PACK_EN·OBS_EN·LAB_EN 재사용.

제품 계약에 없는 것(코어에서 '미기재'로 처리): 판단 단계(의심·확정) · 판단 이유 · 관측 원문.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import ENG  # noqa: F401
from . import kbx
from .judgment import link_text

HIST_CODES = {"MM:HX_VTE", "MM:HX_COPD_DIAGNOSED", "MM:HX_LOWER_LIMB_FRACTURE"}


@lru_cache(maxsize=None)
def _lab_group_by_short(short):
    import criteria_b09_bridge as CB
    import labs_b19 as LB
    rx = CB.LAB_EN.get(short)
    if not rx:
        return None
    g, _fl, names = LB.groups()
    hits = sorted({g.get(lid, lid) for lid, nm in names.items() if re.search(rx, (nm or "").lower())})
    return hits[0] if hits else None


@lru_cache(maxsize=None)
def _obs_cid(code):
    import criteria_b09_bridge as CB
    for en in CB.OBS_EN.get(code, ()):
        cid, st, _ = link_text(en, kinds=("finding", "disease"))
        if cid:
            return cid
    return None


class TargetHypothesisError(ValueError):
    def __init__(self, msg, wds):
        super().__init__(msg)
        self.hypotheses = [{"id": x.get("id"), "label": x.get("label"), "entered_at": x.get("entered_at")} for x in wds]


def _wd_current(wds):
    """SET/REVISE/WITHDRAW 이력 → 현재 유효 판단(마지막 비철회, supersedes 반영)."""
    live = {}
    for w in wds:
        if w.get("action") == "WITHDRAW":
            live.pop(w.get("supersedes") or w.get("id"), None)
            continue
        if w.get("supersedes"):
            live.pop(w["supersedes"], None)
        live[w.get("id") or w["label"]] = w
    return list(live.values())


def to_case(body: dict) -> dict:
    import criteria_b09_bridge as CB
    wds = _wd_current(body.get("working_diagnoses") or [])
    ver = body.get("verification") or {}
    # v0.3: 검토 대상 가설을 명시적으로 선택(여러 개면 target_hypothesis_id 필수 — 마지막 것을 임의로 고르지 않음)
    tid = ver.get("target_hypothesis_id")
    if tid:
        w = next((x for x in wds if (x.get("id") or x["label"]) == tid), None)
        if w is None:
            raise TargetHypothesisError(f"target_hypothesis_id {tid} 가 현재 유효한 가설에 없음", wds)
    elif len(wds) > 1:
        raise TargetHypothesisError("현재 유효한 가설이 여러 개 — verification.target_hypothesis_id 필요", wds)
    else:
        w = wds[0] if wds else None   # v0.2 확장 계약(선택): {"stage": SUSPECTED|WORKING|CONFIRMED|RULED_OUT, "reasons": [{"text", "value"?, "unit"?, "b09_test"?, "observed_at"?}]}
    judgment = {"jid": (w or {}).get("id") or "WD", "disease_text": (w or {}).get("label"), "stage": ver.get("stage") or "UNSPECIFIED",
                "at": (w or {}).get("entered_at") or body.get("as_of"), "raw": (w or {}).get("label"), "reasons": ver.get("reasons") or None}
    if w:
        en = CB.PACK_EN.get(w["label"]) or [w["label"]]
        for t in en:
            cid, st, _ = link_text(t, kinds=("disease",))
            if cid:
                judgment["disease_cid"] = cid
                break
    obs = []
    for i, o in enumerate(body.get("observations") or []):
        cid = _obs_cid(o["code"])
        obs.append({"oid": f"P{i:03d}", "cid": cid, "name": kbx.name(cid) if cid else o["code"], "obs_type": "disease" if (cid and kbx.kind(cid) == "disease") else "symptom_finding",
                    "polarity": o.get("status", "PRESENT"), "value": o.get("value"), "observed_at": o.get("at"), "available_at": o.get("available_at") or o.get("at"),
                    "available_at_basis": None if o.get("available_at") else "PRODUCT_OBS_CONTRACT(제품·BASE-10B 계약: Obs.available_at 없으면 at = 기록 시각)",
                    "b09_code": o["code"],
                    "subject": "PATIENT" if not o.get("patient_id") or o.get("patient_id") == body.get("patient_id") else "OTHER",
                    "temporality": "PAST" if o["code"] in HIST_CODES else "CURRENT", "origin": "STRUCTURED",
                    "source": {"record_id": "product.observations", "span": None, "text": o["code"]},
                    "excluded": None if (cid or o["code"].startswith("OBS:")) else "PRODUCT_CODE_UNMAPPED(제품 관찰 코드 → 의료 개념 대응 없음)"})
    for i, lb in enumerate(body.get("labs") or []):
        lg = _lab_group_by_short(lb["test"])
        val = lb.get("value")
        obs.append({"oid": f"L{i:03d}", "cid": lg, "name": lb["test"], "obs_type": "lab", "lab_group": lg, "b09_test": lb["test"], "specimen_id": lb.get("specimen_id"), "value": val if isinstance(val, (int, float)) else None,
                    "unit": lb.get("unit"), "ref": lb.get("ref"), "test_status": "RESULTED" if val is not None else "PENDING",
                    "observed_at": lb.get("collected_at"), "available_at": lb.get("available_at"),   # v0.3: 채취 시각으로 대체하지 않음(없으면 확인 시점 불명)
                    "subject": "PATIENT" if not lb.get("patient_id") or lb.get("patient_id") == body.get("patient_id") else "OTHER",
                    "origin": "STRUCTURED", "source": {"record_id": "product.labs", "span": None, "text": lb["test"]},
                    "excluded": None})   # v0.2: 검사 그룹 대응이 없어도 BASE-10B 약어(b09_test)로 기준 평가에 전달 가능
    for i, k in enumerate(body.get("known_conditions") or []):
        cid = k.get("concept")
        if not cid and k.get("label"):
            en = CB.PACK_EN.get(k["label"]) or [k["label"]]
            cid = next((c for c in (link_text(t, kinds=("disease",))[0] for t in en) if c), None)
        obs.append({"oid": f"K{i:03d}", "cid": cid, "name": kbx.name(cid) if cid else k.get("label"), "obs_type": "disease", "polarity": "PRESENT",
                    "temporality": "PAST", "dx_status": "CONFIRMED", "observed_at": k.get("since"), "available_at": k.get("since"), "subject": "PATIENT",
                    "origin": "STRUCTURED", "source": {"record_id": "product.known_conditions", "span": None, "text": k.get("label")},
                    "excluded": None if cid else "PRODUCT_CODE_UNMAPPED"})
    return {"case_id": body.get("patient_id"), "judgment": judgment, "observations": obs, "records": [],
            "product_contract_gaps": ["판단 단계(의심·확정) 없음", "판단 이유 없음", "관측 원문 없음"]}


CONTRACT_VERSION = "vcore-product-0.2"


def product_view(led):
    """제품 화면용 요약(장부 전체는 ledger 로 함께 반환). 숫자·상태만 — 새 판단을 만들지 않음."""
    crit = []
    for p in led.get("criteria") or []:
        ce = p.get("criteria_eval") or {}
        crit.append({"label": p.get("label"), "state": p.get("state"), "refuted": p.get("refuted"), "criteria_kind": p.get("criteria_kind"),
                     "source": p.get("definition_source"), "applicability": p.get("applicability"),
                     "met": [n for n, v in (ce.get("leaves") or {}).items() if v["status"] == "T"],
                     "not_met": [n for n, v in (ce.get("leaves") or {}).items() if v["status"] == "F"],
                     "unknown": [n for n, v in (ce.get("leaves") or {}).items() if v["status"] == "U"],
                     "conflict": [n for n, v in (ce.get("leaves") or {}).items() if v["status"] == "C"],
                     "paths_to_met_min_count": ce.get("sat_min_cardinality"), "paths_to_met": ce.get("sat_paths"), "paths_to_not_met": ce.get("unsat_paths"),
                     "key_info": [{k: c[k] for k in ("leaf", "label", "decides_alone", "why", "how_to_check", "askable")} for c in ce.get("key_info_candidates") or []],
                     "complete": ce.get("complete"), "semantic_exact": ce.get("semantic_exact"), "accuracy": ce.get("accuracy"),
                     "exhaustive_check": ce.get("exhaustive_check"), "base10b_differences": (p.get("base10b_consistency") or {}).get("differences")})
    return {"contract": CONTRACT_VERSION, "disease": led["A_judgment"].get("disease_text"), "disease_cid": led["A_judgment"].get("disease_cid"),
            "stage": led["A_judgment"].get("stage"), "judged_at": led["A_judgment"].get("at"), "stated_reasons": led["A_judgment"].get("stated_reasons"),
            "reasons_status": led["A_judgment"].get("reasons_status"),
            "fact_check": [{"rid": f["rid"], "raw": f["raw"], "status": f["status"], "why": f["why"]} for f in led["B_cited_reason_check"]],
            "evidence": {c: [{"name": e["name"], "why": e["why"], "time_status": e["time_status"]} for e in es] for c, es in led["C_independent_evidence"].items() if es},
            "flags": led["status_flags"], "flags_ko": led["status_ko"], "flags_why": led["status_why"],
            "stage_review": led["judgment_stage_review"]["items"], "criteria": crit, "information_gaps": led["D_information_gaps"],
            "criteria_run_status": (led.get("criteria_run") or {}).get("status"), "criteria_run_error": (led.get("criteria_run") or {}).get("error"),
            "criteria_not_run_reason": ((led.get("criteria_run") or {}).get("info") or {}).get("not_run"),
            "withheld_by_category": _count_by((((led.get("criteria_run") or {}).get("info") or {}).get("withheld") or []), "category"),
            "withheld": (((led.get("criteria_run") or {}).get("info") or {}).get("withheld") or []),
            "base10b_input_dropped": (led.get("criteria_run") or {}).get("input_dropped")}


def _count_by(xs, k):
    out = {}
    for x in xs:
        out[x.get(k)] = out.get(x.get(k), 0) + 1
    return out


def review_product_body(body: dict, use_criteria=True) -> dict:
    """제품 요청 JSON 1개 → {view(화면용 요약), ledger(전체 장부)}. 제품 서버에서 부를 최소 호출 경로(이 함수 하나). 제품 서버 연결은 아직 안 함."""
    from .core import verify
    try:
        case = to_case(body)
    except TargetHypothesisError as e:
        return {"status": "TARGET_HYPOTHESIS_REQUIRED", "error": str(e), "hypotheses": e.hypotheses, "view": None}
    led = verify(case, use_criteria=use_criteria)
    led["status"] = "OK"
    led["all_current_hypotheses"] = [{"id": x.get("id"), "label": x.get("label")} for x in _wd_current(body.get("working_diagnoses") or [])]
    gaps = [g for g, ok in (("판단 단계(의심·확정)", not (body.get("verification") or {}).get("stage")), ("판단 이유", not (body.get("verification") or {}).get("reasons")),
                            ("관측 원문", True)) if ok]
    led["product_contract_gaps"] = [f"{g} 없음(제품 기본 계약)" for g in gaps]
    led["view"] = product_view(led)
    return led


# ---------------- v0.3 질문 선택 · 실제 응답 갱신(제품 호출) ----------------
def _q_view(c):
    v = c["value"]
    return {"rank": c.get("rank"), "key": c["cid_key"], "source": c["source"], "condition": c.get("leaf"), "label": c.get("label") or c.get("raw"),
            "how_to_check": c["how"], "method": c["method"], "reason": c.get("reason_ko"),
            "by_answer": {a: {k: r.get(k) for k in ("criteria_state", "refuting_state", "remaining_min", "cited", "mode")} for a, r in c["simulation"]["by_answer"].items()},
            "decides_all": v["decides_all"], "decides_any": v["decides_any"], "worst_remaining": v["worst_remaining"],
            "probability_used": False, "source_ref": c.get("source_ref"), "evidence_oids": c.get("evidence_oids")}


def select_questions(body: dict, top_k=3) -> dict:
    """제품 요청 → 근거 장부 + 최우선 확인 정보(응답별 예상 검토 결과·이유·정확성)."""
    from . import qvalue
    from .core import verify
    try:
        case = to_case(body)
    except TargetHypothesisError as e:
        return {"status": "TARGET_HYPOTHESIS_REQUIRED", "error": str(e), "hypotheses": e.hypotheses}
    led = verify(case)
    led["view"] = product_view(led)
    sel = qvalue.select(case, led, top_k)
    acc = [p.get("accuracy") for p in led["view"]["criteria"]]
    return {"status": "OK", "contract": CONTRACT_VERSION + "+q0.3", "view": led["view"], "questions": [_q_view(c) for c in sel["top"]],
            "all_ranked": [_q_view(c) for c in sel["ranked"]], "excluded": [{"key": c["cid_key"], "reason": c["excluded_reason"]} for c in sel["excluded"]],
            "accuracy": acc, "note": sel["note"], "_case": case, "_ledger": led}


def apply_answers(body: dict, answers: list, answered_at: str, top_k=3) -> dict:
    """실제 응답 입력 → 새 검토 시점(answered_at) 장부·다음 질문. answers = 제품 관측 형식 [{code, status, value?, at, available_at?} | {test, value, unit, collected_at, available_at}].
    원 판단 시점 검토는 그대로 함께 반환(덮어쓰지 않음)."""
    from . import qvalue
    first = select_questions(body, top_k)
    if first.get("status") != "OK":
        return first
    tmp = dict(body, observations=[a for a in answers if "code" in a], labs=[a for a in answers if "test" in a], working_diagnoses=body.get("working_diagnoses"))
    extra = [o for o in to_case(tmp)["observations"]]
    for o in extra:
        o["oid"] = "A_" + o["oid"]
        o["origin"] = "REAL_FOLLOWUP"
    upd = qvalue.apply_actual(first["_case"], first["_ledger"], extra, answered_at)
    nxt = qvalue.select(upd["case"], upd["ledger"], top_k)
    upd["ledger"]["view"] = product_view(upd["ledger"])
    return {"status": "OK", "original_review": {"view": first["view"], "questions": first["questions"]},
            "updated_review": {"review_at": answered_at, "view": upd["ledger"]["view"], "questions": [_q_view(c) for c in nxt["top"]]},
            "changes": {"changed": upd["changed"], "leaf_changes": upd["leaf_changes"], "answers_oids": [o["oid"] for o in extra]}}

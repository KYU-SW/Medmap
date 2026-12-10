"""BASE-08 기본 CDSS 통합 서비스(연구용) — BASE-01~07 기능을 하나의 실행 흐름으로 연결. 새 추론 엔진 없음.

흐름: 요청(환자 의료정보·의사 잠정 진단) → 입력 검사·표준화(어댑터·통합 근거 계약: 단위·값·가용 시각) → 검사값·시간 해석(labresult_b04·renal_interp)
→ 질병 규칙 평가(04B-B0 엔진, K_B06) → 진단 검토(review_b06: 지지·약화·모순·미설명·평가 불가·감별·공존·정보 필요, 가설 @HYP 경로 분리)
→ 추가 질문·검사 선택(info_select_b06, 확률·비용 없음) + 소변량 진단 목적 중복 제거(BASE-07B 수정) → 별도 안전성 검토(평가 가능 여부 표시)
→ CKD 기준별 상태(ckd_status_b07b) · AKI 현재 상태·발생 이력(aki_state_b08, 시간 자료 있을 때) → 원본 근거 연결 → (이전 요청이 있으면) 재평가 차이.

질병 존재(existence) · 현재 활성(activity) · 중증도(severity) · 진단 확실성(certainty = 기준 충족 여부의 근거 상태, 확률 아님)을 따로 낸다. 정보 부족은 음성·정상으로 두지 않는다.
요청 형식: docs/API_B08.md. 출력에는 research_only=True 와 지원 범위가 항상 들어간다(임상 승인 제품 아님)."""
from __future__ import annotations

import copy
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for q in (HERE, EXP / "base07b2_aki_state", EXP / "base07b_public_eval", EXP / "base07b_public_eval" / "fixes", EXP / "base06_info_select"):
    if str(q) not in sys.path:
        sys.path.insert(0, str(q))
import b06paths  # noqa: E402,F401

VERSION = "base08-cdss-0.1.0(research)"
LAB_CODES = {"SCR": "LOINC:2160-0", "UACR": "LOINC:9318-7", "BUN": "LOINC:3094-0", "K": "LOINC:2823-3", "HCO3": "LOINC:1963-8", "HB": "LOINC:718-7",
             "ALT": "LOINC:1742-6", "TNI": "LOINC:89579-7", "EGFR": "LOINC:33914-3", "UPRO": "LOINC:5804-0", "UBLD": "LOINC:5794-3"}
SUPPORT = {
    "MM:AKI": {"label": "급성 신손상", "level": "SUPPORTED_RESEARCH", "basis": "KDIGO AKI 2012 — 합성 시험·실데이터 규칙 일치도(BASE-03~07), 독립 임상 정확도 미검증"},
    "MM:CKD": {"label": "만성 신장병", "level": "SUPPORTED_RESEARCH", "basis": "KDIGO CKD 2024 — 합성 시험·실데이터 규칙 일치도(BASE-03~07), 독립 임상 정확도 미검증"},
    "MM:COPD_EXACERBATION": {"label": "COPD 악화", "level": "PARTIAL_EXISTING_MODULE", "basis": "기존 모듈(EXP-DO 라인) 규칙만 — BASE 라인 검증 없음"},
    "MM:RHABDOMYOLYSIS": {"label": "횡문근융해증", "level": "PARTIAL_EXISTING_MODULE", "basis": "감별 후보용 등록 규칙만 — 검증 없음"},
}
NOT_SUPPORTED_NOTE = "새 진단 검토 엔진의 지원 범위 밖 — 기존 49질환(DDXPlus 합성) 감별 모델과 별개이며, 그 질환들을 이 엔진이 검증했다는 뜻이 아님"
SAFETY_FACTS = ("on_metformin", "iodinated_contrast_planned", "iodinated_contrast_planned_iv", "iodinated_contrast_administered", "gadolinium_contrast_planned",
                "nephrotoxic_drug_exposure")


class InputError(ValueError):
    pass


def _dt(x):
    if isinstance(x, datetime):
        t = x
    else:
        try:
            t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            raise InputError(f"INVALID_TIME:{x}")
    if t.tzinfo is None:
        raise InputError(f"TIME_WITHOUT_TIMEZONE:{x}")
    return t


def to_case(req: dict) -> dict:
    """요청 → 기존 사례 형식(cases_b05 LAB·UO·WT·FLAG + 의사 가설). 판단 시점 이후 채취·가용 자료는 사례에 넣지 않는다(미래 정보 차단)."""
    T = _dt(req["as_of"])
    pid = str(req.get("patient_id") or "")
    if not pid:
        raise InputError("PATIENT_ID_REQUIRED")
    items, dropped = [], []
    for i, x in enumerate(req.get("labs") or []):
        code = LAB_CODES.get(str(x.get("test", "")).upper()) or (x.get("test") if str(x.get("test", "")).startswith("LOINC:") else None)
        if code is None:
            dropped.append({"index": i, "reason": "UNSUPPORTED_TEST_CODE", "test": x.get("test")})
            continue
        c = _dt(x["collected_at"])
        a = _dt(x.get("available_at") or x["collected_at"])
        if c > T or a > T:
            dropped.append({"index": i, "reason": "AFTER_AS_OF(판단 시점 이후 — 사용 안 함)"})
            continue
        if a < c:
            dropped.append({"index": i, "reason": "AVAILABLE_BEFORE_COLLECTED"})
            continue
        items.append({"kind": "LAB", "rid": f"L{i}", "code": code, "value": x.get("value"), "unit": (x.get("unit") or None), "collected_at": c, "available_at": a,
                      "ref": tuple(x["ref"]) if x.get("ref") else None, "method": x.get("method"), "specimen_id": None, "corrects": None,
                      "patient": str(x.get("patient_id")) if x.get("patient_id") not in (None, "") else None})
    for i, x in enumerate(req.get("urine_output") or []):
        s, e = _dt(x["start"]), _dt(x["end"])
        if e > T:
            dropped.append({"index": i, "reason": "UO_INTERVAL_ENDS_AFTER_AS_OF(미래 소변량 소급 배분 금지)"})
            continue
        items.append({"kind": "UO", "rid": f"U{i}", "d": {"interval_start": s.isoformat(), "interval_end": e.isoformat(), "volume_ml": x.get("ml")}})
    if req.get("weight"):
        w = req["weight"]
        mt = _dt(w["measured_at"])
        if mt <= T:
            items.append({"kind": "WT", "rid": "W0", "d": {"measured_at": mt.isoformat(), "value": w.get("kg"), "unit": "kg"}})
        else:
            dropped.append({"index": 0, "reason": "WEIGHT_AFTER_AS_OF"})
    for i, x in enumerate(req.get("flags") or []):
        t = _dt(x["at"])
        if t <= T:
            items.append({"kind": "FLAG", "rid": f"F{i}", "flag": x["flag"], "d": {"at": t.isoformat(), "status": x.get("status", "PRESENT")}})
    wd = []
    for i, w in enumerate(req.get("working_diagnoses") or []):
        et = _dt(w["entered_at"])
        if et <= T:
            wd.append({"input_id": w.get("id") or f"WD{i}", "label": w["label"], "entered_at": et, "action": w.get("action", "SET"), "supersedes": w.get("supersedes")})
    demo = req.get("demographics") or {}
    return {"title": "BASE-08 요청", "wd": wd, "items": items, "demo": {"age": demo.get("age"), "sex": demo.get("sex"), "capped": bool(demo.get("age_capped"))},
            "_T": T, "_pid": pid, "_dropped": dropped, "_session": req.get("session")}


def _run(case: dict):
    import cases_b05 as C
    import cases_b06 as C6
    import engine_b06 as E6
    import merge as MG
    import review_b06 as RV
    import runner_b06 as RN
    cx = RN.cx_for(case)
    pk = "P_" + hashlib.sha256(case["_pid"].encode()).hexdigest()[:12]
    for it in case["items"]:
        if it.get("patient") and it["patient"] != case["_pid"]:
            it["patient"] = "P_" + hashlib.sha256(it["patient"].encode()).hexdigest()[:12]
        elif it.get("patient"):
            it["patient"] = pk
    evs, labs, ws = C6.build(case, pk)
    if case.get("_session"):
        import adapter_product as AP
        pe = AP.convert(case["_session"], patient_key=pk, encounter_key="E1", session_id="S1", received_at=case["_T"])   # 제품 세션 계약 검사 통과 필요(list 반환)
        evs = list(evs) + list(pe)
    try:
        r = E6.run(cx, patient_key=pk, T=case["_T"], evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=case.get("demo", C.DEMO),
                   encounter_key="E1", kb_key="K_B06")
    except MG.PatientMixError as ex:
        return None, None, {"status": "BLOCKED_PATIENT_MIX", "reason": str(ex)[:200]}
    v = RV.review(cx, r, ws, case["_T"])
    v["status"] = "OK"
    return v, r, None


def _crit_labels(b):
    """기준 literal → 한국어 이름(engine_b03.CRIT_LABEL, 없으면 literal 그대로)."""
    import engine_b03 as EB3
    keys = [x if isinstance(x, str) else (x.get("literal") if isinstance(x, dict) else str(x))
            for k in ("criteria_met", "criteria_not_met_observed", "criteria_unconfirmed") for x in (b.get(k) or [])]
    return {k: EB3.CRIT_LABEL.get(k, k) for k in keys if k}


def _finding(x, raw):
    return {"event_id": x["event_id"], "concept": x["concept"], "value": x.get("value"), "unit": x.get("unit"), "observed_at": x.get("observed_at"),
            "contract_status": x.get("contract_status"), "category": x["category"], "category_label": x["category_label"],
            "source_input": raw.get(x["event_id"].split(":")[0])}


def _aki_state(r, T):
    import aki_state_b08 as D2
    ser = D2.series_from_engine(r)
    if not ser["scr"] and not ser["uo"]:
        return None
    st = D2.assess(ser, T)
    return {**st, "criteria_current": D2.criterion_current(ser, T), "note": "현재 상태(current_stage)와 7일 안 발생 이력(history_7d)을 분리 — KDIGO 2012·ADQI 16"}


def _filter_uo(sel, reviews):
    aki_met = any(b["concept"] == "MM:AKI" and b["existence"]["status"] == "CRITERIA_MET" for b in reviews)
    out = copy.deepcopy(sel)
    if not aki_met:
        return out, 0
    removed = 0
    for key in ("top", "all_candidates"):
        keep = []
        for it in out.get(key, []):
            if it.get("item") == "URINE_OUTPUT":
                why = [w for w in it.get("why", []) if not w.startswith("[DIAGNOSIS]")]
                removed += len(it.get("why", [])) - len(why)
                if not why:
                    continue
                it["why"] = why
            keep.append(it)
        out[key] = keep
    return out, removed


def review(req: dict) -> dict:
    import ckd_status_b07b as CK
    import info_select_b06 as IS
    case = to_case(req)
    T = case["_T"]
    v, r, blocked = _run(case)
    base = {"version": VERSION, "research_only": True, "not_for_clinical_use": "연구용 — 임상 승인 제품 아님", "as_of": T.isoformat(),
            "input_dropped": case["_dropped"], "support": SUPPORT, "not_supported_note": NOT_SUPPORTED_NOTE}
    if blocked:
        return {**base, **blocked}
    raw = {it["rid"]: {"kind": it["kind"], "test": it.get("code"), "value": it.get("value"), "unit": it.get("unit"),
                       "collected_at": it.get("collected_at").isoformat() if it.get("collected_at") else None,
                       "available_at": it.get("available_at").isoformat() if it.get("available_at") else None, **({"d": it["d"]} if "d" in it else {})}
           for it in case["items"]}
    reviews = []
    for b in v["reviews"]:
        con = b["concept"]
        sup = SUPPORT.get(con)
        item = {"hypothesis_id": b["hypothesis_id"], "label": b["label"], "concept": con, "support_level": sup["level"] if sup else "NOT_SUPPORTED",
                "existence": b["existence"], "activity": b.get("activity"), "severity": b.get("subtype_severity"),
                "certainty": {"criteria_met": b["criteria_met"], "criteria_not_met_observed": b["criteria_not_met_observed"], "criteria_unconfirmed": b["criteria_unconfirmed"],
                              "labels": _crit_labels(b),
                              "note": "확실성 = 기준 근거 상태(확률 아님). 미확인은 음성이 아님"},
                "supporting": [_finding(x, raw) for x in b["findings"] if x["category"] == "A"],
                "weakening": [_finding(x, raw) for x in b["findings"] if x["category"] == "C"],
                "contradicting": [_finding(x, raw) for x in b["findings"] if x["category"] == "D"],
                "unexplained": [_finding(x, raw) for x in b["findings"] if x["category"] == "E"],
                "not_evaluable": [_finding(x, raw) for x in b["findings"] if x["category"] in ("F", "G", "I")],
                "differential": b["differential"], "info_needs": b.get("info_needs"), "pending_information": b.get("pending_information"),
                "rule_sources": b.get("rule_sources")}
        if not sup:
            item["note"] = NOT_SUPPORTED_NOTE
        if con == "MM:CKD":
            item["ckd_criteria"] = CK.assess(r["assessment"])
        if con == "MM:AKI":
            item["aki_state"] = _aki_state(r, T)
        reviews.append(item)
    sel = IS.select(case, T, v, r, what_if=True)
    sel, uo_removed = _filter_uo(sel, v["reviews"])
    rec = r["_record"]
    known = {f: rec.fact(f).value for f in SAFETY_FACTS}
    safety = {**{k: v["safety"][k] for k in ("items", "separate_from_diagnosis", "policy") if k in v["safety"]},
              "evaluable": any(x in ("TRUE", "FALSE") for x in known.values()), "inputs_known": known,
              "status": "EVALUATED" if any(x in ("TRUE", "FALSE") for x in known.values()) else "NOT_EVALUABLE(약물·조영제 입력 없음 — '문제 없음'이 아님)"}
    unknown_ws = [h for h in (req.get("working_diagnoses") or []) if h["label"] not in {b["label"] for b in v["reviews"]} and h["label"] not in {x.get("label") for x in v.get("inactive_hypotheses", [])}]
    out = {**base, "status": "OK", "reviews": reviews, "unsupported_working_diagnoses": [{"label": h["label"], "status": "NOT_SUPPORTED", "note": NOT_SUPPORTED_NOTE} for h in unknown_ws],
           "inactive_hypotheses": v.get("inactive_hypotheses"), "hypothesis_leaks": len(v.get("hypothesis_leaks") or []),
           "next_information": {k: sel.get(k) for k in ("top", "top_groups", "safety", "pending_results", "contradictions", "policy")}, "urine_output_diagnosis_duplicates_removed": uo_removed,
           "safety_review": safety, "evidence_index": raw, "patient_record_fingerprint": v.get("patient_record_fingerprint")}
    if req.get("previous"):
        prev = review({**req["previous"], "previous": None})
        out["changes_from_previous"] = diff(prev, out)
    return out


def _summ(o):
    s = {}
    for b in o.get("reviews", []):
        s[b["label"]] = {"existence": b["existence"]["status"], "unexplained": sorted(x["event_id"] for x in b["unexplained"]),
                         "contradicting": sorted(x["event_id"] for x in b["contradicting"]), "criteria_met": sorted(map(str, b["certainty"]["criteria_met"] or [])),
                         "aki_current": (b.get("aki_state") or {}).get("current_stage"), "ckd_overall": (b.get("ckd_criteria") or {}).get("overall")}
    s["_next"] = [x["item"] for x in (o.get("next_information") or {}).get("top") or []]
    return s


def diff(prev, cur):
    a, b = _summ(prev), _summ(cur)
    ch = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            ch.append({"item": k, "before": a.get(k), "after": b.get(k)})
    return {"as_of_before": prev.get("as_of"), "as_of_after": cur.get("as_of"), "changes": ch}

"""BASE-09 범용 CDSS 서비스(연구용) — BASE-08 서비스(service_b08) 흐름 그대로 + 질병 지식 묶음 질환·관찰 입력·가용 시각 수정. 새 추론 엔진 없음.

BASE-08 대비 바뀐 점(최소):
  ① 질병 지원 범위 = SUPPORT(AKI·CKD 기존) + 질병 지식 묶음(registry_b09) — 지원 수준 L0~L4 를 따로 낸다(L3 = 진단 검토·감별·추가 정보 실행, L4 = 독립 임상 자료 검증 — 현재 없음)
  ② 관찰 입력(observations: 증상·징후·병력·영상·병리·폐활량·LVEF 등) — 등록된 관찰 코드만, 미등록 코드는 사용 안 함으로 표시
  ③ 검사 코드 = BASE-08 짧은 이름 + 카탈로그(b05+b09)의 LOINC
  ④ **결과 가용 시각이 없는 검사는 채취 시각으로 대체하지 않는다** — 판단에 쓰지 않고 input_dropped(AVAILABLE_AT_MISSING)로 표시(BASE-08 결함 수정).
     관찰은 기록 시각(at)이 곧 기록 가용 시각(의사·판독 기록 — available_at 이 따로 오면 그것을 씀)
  ⑤ 의사 입력 이름표 = 지식 파일(names_b09.yaml + 묶음 labels)
출력에는 research_only=True 와 지원 범위·지원 수준이 항상 들어간다(임상 승인 제품 아님)."""
from __future__ import annotations

import hashlib

import b09paths  # noqa: F401
import registry_b09 as R
import service_b08 as S8

VERSION = "base09-general-cdss-0.1.0(research)"
LAB_CODES = {**S8.LAB_CODES, "HBA1C": "LOINC:4548-4", "GLU": "LOINC:2345-7", "FPG": "LOINC:1558-6", "OGTT2H": "LOINC:1518-0", "FERRITIN": "LOINC:2276-4",
             "CRP": "LOINC:1988-5", "BNP": "LOINC:30934-4", "NTPROBNP": "LOINC:33762-6", "TNT": "LOINC:67151-1", "RR": "LOINC:9279-1", "HR": "LOINC:8867-4",
             "SAO2": "LOINC:2708-6"}
LEVEL_NOTE = {"L0": "질병 개념만 등록", "L1": "증상·검사 관계 등록", "L2": "출처 기반 진단 규칙 실행", "L3": "진단 검토·감별·추가 정보 선택 실행", "L4": "독립 임상 자료 검증 완료"}
EXISTING = {
    "MM:AKI": {"label": "급성 신손상", "level": "L3", "verification": "합성 시험·실데이터 규칙 구현 일치도(BASE-03~07)·공개 개발 자료(pyAKI 12체류, 개발 노출) — 독립 임상 검증 없음",
               "path": "기존 신장 모듈(aki_b03·renal_interp·aki_state_b08)", "organ_system": "신장", "priority": "P0"},
    "MM:CKD": {"label": "만성 신장병", "level": "L3", "verification": "합성 시험·실데이터 규칙 구현 일치도(BASE-03~07A) — 독립 임상 검증 없음",
               "path": "기존 신장 모듈(ckd04a·ckd_status_b07b)", "organ_system": "신장", "priority": "P0"},
    "MM:RHABDOMYOLYSIS": {"label": "횡문근융해증", "level": "L0", "verification": "감별 후보 이름만", "path": "-", "organ_system": "근골격·신장", "priority": "-"},
}


def support_table() -> dict:
    out = {k: {**v, "level_note": LEVEL_NOTE[v["level"]]} for k, v in EXISTING.items()}
    for p in R.packs():
        out[p["disease"]] = {"label": p["label_ko"], "level": p["target_level"], "level_note": LEVEL_NOTE[p["target_level"]], "organ_system": p["organ_system"],
                             "priority": p["priority"], "path": f"질병 지식 묶음 {p['_file']}(공통 엔진)",
                             "verification": "합성 시험(지침 손 계산 기대값) — 독립 임상 검증 없음", "not_implemented": p.get("not_implemented", [])}
    return out


def observation_vocab() -> dict:
    v = {}
    for p in R.packs():
        for k, lab in (p.get("observations") or {}).items():
            v.setdefault(k, lab)
        for f in (p.get("findings") or {}).values():
            if f.get("code"):
                v.setdefault(f["code"], f.get("label_ko"))
            if f.get("assert_code"):
                v.setdefault(f["assert_code"], f.get("label_ko"))
        for x in p.get("applicability_exclusions") or []:
            v.setdefault(x["literal"], x["label_ko"])
    return v


def _lab_code(test):
    t = str(test or "")
    if t.upper() in LAB_CODES:
        return LAB_CODES[t.upper()]
    if t.startswith("LOINC:"):
        import engine_b09 as E9
        cat = E9.install_catalog()
        if any(t[6:] in (c.get("loinc") or {}) for c in cat["concepts"].values()):
            return t
    return None


def to_case(req: dict) -> dict:
    """요청 → 사례(cases_b05 형식 + OBS). 판단 시점 이후 자료·가용 시각 없는 검사 결과는 넣지 않는다."""
    T = S8._dt(req["as_of"])
    pid = str(req.get("patient_id") or "")
    if not pid:
        raise S8.InputError("PATIENT_ID_REQUIRED")
    labs = []
    dropped = []
    for i, x in enumerate(req.get("labs") or []):
        code = _lab_code(x.get("test"))
        if code is None:
            dropped.append({"kind": "LAB", "index": i, "reason": "UNSUPPORTED_TEST_CODE", "test": x.get("test")})
            continue
        if not x.get("available_at") and x.get("state", "RESULTED") != "PENDING":
            dropped.append({"kind": "LAB", "index": i, "reason": "AVAILABLE_AT_MISSING(결과 가용 시각 없음 — 채취 시각으로 대체하지 않고 판단에 쓰지 않음)", "test": x.get("test")})
            continue
        labs.append(dict(x, test=code))
    base_req = dict(req, labs=[dict(x, available_at=x.get("available_at") or x["collected_at"]) for x in labs])
    case = S8.to_case({**base_req, "working_diagnoses": []})
    for d in case["_dropped"]:
        d.setdefault("kind", "LAB")
    case["_dropped"] = dropped + case["_dropped"]
    vocab = observation_vocab()
    for i, o in enumerate(req.get("observations") or []):
        code = str(o.get("code") or "")
        if code not in vocab:
            case["_dropped"].append({"kind": "OBS", "index": i, "reason": "UNSUPPORTED_OBSERVATION_CODE", "code": code})
            continue
        t = S8._dt(o["at"])
        a = S8._dt(o.get("available_at") or o["at"])
        if t > T or a > T:
            case["_dropped"].append({"kind": "OBS", "index": i, "reason": "AFTER_AS_OF(판단 시점 이후 — 사용 안 함)", "code": code})
            continue
        st = str(o.get("status", "PRESENT")).upper()
        if st not in ("PRESENT", "ABSENT"):
            case["_dropped"].append({"kind": "OBS", "index": i, "reason": f"INVALID_STATUS:{st}", "code": code})
            continue
        case["items"].append({"kind": "OBS", "rid": f"O{i}", "code": code, "status": st, "value": o.get("value"), "at": t, "available_at": a,
                              "patient": str(o.get("patient_id")) if o.get("patient_id") not in (None, "") else None})
    wd = []
    for i, w in enumerate(req.get("working_diagnoses") or []):
        et = S8._dt(w["entered_at"])
        if et <= T:
            wd.append({"input_id": w.get("id") or f"WD{i}", "label": w["label"], "entered_at": et, "action": w.get("action", "SET"), "supersedes": w.get("supersedes")})
    case["wd"] = wd
    case["title"] = "BASE-09 요청"
    return case


def obs_event(it, pk, enc="E1"):
    """관찰 → 통합 근거(R1EvidenceV2, ucontract.make) + 엔진 사건(개념 = 관찰 코드). 미기록 관찰은 사건을 만들지 않는다(미확인)."""
    import ucontract as U
    from contract import MappingStatus as MS
    from md04.patient import Event
    code = it["code"]
    kind = "HISTORY" if code.startswith("MM:HX_") else "FINDING"
    p = it.get("patient") or pk
    e = U.make(patient_key=p, encounter_key=enc, evidence_id=it["rid"], source_record_key=it["rid"], clinical_event_key=it["rid"], source_type="CLINICAL_CHART",
               source_version=VERSION, concept_id=U.unmapped_id("B09_OBS", code), concept_type="ClinicalFinding", mapping=MS.UNMAPPED,
               info_state="PRESENT" if it["status"] == "PRESENT" else "ABSENT", source_raw={"code": code, "value": it.get("value"), "status": it["status"]},
               usability="PRESERVED_ONLY", mapping_basis="BASE-09 관찰 코드(질병 지식 묶음 어휘) — 엔진 literal 직접 사건", observed_at=it["at"], available_at=it["available_at"],
               extra_provenance={"engine_literal": code})
    ev = Event(f"{it['rid']}:obs", p, code, it["status"], kind=kind, observed_at=it["at"], available_at=it["available_at"], value=it.get("value"),
               source_doc="CLINICAL_CHART", source_event_key=it["rid"], provenance=(("evidence_id", it["rid"]), ("obs_code", code)))
    return e, ev


def build(case, pk):
    import cases_b06 as C6
    rest = dict(case, items=[x for x in case["items"] if x["kind"] != "OBS"])
    evs, labs, ws = C6.build(rest, pk)
    for it in case["items"]:
        if it["kind"] == "OBS":
            e, ev = obs_event(it, pk)
            evs.append(e)
            labs.append(ev)
    return evs, labs, ws


def _run(case):
    import cases_b05 as C
    import engine_b09 as E9
    import merge as MG
    import review_b09 as RV
    cx = E9.context()
    pk = "P_" + hashlib.sha256(case["_pid"].encode()).hexdigest()[:12]
    for it in case["items"]:
        if it.get("patient") and it["patient"] != case["_pid"]:
            it["patient"] = "P_" + hashlib.sha256(it["patient"].encode()).hexdigest()[:12]
        elif it.get("patient"):
            it["patient"] = pk
    evs, labs, ws = build(case, pk)
    try:
        r = E9.run(cx, patient_key=pk, T=case["_T"], evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=case.get("demo", C.DEMO), encounter_key="E1")
    except MG.PatientMixError as ex:
        return None, None, {"status": "BLOCKED_PATIENT_MIX", "reason": str(ex)[:200]}
    v = RV.review(cx, r, ws, case["_T"])
    v["status"] = "OK"
    return v, r, None


def review(req: dict) -> dict:
    import ckd_status_b07b as CK
    import info_select_b06 as IS
    case = to_case(req)
    T = case["_T"]
    sup = support_table()
    base = {"version": VERSION, "research_only": True, "not_for_clinical_use": "연구용 — 임상 승인 제품 아님", "as_of": T.isoformat(), "input_dropped": case["_dropped"],
            "support": sup, "not_supported_note": S8.NOT_SUPPORTED_NOTE}
    v, r, blocked = _run(case)
    if blocked:
        return {**base, **blocked}
    raw = {it["rid"]: ({"kind": "OBS", "code": it["code"], "status": it["status"], "value": it.get("value"), "at": it["at"].isoformat(),
                        "available_at": it["available_at"].isoformat()} if it["kind"] == "OBS" else
                       {"kind": it["kind"], "test": it.get("code"), "value": it.get("value"), "unit": it.get("unit"),
                        "collected_at": it.get("collected_at").isoformat() if it.get("collected_at") else None,
                        "available_at": it.get("available_at").isoformat() if it.get("available_at") else None, **({"d": it["d"]} if "d" in it else {})})
           for it in case["items"]}
    reviews = []
    for b in v["reviews"]:
        con = b["concept"]
        s = sup.get(con)
        item = {"hypothesis_id": b["hypothesis_id"], "label": b["label"], "concept": con, "support_level": s["level"] if s else "NOT_SUPPORTED",
                "support_level_note": s["level_note"] if s else None, "existence": b["existence"], "activity": b.get("activity"), "severity": b.get("subtype_severity"),
                "certainty": {"criteria_met": b["criteria_met"], "criteria_not_met_observed": b["criteria_not_met_observed"], "criteria_unconfirmed": b["criteria_unconfirmed"],
                              "labels": S8._crit_labels(b), "criteria_paths": b.get("criteria_paths"),
                              "note": "확실성 = 기준 근거 상태(확률 아님). 미확인은 음성이 아님"},
                "supporting": [S8._finding(x, raw) for x in b["findings"] if x["category"] == "A"],
                "compatible": [S8._finding(x, raw) for x in b["findings"] if x["category"] == "B"],
                "weakening": [S8._finding(x, raw) for x in b["findings"] if x["category"] == "C"],
                "contradicting": [S8._finding(x, raw) for x in b["findings"] if x["category"] == "D"],
                "contradicting_rules": b.get("contradicting"),
                "unexplained": [S8._finding(x, raw) for x in b["findings"] if x["category"] == "E"],
                "not_evaluable": [S8._finding(x, raw) for x in b["findings"] if x["category"] in ("F", "G", "I")],
                "differential": b["differential"], "info_needs": b.get("info_needs"), "pending_information": b.get("pending_information"),
                "rule_sources": b.get("rule_sources"), "applicability_exclusions": b.get("applicability_exclusions"), "pack_safety": b.get("pack_safety"),
                "combination_view": b.get("combination_view"), "knowledge_status": b.get("knowledge_status"), "pack": b.get("pack")}
        if not s:
            item["note"] = S8.NOT_SUPPORTED_NOTE
        if con == "MM:CKD":
            item["ckd_criteria"] = CK.assess(r["assessment"])
        if con == "MM:AKI":
            item["aki_state"] = S8._aki_state(r, T)
        reviews.append(item)
    # BASE-06 선택기(신장 항목 17개)의 가정 입력 재실행은 BASE-06 경로(관찰 입력 형식 없음)로 돈다 → 관찰 항목을 뺀 사례로 호출(관찰 기반 추가 정보는 질환별 info_needs)
    sel = IS.select(dict(case, items=[x for x in case["items"] if x["kind"] != "OBS"]), T, v, r, what_if=True)
    sel, uo_removed = S8._filter_uo(sel, v["reviews"])
    rec = r["_record"]
    known = {f: rec.fact(f).value for f in S8.SAFETY_FACTS}
    pack_saf = [x for b in v["reviews"] for x in (b.get("pack_safety") or [])]
    safety = {**{k: v["safety"][k] for k in ("items", "separate_from_diagnosis", "policy") if k in v["safety"]}, "pack_items": pack_saf,
              "evaluable": any(x in ("TRUE", "FALSE") for x in known.values()) or bool(pack_saf), "inputs_known": known,
              "status": "EVALUATED" if any(x in ("TRUE", "FALSE") for x in known.values()) or pack_saf else "NOT_EVALUABLE(약물·조영제 입력 없음 — '문제 없음'이 아님)"}
    names = R.names()
    unknown_ws = [h for h in (req.get("working_diagnoses") or []) if str(h["label"]).strip().lower() not in names]
    out = {**base, "status": "OK", "reviews": reviews,
           "unsupported_working_diagnoses": [{"label": h["label"], "status": "NOT_SUPPORTED", "note": S8.NOT_SUPPORTED_NOTE} for h in unknown_ws],
           "inactive_hypotheses": v.get("inactive_hypotheses"), "hypothesis_leaks": len(v.get("hypothesis_leaks") or []),
           "self_support_violations": len(v.get("self_support_violations") or []),
           "next_information": {k: sel.get(k) for k in ("top", "top_groups", "safety", "pending_results", "contradictions", "policy")},
           "urine_output_diagnosis_duplicates_removed": uo_removed, "safety_review": safety, "evidence_index": raw,
           "finding_literals": r.get("b09_findings"), "patient_record_fingerprint": v.get("patient_record_fingerprint")}
    if req.get("previous"):
        prev = review({**req["previous"], "previous": None})
        out["changes_from_previous"] = S8.diff(prev, out)
    return out


# ── 제품 API 호환(BASE-08 api_cdss 가 쓰는 이름) ──
InputError = S8.InputError
NOT_SUPPORTED_NOTE = S8.NOT_SUPPORTED_NOTE


def __getattr__(name):
    if name == "SUPPORT":
        return support_table()
    raise AttributeError(name)


def observation_catalog() -> dict:
    """질환별 관찰 입력 어휘(의사 화면용): 코드·이름·값 형식(NONE 있음/없음, NUMBER, CATEGORY 선택지). 질병 지식 묶음에서 생성."""
    out = {}
    for p in R.packs():
        kinds = {}
        for f in (p.get("findings") or {}).values():
            if f.get("kind") == "OBS_THRESHOLD":
                kinds[f["code"]] = {"value_type": "NUMBER"}
            elif f.get("kind") == "OBS_CATEGORY":
                prev = kinds.get(f["code"], {"value_type": "CATEGORY", "options": []})
                prev["options"] = sorted(set(prev.get("options", [])) | set(f.get("known") or f["match"]))
                kinds[f["code"]] = prev
            elif f.get("kind") == "SERIAL_CHANGE_ASSERTED":
                kinds[f["assert_code"]] = {"value_type": "NONE"}
        rows = []
        for code, lab in (p.get("observations") or {}).items():
            rows.append({"code": code, "label": lab, **kinds.get(code, {"value_type": "NONE"})})
        for x in p.get("applicability_exclusions") or []:
            if x["literal"] not in {r["code"] for r in rows}:
                rows.append({"code": x["literal"], "label": x["label_ko"], "value_type": "NONE"})
        out[p["disease"]] = {"label": p["label_ko"], "labels": p["labels"], "observations": rows}
    return out

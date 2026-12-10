"""BASE-09 범용 진단 검토 = BASE-06 검토(review_b06 → dx_review_b05) 그대로 + 질병 지식 묶음 질환의 판정 정리(보고 층). 새 추론 규칙 없음 — 판정은 엔진 규칙 발화 결과.

등록(실행 시, 이전 단계 파일 무수정): dx_review_b05.DISEASE 에 묶음 질환(지지 결론·기준 literal·모듈) 추가, engine_b03.CRIT_LABEL 에 literal 한국어 이름 추가.
묶음 질환 검토에서 바꾸는 것(AKI·CKD 는 기존 그대로):
  존재 — 진단 경로 규칙(C_*) 발화 → CRITERIA_MET / 모든 경로 거짓 → 관측 미충족(배제 아님) / 일부 거짓 → 관측 미충족·나머지 미확인 / 그 밖 → 정보 부족
         반박 규칙(R_*, 지침이 '진단 기각'을 권고한 조합) 발화 → GUIDELINE_REJECTION_CRITERIA_MET(의사 확인 — 자동 배제 아님). 충족·반박 동시 → CONFLICTING_EVIDENCE
  소견 — 반박 규칙의 원본 사건 = D(모순), 약화 규칙(W_*) 원본 사건 = C
  감별·공존·추가 정보·안전성·복합질환용 공통 출력(combination_view) = 묶음 선언 + 환자 literal 상태
"""
from __future__ import annotations

from collections import defaultdict

import b09paths  # noqa: F401
import registry_b09 as R

ACTIVITY = {"ACUTE": "CURRENT_EPISODE(판단 시점 자료에서 급성 기준 충족)", "CHRONIC": "CHRONIC_OR_PERSISTENT(만성 — 활성 상태 개념 적용 안 함)"}
_INSTALLED = set()


def criteria_literals(p) -> tuple:
    out = []
    for c in p["criteria"]:
        for lit in c["all_of"]:
            if not lit.startswith("state:") and lit not in out:
                out.append(lit.lstrip("-"))
    return tuple(out)


def install(cx):
    import dx_review_b05 as DR
    import engine_b03 as E3
    # BASE-10A 결함 수정: dx_review_b05.label_claim 은 입력을 소문자로 찾는데 지식 파일 키는 'G3a' 대문자 → 주장 G 범주가 사라져 RVK-D02 모순 검사가 실행되지 않음.
    # 동결 파일(b05) 무수정 — 실행 시 소문자 키 별칭만 더한다.
    lc = DR.knowledge()["label_claims"]
    for k in list(lc):
        lc.setdefault(str(k).strip().lower(), lc[k])
    for p in cx.b09_packs:
        DR.DISEASE[p["disease"]] = {"support": (f"state:{p['disease']}_CRITERIA_MET",), "criteria": criteria_literals(p), "staging": (), "module": p["module_id"],
                                    "b09_pack": p["_file"]}
        for k, f in (p.get("findings") or {}).items():
            E3.CRIT_LABEL.setdefault(k, f.get("label_ko", k))
        for k, v in (p.get("observations") or {}).items():
            E3.CRIT_LABEL.setdefault(k, v)
    _INSTALLED.add(id(cx))


def lit_status(r, lit, _depth=0):
    if lit.startswith("state:"):
        fired = [k for k, e in (r["_result"].rule_evals or {}).items() if e.firing == "FIRED" and r["_rules"].get(k) is not None and r["_rules"][k].conclusion == lit]
        if fired:
            return "PRESENT"
        # BASE-10A: 다른 묶음 질환의 '기준 충족' 상태 — 그 질환의 모든 진단 경로가 관측 미충족이면 ABSENT(이전: 항상 UNKNOWN → 의존 질환이 미충족 판정 불가)
        dz = lit[len("state:"):-len("_CRITERIA_MET")] if lit.endswith("_CRITERIA_MET") else None
        q = R.pack_by_concept().get(dz) if dz else None
        if q is not None and _depth < 3:
            sts = []
            for c in q["criteria"]:
                lits = [lit_status(r, l.lstrip("-"), _depth + 1) for l in c["all_of"]]
                sts.append("ABSENT" if "ABSENT" in lits else "UNKNOWN")
            if sts and all(x == "ABSENT" for x in sts):
                return "ABSENT"
        return "UNKNOWN"
    f = r["_record"].fact(lit)
    return {"TRUE": "PRESENT", "FALSE": "ABSENT", "CONFLICT": "CONFLICT"}.get(f.value, "UNKNOWN")


def _why(r, lit):
    a = (r.get("b09_findings") or {}).get(lit)
    return a[1] if a else ""


def _rule_eval(r, mid, rid):
    return (r["_result"].rule_evals or {}).get((mid, rid))


def assess_pack(cx, r, p) -> dict:
    """묶음 질환 판정 정리(engine_b03.assess 의 질환 항목과 같은 키 — dx_review_b05 가 그대로 읽음)."""
    import engine_b03 as E3
    mid, dz = p["module_id"], p["disease"]
    paths = []
    for c in p["criteria"]:
        ev = _rule_eval(r, mid, f"C_{c['id']}")
        firing = ev.firing if ev else "NOT_EVALUATED"
        lits = {l: lit_status(r, l.lstrip("-")) for l in c["all_of"]}
        st = ("MET" if firing == "FIRED" else "CONFLICT" if firing == "FIRED_CONFLICT" else "NOT_MET_OBSERVED" if any(v == "ABSENT" for v in lits.values())
              else "UNKNOWN")
        paths.append({"id": c["id"], "label": c["label_ko"], "status": st, "engine_firing": firing, "literals": lits,
                      "missing": [l for l, v in lits.items() if v not in ("PRESENT", "ABSENT")], "source": c["source"]})
    refuted = []
    for c in p.get("refuting") or []:
        ev = _rule_eval(r, mid, f"R_{c['id']}")
        if ev and ev.firing == "FIRED":
            refuted.append({"id": c["id"], "label": c["label_ko"], "source": c["source"]})
    weak = []
    for c in p.get("weakening") or []:
        ev = _rule_eval(r, mid, f"W_{c['id']}")
        if ev and ev.firing == "FIRED":
            weak.append({"id": c["id"], "label": c["label_ko"], "claim_attribute": c.get("claim_attribute"), "source": c["source"]})
    sts = [x["status"] for x in paths]
    met = "MET" in sts
    if met and refuted:
        label = "CONFLICTING_EVIDENCE(기준 충족 + 지침상 기각 조합 — 의사 확인)"
    elif met:
        label = "CRITERIA_MET"
    elif refuted:
        label = "GUIDELINE_REJECTION_CRITERIA_MET(지침이 진단 기각을 권고하는 조합 — 자동 배제 아님, 의사 확인)"
    elif sts and all(s == "NOT_MET_OBSERVED" for s in sts):
        label = "CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님)"
    elif "NOT_MET_OBSERVED" in sts:
        label = "OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN(배제 아님)"
    elif "CONFLICT" in sts:
        label = "INSUFFICIENT_DATA(기록 충돌)"
    else:
        label = "INSUFFICIENT_DATA"
    crit_lits = criteria_literals(p)
    applied = {l: {"status": lit_status(r, l), "why": _why(r, l), "label": E3.CRIT_LABEL.get(l, l)} for l in crit_lits}
    sev = []
    for c in p.get("severity") or []:
        ev = _rule_eval(r, mid, f"S_{c['id']}")
        sev.append({"id": c["id"], "kind": c.get("kind", "SEVERITY"), "label": c["label_ko"], "status": "PRESENT" if ev and ev.firing == "FIRED" else
                    ("UNKNOWN" if not ev or ev.firing == "NOT_FIRED_UNKNOWN" else "NOT_MET"), "source": c["source"]})
    unknown = [f"{E3.CRIT_LABEL.get(l, l)}: 미확인" for l, v in applied.items() if v["status"] not in ("PRESENT", "ABSENT")] if not met else []
    excl = [{"literal": x["literal"], "label": x["label_ko"], "source": x["source"]} for x in p.get("applicability_exclusions") or [] if lit_status(r, x["literal"]) == "PRESENT"]
    rules = [k for k, e in (r["_result"].rule_evals or {}).items() if k[0] == mid and e.firing == "FIRED"]
    return {"assessment": label, "engine_decision": r["decisions"].get(mid), "criteria_applied": applied, "criteria_paths": paths,
            "refuting_fired": refuted, "weakening_fired": weak, "severity": {"items": sev}, "subtypes_or_severity": sev,
            "unknown": unknown, "further_info": [], "applicability_exclusions": excl,
            "rule_sources": [{"rule": f"{k[0]}:{k[1]}", "source_id": dict(cx.b03_rules[k].source).get("id") if k in cx.b03_rules else None,
                              "location": dict(cx.b03_rules[k].source).get("location") if k in cx.b03_rules else None} for k in sorted(rules)]}


def _pack_differential(cx, r, p, a_dis, active_concepts):
    pk = R.pack_by_concept()
    met = a_dis["assessment"] == "CRITERIA_MET"
    out, coex = [], []
    for d in p.get("differential") or []:
        when = d.get("when")
        trig = None
        if when == "ALWAYS":
            trig = "지침이 감별·악화 요인 평가를 명시"
        elif when == "IF_NOT_MET" and not met:
            trig = "현재 진단 기준 미충족·미확인 — 지침이 유사 양상 질환을 명시"
        elif d.get("when_any"):
            hit = [l for l in d["when_any"] if lit_status(r, l) == "PRESENT"]
            if hit:
                trig = f"환자 소견 {hit}"
        if not trig:
            continue
        c = d["candidate"]
        sup = pk.get(c)
        row = {"candidate": c, "why": d["why_ko"] + f" — {trig}", "coexistence_possible": d.get("coexistence"), "source": d["source"],
               "evaluable_scope": "EXECUTABLE(질병 지식 묶음 등록)" if sup else ("EXECUTABLE(기존 신장 모듈)" if c in ("MM:AKI", "MM:CKD") else "REGISTERED_ONLY(이 엔진 미지원 — 존재 판단 불가)")}
        if sup:
            other = assess_pack(cx, r, sup)
            row["candidate_status"] = other["assessment"]
            row["distinguishing"] = [x["label"] for x in other["criteria_paths"]]
            row["unknown_information"] = [it["item_ko"] for it in sup.get("info_items") or [] if it.get("purpose") == "CRITERIA"]
        if c in active_concepts:
            row["status"] = "ALREADY_ACTIVE_HYPOTHESIS(공존 검토)"
            coex.append(row)
        else:
            row["status"] = "CANDIDATE"
            out.append(row)
    return {"candidates": out[:3], "coexistence_reviews": coex, "limit": (f"후보 {len(out)}개 중 3개만 표시" if len(out) > 3 else None),
            "knowledge_scope": "질병 지식 묶음에 등록된 감별 관계만(출처 있는 것) — 등록 밖 질환은 후보를 만들지 않음(후보 없음 ≠ 감별 불필요)"}


def _pack_info(r, p, a_dis):
    met = a_dis["assessment"] == "CRITERIA_MET"
    need = defaultdict(list)
    dropped = []
    for it in p.get("info_items") or []:
        res = it.get("resolves") or []
        sts = {l: lit_status(r, l) for l in res}
        if it.get("requires_true") and not all(lit_status(r, l) == "PRESENT" for l in it["requires_true"]):
            continue
        if it.get("requires_uncertain"):
            if not any((r.get("b09_findings") or {}).get(l, [None])[0] == "UNCERTAIN" for l in it["requires_uncertain"]):
                continue
            need[it["purpose"].lower()].append({"item": it["item_ko"], "id": it["id"], "why": "판정 보류(확인 필요)", "source": it["source"]})
            continue
        if res and all(v in ("PRESENT", "ABSENT") for v in sts.values()):
            dropped.append({"item": it["item_ko"], "reason": "이미 확보(관련 literal 결정됨)"})
            continue
        if met and it["purpose"] == "CRITERIA":
            dropped.append({"item": it["item_ko"], "reason": "존재 기준 이미 충족 — 다른 경로 확인은 존재 판단에 불필요"})
            continue
        need[it["purpose"].lower()].append({"item": it["item_ko"], "id": it["id"], "resolves_unknown": [l for l, v in sts.items() if v not in ("PRESENT", "ABSENT")],
                                            "source": it["source"]})
    return {**{k: need.get(k, []) for k in ("criteria", "differential", "severity", "interpretation", "cause", "safety")}, "dropped_already_available": dropped,
            "note": "필요성과 이유만(확률·비용 없음). 전역 우선순위는 next_information(BASE-06 선택기 — 신장 항목)"}


def _combination_view(cx, r, p, blk):
    """복합질환 단계 준비(요구 §9) — 질환별 공통 출력. 판정 아님."""
    pk = R.pack_by_concept()
    expl = {x["literal"]: x["label_ko"] for x in p.get("compatible") or []}
    present = {e.concept for e in r["_record"].usable() if e.status == "PRESENT"}
    shared = []
    for lit in sorted(present):
        owners = sorted(q["disease"] for q in pk.values() if lit in {x["literal"] for x in q.get("compatible") or []})
        if p["disease"] in owners and len(owners) > 1:
            shared.append({"finding": lit, "registered_for": owners})
    return {"explainable_findings_registered": expl,
            "patient_supporting_findings": [x["event_id"] for x in blk["findings"] if x["category"] == "A"],
            "shared_findings_in_patient": shared,
            "distinguishing_criteria": [{"id": c["id"], "label": c["label_ko"]} for c in p["criteria"]],
            "unexplained_findings": [x["event_id"] for x in blk["findings"] if x["category"] == "E"],
            "coexistence_possible": [{"with": x["with"], "note": x["note_ko"], "source": x["source"]} for x in p.get("coexistence") or []],
            "missing_key_information": [i["item"] for k in ("criteria", "severity") for i in blk["info_needs"].get(k, [])],
            "related_tests_and_conditions": [{"item": i["item_ko"], "purpose": i["purpose"]} for i in p.get("info_items") or []],
            "note": "복합질환 알고리즘 입력용 공통 출력 — 질환 간 상호작용 판정은 하지 않음"}


def _registrations(cx, lit):
    """이 literal 을 설명(expl)·단서(cue) 전제로 쓰는 등록 규칙의 질환(기존 03A·04A 모듈 + 묶음 compatible)."""
    import dx_review_b05 as DR
    out = []
    for k, rr in cx.b03_rules.items():
        if rr.conclusion.startswith(("expl:", "cue:")) and lit in {x.lstrip("-") for x in rr.premises}:
            out.append({"rule": f"{k[0]}:{k[1]}", "disease": DR._disease_of(rr.conclusion)})
    return out


def _reclassify_observation(cx, deps, p, row):
    """관찰 소견(증상·징후·병력·영상 — 검사값 아님)은 BASE-05 대조에서 '연결 없음(H)'으로만 갔다 → 묶음 지식으로 B(양립)·E(현재 진단만으로 설명 어려움) 판정.
    판정 근거는 등록 관계뿐(양립 ≠ 인과, E ≠ 다른 질환 확정)."""
    e = deps.events.get(row["event_id"])
    if e is None or e.kind not in ("FINDING", "HISTORY") or e.status != "PRESENT" or set(row["all_categories"]) & {"A", "C", "D", "G", "I"}:
        return
    own = {x["literal"]: x for x in p.get("compatible") or []}
    if e.concept in own:
        x = own[e.concept]
        row["all_categories"] = sorted((set(row["all_categories"]) - {"H"}) | {"B"})
        row["relations"].insert(0, {"cat": "B", "why": x["label_ko"], "rule": f"{p['module_id']}:compatible", "source": x["source"],
                                    "limit": "양립 가능 — 이 소견을 현재 진단이 설명한다고 확정하지 않음"})
        return
    if e.concept.startswith("OBS:") or e.concept in {f.get("code") for f in (p.get("findings") or {}).values()}:
        return
    others = [o for o in _registrations(cx, e.concept) if o["disease"] and o["disease"] != p["disease"]]
    if others:
        row["all_categories"] = sorted((set(row["all_categories"]) - {"H"}) | {"E"})
        row["relations"].insert(0, {"cat": "E", "why": "현재 진단의 등록 지식(기준·양립 목록)에 없는 소견 — 다른 질환에 등록된 설명·단서 관계 있음",
                                    "rule": ",".join(o["rule"] for o in others), "other_registered": sorted({o["disease"] for o in others}),
                                    "limit": "등록 지식 범위 안의 판단 — 다른 질환이 설명한다는 뜻 아님(감별 검토 대상)"})


def _augment_from_unexplained(b, active):
    d = b["differential"]
    have = {x["candidate"] for x in d["candidates"]} | {x["candidate"] for x in d["coexistence_reviews"]} | {b["concept"]}
    add = {}
    for f in b["unexplained"]:
        for rel in f["relations"]:
            for dis in rel.get("other_registered", []) if rel.get("cat") == "E" else []:
                if dis in have:
                    continue
                row = add.setdefault(dis, {"candidate": dis, "status": "ALREADY_ACTIVE_HYPOTHESIS(공존 검토)" if dis in active else "CANDIDATE",
                                           "why": "현재 진단만으로 설명되지 않는 소견에 이 질환의 등록 관계(설명·단서)가 있음", "supporting_findings": [],
                                           "origin": "UNEXPLAINED_FINDING", "evaluable_scope": "등록 관계 기준 — 존재 판정 아님"})
                row["supporting_findings"].append(f["event_id"])
    for row in add.values():
        (d["coexistence_reviews"] if row["status"] != "CANDIDATE" else d["candidates"]).append(row)
    if len(d["candidates"]) > 3:
        d["limit"] = f"후보 {len(d['candidates'])}개 중 3개만 표시"
        d["candidates"] = d["candidates"][:3]
    d["from_unexplained"] = sorted(add)


def _renal_combination_view(r, blk):
    """BASE-10A D9: AKI·CKD(기존 신장 경로)에도 같은 형식의 공통 소견 분석 출력. 등록 지식 = review_knowledge_b05(양립·감별) + 기준 literal(DR.DISEASE)."""
    import dx_review_b05 as DR
    import engine_b03 as E3
    kn = DR.knowledge()
    c = blk["concept"]
    comp = {x["finding"]["concept"]: x["label"] for x in kn["compatible"].get(c, [])}
    shared = []
    for lab, lb in comp.items():
        owners = sorted(dz for dz, xs in kn["compatible"].items() if lab in {x["finding"]["concept"] for x in xs})
        if len(owners) > 1:
            shared.append({"finding": lab, "registered_for": owners})
    return {"explainable_findings_registered": comp,
            "patient_supporting_findings": [x["event_id"] for x in blk["findings"] if x["category"] == "A"],
            "shared_findings_registered": shared,
            "distinguishing_criteria": [{"literal": l, "label": E3.CRIT_LABEL.get(l, l)} for l in DR.DISEASE[c]["criteria"]],
            "unexplained_findings": [x["event_id"] for x in blk["findings"] if x["category"] == "E"],
            "coexistence_possible": [{"with": x["candidate"], "source": x["source"]} for x in kn["differential"].get(c, []) if x.get("coexistence")],
            "missing_key_information": [i["item"] for k in ("criteria", "severity") for i in (blk.get("info_needs") or {}).get(k, [])],
            "related_tests_and_conditions": "BASE-06 추가 정보 항목(info_items_b06) — next_information",
            "note": "복합질환 알고리즘 입력용 공통 출력(신장 기존 경로) — 질환 간 상호작용 판정 없음"}


def review(cx, r, wds, T) -> dict:
    import dx_review_b05 as DR
    import review_b06 as RV
    if id(cx) not in _INSTALLED:
        install(cx)
    pk = {p["disease"]: p for p in cx.b09_packs}
    for dz, p in pk.items():
        r["assessment"]["diseases"][dz] = assess_pack(cx, r, p)
    v = RV.review(cx, r, wds, T)
    deps = v["_deps"]
    active = {b["concept"] for b in v["reviews"]}
    for b in v["reviews"]:
        p = pk.get(b["concept"])
        if p is None and b["concept"] not in DR.DISEASE:   # 지식 미등록 질환 — 관계 판단 불가(F) 그대로(미설명 E 로 바꾸지 않음, BASE-05 규칙)
            continue
        if p is None:                       # 기존 신장 경로(AKI·CKD) — 판정은 그대로, 관찰 소견의 미설명(E) 분류와 감별 연결만 더함
            dummy = {"disease": b["concept"], "compatible": [], "findings": {}}
            changed = False
            for row in b["findings"]:
                before = list(row["all_categories"])
                _reclassify_observation(cx, deps, dummy, row)
                if row["all_categories"] != before:
                    row["category"] = next(c for c in DR.PRIORITY if c in row["all_categories"])
                    row["category_label"] = DR.CAT_LABEL[row["category"]]
                    changed = True
            if changed:
                b["findings_by_category"] = {c: [x["event_id"] for x in b["findings"] if x["category"] == c] for c in DR.PRIORITY}
                b["unexplained"] = [x for x in b["findings"] if x["category"] == "E"]
                _augment_from_unexplained(b, active)
            b["combination_view"] = _renal_combination_view(r, b)        # BASE-10A D9
            b["safety_scope"] = {"status": "APPLICABLE", "reason_ko": "신장 안전성 규칙(조영제·메트포르민·신독성 약물 — renal_safety_b03·t2d04a) 적용"}
            continue
        a_dis = r["assessment"]["diseases"][b["concept"]]
        b["knowledge_status"] = "B09_PACK_EXECUTABLE"
        b["pack"] = {"file": p["_file"], "sha256": p["_sha256"], "target_level_declared": p["target_level"], "priority": p["priority"], "organ_system": p["organ_system"],
                     "not_implemented": p.get("not_implemented", [])}
        b["differential_gap"] = p.get("differential_gap")
        b["safety_scope"] = p.get("safety_scope")
        b["existence"]["status"] = a_dis["assessment"]
        b["existence"]["not_met_is_not_exclusion"] = True
        b["existence"]["rejection_is_not_automatic_exclusion"] = True
        b["criteria_paths"] = a_dis["criteria_paths"]
        b["activity"] = ACTIVITY.get(p.get("activity_type"), "NOT_DETERMINED") if a_dis["assessment"] == "CRITERIA_MET" else "NOT_DETERMINED"
        b["subtype_severity"] = {"items": a_dis["subtypes_or_severity"]}
        b["applicability_exclusions"] = a_dis["applicability_exclusions"]
        ref_roots = set(deps.summary_for(f"state:{p['disease']}_REFUTED")["original_events"]) if a_dis["refuting_fired"] else set()
        weak_roots = set(deps.summary_for(f"weak:{p['disease']}")["original_events"]) if a_dis["weakening_fired"] else set()
        b["contradicting"] = [{"rule": f"{p['module_id']}:R_{x['id']}", "claim": b["label"], "observed": x["label"], "source": x["source"], "source_events": sorted(ref_roots),
                               "limit": "지침의 진단 기각 권고 조합 — 자동 배제·확정 아님(의사 판단)"} for x in a_dis["refuting_fired"]]
        for row in b["findings"]:
            if row["event_id"] in ref_roots:
                row["all_categories"] = sorted(set(row["all_categories"]) | {"D"})
                row["relations"].insert(0, {"cat": "D", "why": "지침상 진단 기각 조합의 근거", "rule": ",".join(f"R_{x['id']}" for x in a_dis["refuting_fired"])})
            elif row["event_id"] in weak_roots:
                row["all_categories"] = sorted(set(row["all_categories"]) | {"C"})
                row["relations"].insert(0, {"cat": "C", "why": "; ".join(x["label"] for x in a_dis["weakening_fired"]), "rule": "W"})
            _reclassify_observation(cx, deps, p, row)
            primary = next(c for c in DR.PRIORITY if c in row["all_categories"])
            row["category"], row["category_label"] = primary, DR.CAT_LABEL[primary]
        b["findings_by_category"] = {c: [x["event_id"] for x in b["findings"] if x["category"] == c] for c in DR.PRIORITY}
        b["weakening"] = [x for x in b["findings"] if x["category"] == "C"]
        b["unexplained"] = [x for x in b["findings"] if x["category"] == "E"]
        b["compatible"] = [x for x in b["findings"] if x["category"] == "B"]
        b["not_evaluable"] = [x for x in b["findings"] if x["category"] in ("F", "G", "I")]
        b["weakening_rules_fired"] = a_dis["weakening_fired"]
        b["differential"] = _pack_differential(cx, r, p, a_dis, active - {b["concept"]})
        _augment_from_unexplained(b, active)
        b["info_needs"] = _pack_info(r, p, a_dis)
        b["pack_safety"] = [{"id": c["id"], "label": c["label_ko"], "source": c["source"]} for c in p.get("safety") or []
                            if (ev := _rule_eval(r, p["module_id"], f"F_{c['id']}")) and ev.firing == "FIRED"]
        b["rule_sources"] = a_dis["rule_sources"]
        b["combination_view"] = _combination_view(cx, r, p, b)
    return v

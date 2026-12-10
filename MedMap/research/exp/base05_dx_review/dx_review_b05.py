"""BASE-05 의사 잠정 진단 검토(보고 층). 판단은 기존 엔진(K_B05)·해석 계층이 이미 했고, 여기서는 그 결과를 의사 진단 기준으로 정리한다.
새 추론 규칙을 만들지 않는다 — 예외는 review_knowledge_b05.yaml 에 선언된 '주장 속성 모순(RVK-D01·D02)'과 '양립 가능 소견 목록'(원문 인용) 대조뿐이다.

구분(요구 §2): 존재(기준 충족) ≠ 현재 활성 / 기준 충족 ≠ 확정(확정은 의사) / 기준 미충족 ≠ 배제 / 정보 부족 ≠ 반박 / 양립 ≠ 인과 / 가설 ≠ 근거.
소견 상태(요구 §3): A 지지 · B 양립(비특이) · C 약화 · D 모순 · E 현재 진단만으로 설명 어려움 · F 지식 부족 · G 검사 해석 불가 · H 직접 관련 없음
  + I 관련 기준이지만 다른 정보 부족으로 관계 판정 보류(최소 8분류에 더한 보조 상태).
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

import yaml

import b05paths  # noqa: F401
import engine_b03 as E3
import evidence_deps_b05 as ED
import labresult_b04 as LR

KNOW = b05paths.HERE / "knowledge" / "review_knowledge_b05.yaml"
REVIEW_VERSION = "b05-dx-review-0.1.0"
CAT_LABEL = {"A": "현재 진단을 지지", "B": "양립 가능(비특이)", "C": "현재 진단을 약화", "D": "현재 진단(주장 속성)과 모순", "E": "현재 진단만으로 충분히 설명되지 않음",
             "F": "관계 판단 지식 부족", "G": "검사 자체 해석 불가", "H": "현재 판단과 직접 관련 없음", "I": "관련 기준이나 다른 정보 부족으로 판정 보류"}
PRIORITY = "GDACBEIFH"
OK_STATUS = ("RESULTED", "QUALITATIVE")
DISEASE = {
    "MM:AKI": {"support": ("state:MM:AKI_CRITERIA_MET", "state:MM:AKI_CRITERIA_MET_RETROSPECTIVE"),
               "criteria": E3.AKI_LITS + ("aki_scr_ge_1_5x_retrospective_baseline",),
               "staging": tuple(x for v in E3.STAGE_RAISERS.values() for x in v), "module": "aki_b03"},
    "MM:CKD": {"support": ("state:MM:CKD_PRESENT",),
               "criteria": ("egfr_persistent_lt_60_ge_3mo", "acr_ge_30_mg_g_persistent_ge_3mo", "dx_ckd"),
               "weakening_present": ("kidney_marker_abnormal_chronicity_unproven",),
               "staging": tuple(f"egfr_cat_{g}" for g in ("G1", "G2", "G3a", "G3b", "G4", "G5")) + ("acr_cat_A1", "acr_cat_A2", "acr_cat_A3"), "module": "ckd04a"},
}


@lru_cache(maxsize=1)
def knowledge() -> dict:
    return yaml.safe_load(KNOW.read_text(encoding="utf-8"))


def label_claim(label: str) -> dict:
    return dict(knowledge()["label_claims"].get(str(label).strip().lower(), {}))


def _p(e):
    return dict(e.provenance or ())


def _disease_of(concl: str) -> str | None:
    parts = concl.split(":")
    if parts[0] in ("sup", "cue", "rec", "weak", "risk") and len(parts) >= 3:
        return ":".join(parts[1:3])
    if parts[0] == "expl" and len(parts) >= 3:
        return ":".join(parts[1:3])
    return None


def abnormality(e) -> str | None:
    """정상·이상 방향(검사실 참고범위·카탈로그 양성 범주). 모르면 None(정상 가정 안 함)."""
    p = _p(e)
    if e.status != "PRESENT" or p.get("b04_status") not in OK_STATUS:
        return None
    c = p.get("lab_concept")
    spec = LR.catalog()["concepts"].get(c, {})
    if p.get("b04_status") == "QUALITATIVE":
        pos = (spec.get("positive_for_rules") or {})
        if e.value in pos.get("categories", []):
            return "POSITIVE"
        if e.value in pos.get("uncertain", []):
            return None
        if e.value == "NEG":
            return "NORMAL"
        return None
    if not isinstance(e.value, (int, float)):
        return None
    if e.ref_low is None and e.ref_high is None:
        return None
    if e.ref_high is not None and e.value > e.ref_high:
        return "HIGH"
    if e.ref_low is not None and e.value < e.ref_low:
        return "LOW"
    return "NORMAL"


def _items(deps: ED.Deps) -> list:
    """유효 의료정보 항목 = 판단 시점 유효(usable) 원본 사건(검사·신호·시술·약물·증상). 해석 literal·가설은 제외."""
    return sorted((e for eid, e in deps.events.items() if deps.node_kind[eid] == "ORIGINAL" and e.kind != "HYPOTHESIS"), key=lambda e: e.event_id)


def _lit_roots(deps, lit):
    out = set()
    for eid in deps.lit_events.get(lit, []):
        out |= set(deps.roots(eid)["original_events"])
    return out


def _lit_status(r, lit):
    lits = r["extra_report"].literals if r.get("extra_report") else {}
    if lit in lits:
        return lits[lit][0]
    f = r["_record"].fact(lit)
    return {"TRUE": "PRESENT", "FALSE": "ABSENT"}.get(f.value, "UNKNOWN")


def contradictions(concept, claim, a_dis, r, deps) -> list:
    """RVK-D01·D02 — 주장 속성(병기·G 범주)이 관측으로 결정된 값과 다를 때만."""
    out = []
    kn = {x["id"]: x for x in knowledge()["contradiction"]}
    if concept == "MM:AKI" and claim.get("stage") and a_dis.get("assessment") == "CRITERIA_MET":
        n, s = claim["stage"], a_dis["severity"]["stage_at_least"] or 0
        raisers = [l for lv, ls in E3.STAGE_RAISERS.items() if lv >= n for l in ls]
        sts = {l: _lit_status(r, l) for l in raisers}
        if s < n and all(v == "ABSENT" for v in sts.values()):
            ev = sorted(set().union(*[_lit_roots(deps, l) for l in raisers]))
            out.append({"rule": "RVK-D01", "claim": f"AKI {n}단계", "observed": f"결정된 병기 {s}단계(≥{n}단계 기준 {len(raisers)}개 모두 관측 미충족)",
                        "criteria_status": sts, "source_events": ev, "source": kn["RVK-D01"]["source"],
                        "limit": "AKI 존재에 대한 모순이 아님 — 주장한 병기에 대한 모순"})
    if concept == "MM:CKD" and claim.get("g_category"):
        g = a_dis.get("gfr_category") or []
        if g and claim["g_category"] not in g:
            ev = sorted(_lit_roots(deps, f"egfr_cat_{g[0]}"))
            out.append({"rule": "RVK-D02", "claim": f"CKD {claim['g_category']}", "observed": f"안정 상태 G 범주 {g}", "source_events": ev,
                        "source": kn["RVK-D02"]["source"], "limit": "CKD 존재에 대한 모순이 아님 — 주장한 G 범주에 대한 모순"})
    return out


def _other_registrations(cx, deps, e) -> list:
    """이 원본 항목(또는 그 해석 literal)을 전제로 쓰는 다른 질환의 설명(expl)·단서(cue) 규칙 — 등록 지식."""
    lits = {e.concept} | {deps.events[x].concept for x in deps.dependents(e.event_id)["derived_and_interpretation"] if x in deps.events}
    lab = _p(e).get("lab_concept")
    lits |= set(knowledge().get("finding_literals", {}).get(lab, []))
    out = []
    for k, rr in cx.b03_rules.items():
        if rr.conclusion.startswith(("expl:", "cue:")) and lits & {x.lstrip("-") for x in rr.premises}:
            out.append({"rule": f"{k[0]}:{k[1]}", "disease": _disease_of(rr.conclusion), "relation": rr.conclusion.split(":")[0]})
    return out


def contrast(cx, r, deps, concept, a_dis, claim) -> list:
    """소견별 대조(요구 §3)."""
    spec = DISEASE.get(concept)
    registered_disease = spec is not None or any(_disease_of(rr.conclusion) == concept for rr in cx.b03_rules.values())
    comp = {x["finding"]["concept"]: x for x in knowledge()["compatible"].get(concept, [])}
    sup_roots, sup_rules = set(), []
    if spec:
        for c in spec["support"]:
            s = deps.summary_for(c)
            sup_roots |= set(s["original_events"])
            sup_rules += s["fired_rules"]
    else:
        for c in [x for x in deps.fired_by_concl if _disease_of(x) == concept and x.split(":")[0] in ("sup", "cue", "rec")]:
            s = deps.summary_for(c)
            sup_roots |= set(s["original_events"])
            sup_rules += s["fired_rules"]
    crit_status = {}
    if spec:
        for l in spec["criteria"] + spec.get("weakening_present", ()):
            crit_status[l] = (_lit_status(r, l), _lit_roots(deps, l))
    dmap = defaultdict(list)
    for d in contradictions(concept, claim, a_dis or {}, r, deps):
        for x in d["source_events"]:
            dmap[x].append(d)
    out = []
    for e in _items(deps):
        p = _p(e)
        rel, cats = [], set()
        st = p.get("b04_status")
        lab = p.get("lab_concept")
        if e.kind in ("LAB", "VITAL") and e.concept.startswith("RAW:") and (e.status != "PRESENT" or (st is not None and st not in OK_STATUS)):
            cats.add("G")
            rel.append({"cat": "G", "why": f"계약 상태 {st or e.status}: {p.get('b04_why') or p.get('why', '')}", "rule": "labresult_b04 계약"})
        for d in dmap.get(e.event_id, []):
            cats.add("D")
            rel.append({"cat": "D", "why": f"{d['claim']} 주장 ↔ {d['observed']}", "rule": d["rule"], "source": d["source"], "limit": d["limit"]})
        if e.event_id in sup_roots:
            cats.add("A")
            rel.append({"cat": "A", "why": "진단 기준 충족 규칙의 원본 근거", "rule": ",".join(sorted(set(sup_rules)))})
        for l, (s, roots) in crit_status.items():
            if e.event_id not in roots:
                continue
            if (s == "ABSENT" and l not in spec.get("weakening_present", ())) or (s == "PRESENT" and l in spec.get("weakening_present", ())):
                cats.add("C")
                rel.append({"cat": "C", "why": f"{E3.CRIT_LABEL.get(l, l)}: {s}(관측 미충족·만성성 미입증 — 배제 아님)", "rule": f"literal {l}"})
            elif s not in ("PRESENT", "ABSENT"):
                cats.add("I")
                rel.append({"cat": "I", "why": f"{E3.CRIT_LABEL.get(l, l)}: {s} — 비교에 필요한 다른 정보 부족", "rule": f"literal {l}"})
        ab = abnormality(e)
        if not registered_disease and "G" not in cats:
            cats.add("F")
            rel.append({"cat": "F", "why": f"현재 진단({concept}) 질병 지식 미등록 — 관계 판단 불가(미설명·모순으로 분류하지 않음)", "rule": None})
        elif "G" not in cats and ab in ("HIGH", "LOW", "POSITIVE"):
            c = comp.get(lab)
            if c and (c["finding"]["direction"] == ab or (ab == "POSITIVE" and c["finding"]["direction"] == "HIGH")):
                cats.add("B")
                lim = "양립 가능 — 이 소견을 현재 진단이 설명한다고 확정하지 않음(원인 판단 아님)"
                if c.get("condition"):
                    g = (a_dis or {}).get("gfr_category") or []
                    lim += f"; 조건: {c['condition']}" + ("" if any(x in ("G4", "G5") for x in g) else " — 현재 G4–G5 확인 안 됨")
                rel.append({"cat": "B", "why": c["label"], "rule": c["id"], "source": c["source"], "limit": lim})
            elif not (cats & {"A", "C", "D", "I"}):
                others = [o for o in _other_registrations(cx, deps, e) if o["disease"] != concept]
                if not registered_disease:
                    cats.add("F")
                    rel.append({"cat": "F", "why": f"현재 진단({concept}) 지식 미등록 — 설명 관계 판단 불가(미설명으로 분류하지 않음)", "rule": None})
                elif others:
                    cats.add("E")
                    rel.append({"cat": "E", "why": f"이상 소견({ab}) — 현재 진단의 등록 지식(기준·양립 목록)에 없음, 다른 질환에 등록된 관계 있음",
                                "rule": ",".join(o["rule"] for o in others), "other_registered": sorted({o["disease"] for o in others}),
                                "limit": "등록 지식 범위 안의 판단 — 다른 질환이 설명한다는 뜻 아님(감별 검토 대상)"})
                else:
                    cats.add("F")
                    rel.append({"cat": "F", "why": f"이상 소견({ab}) — 어떤 질환과의 설명 관계도 등록되지 않음(미설명·모순으로 분류하지 않음)", "rule": None})
        if not cats:
            if ab == "NORMAL" or (e.kind not in ("LAB", "VITAL")):
                cats.add("H")
                rel.append({"cat": "H", "why": "정상 범위·현재 진단 기준과 연결 없음" if ab == "NORMAL" else "현재 진단 기준·양립 목록과 연결 없음", "rule": None})
            else:
                cats.add("I" if ab is None and e.kind in ("LAB", "VITAL") else "H")
                rel.append({"cat": "I" if ab is None else "H", "why": "참고범위 없음 — 정상·이상 판단 불가" if ab is None else "연결 없음", "rule": None})
        primary = next(c for c in PRIORITY if c in cats)
        out.append({"event_id": e.event_id, "concept": e.concept, "value": e.value, "unit": e.unit, "observed_at": e.observed_at.isoformat() if e.observed_at else None,
                    "contract_status": st, "abnormality": ab, "category": primary, "category_label": CAT_LABEL[primary], "all_categories": sorted(cats),
                    "relations": rel, "source_event_key": e.source_event_key})
    return out


def differentials(cx, r, deps, concept, a, active_concepts) -> dict:
    """필요할 때만(요구 §5). 이미 다른 활성 가설이면 후보가 아니라 '공존 검토'로 표시."""
    kn = knowledge()["differential"].get(concept, [])
    dis = a["diseases"]
    cands = []
    for k in kn:
        c = k["candidate"]
        why = None
        if concept == "MM:AKI" and c == "MM:CKD" and (dis["MM:CKD"]["assessment"] == "CHRONICITY_CRITERIA_MET"
                                                       or "BASELINE_OLDER" in str(dis["MM:AKI"]["criteria_applied"]["aki_scr_ge_1_5x_baseline_7d"]["why"])):
            why = "CKD 만성성 기준 충족" if dis["MM:CKD"]["assessment"] == "CHRONICITY_CRITERIA_MET" else "7일보다 오래된 기저치만 있음 — 기저 신기능 이상 가능"
        if concept == "MM:AKI" and c == "MM:AKD" and "BASELINE_OLDER" in str(dis["MM:AKI"]["criteria_applied"]["aki_scr_ge_1_5x_baseline_7d"]["why"]):
            why = "기저치가 7일보다 오래돼 AKI 7일 정의 적용 불가(AKD 개념 검토)"
        if concept == "MM:CKD" and c == "MM:AKI" and (dis["MM:AKI"]["assessment"] == "CRITERIA_MET" or "do:CONSIDER:recent_aki_or_akd" in r["final_actions"]):
            why = "AKI 크레아티닌 기준 충족(급성 변화)" if dis["MM:AKI"]["assessment"] == "CRITERIA_MET" else "신장 표지 이상의 만성성 미입증(C30)"
        if concept == "MM:CKD" and c == "MM:AKD" and "do:CONSIDER:recent_aki_or_akd" in r["final_actions"]:
            why = "신장 표지 이상의 만성성 미입증(C30 — 최근 AKI·AKD 고려)"
        if not why:
            continue
        if c in active_concepts:
            cands.append({"candidate": c, "status": "ALREADY_ACTIVE_HYPOTHESIS(공존 검토)", "why": why, "coexistence_possible": k["coexistence"], "source": k["source"]})
            continue
        sup = deps.summary_for("state:MM:CKD_PRESENT" if c == "MM:CKD" else "state:MM:AKI_CRITERIA_MET") if c in ("MM:CKD", "MM:AKI") else {"original_events": []}
        dist = {"MM:CKD": "만성성(≥3개월 지속 eGFR<60 또는 ACR≥30) — AKI 는 48시간·7일 안 변화",
                "MM:AKI": "48시간 ≥0.3 mg/dL 또는 7일 안 ≥1.5배 — CKD 는 ≥3개월 지속",
                "MM:AKD": "AKI 정의 밖의 ≤3개월 신기능 이상(지식 등록만 — 실행 규칙 없음)"}[c]
        unk = dis[c]["unknown"] if c in dis else ["AKD 판정 규칙 미구현(등록만)"]
        cands.append({"candidate": c, "status": "CANDIDATE", "why": why, "supporting_findings": sup.get("original_events", []),
                      "distinguishing": dist, "unknown_information": unk, "coexistence_possible": k["coexistence"],
                      "evaluable_scope": "EXECUTABLE" if k.get("executable", True) else "REGISTERED_ONLY(실행 규칙 없음 — 존재 판단 불가)",
                      "source": k["source"]})
    real = [x for x in cands if x["status"] == "CANDIDATE"]
    return {"candidates": real[:3], "coexistence_reviews": [x for x in cands if x["status"] != "CANDIDATE"],
            "limit": (f"후보 {len(real)}개 중 3개만 표시" if len(real) > 3 else None),
            "knowledge_scope": "등록된 감별 관계만(AKI↔CKD·AKD) — 등록 밖 질환은 후보를 만들지 않음" if kn else f"{concept} 감별 지식 미등록 — 후보 없음(지식 부족, 후보 없음 ≠ 감별 불필요)"}


def info_needs(cx, r, deps, concept, a, diff, contrast_rows) -> dict:
    """미확인 정보(요구 §6) — 목적별 분리, 이미 확보된 정보는 다시 권고하지 않음."""
    dis = a["diseases"].get(concept)
    present = {e.concept for e in deps.events.values() if e.status == "PRESENT" and _p(e).get("b04_status") in OK_STATUS + (None,)}
    need = {"criteria": [], "differential": [], "severity": [], "interpretation": [], "cause": [], "safety": []}
    dropped = []

    def add(k, item, concept_needed=None):
        if concept_needed and concept_needed in present:
            dropped.append({"purpose": k, "item": item, "reason": f"이미 확보: {concept_needed}"})
            return
        if item not in [x["item"] for x in need[k]]:
            need[k].append({"item": item, "needed_concept": concept_needed})
    if dis:
        met = dis.get("assessment") in ("CRITERIA_MET", "CHRONICITY_CRITERIA_MET")
        for u in dis.get("unknown", []):
            if met and "소변량" not in u and "UACR" not in u:
                dropped.append({"purpose": "criteria", "item": u, "reason": "존재 기준 이미 충족 — 다른(대체) 기준 확인은 존재 판단에 불필요"})
                continue
            add("criteria" if not met else "severity", u, "RAW:UACR" if "UACR" in u else ("RAW:URINE_OUTPUT" if "소변량" in u else None))
        for x in dis.get("further_info", []):
            if x.startswith("do:ORDER_TEST:urine_albumin"):
                add("criteria", x, "RAW:UACR")
            elif not x.startswith("do:"):
                add("criteria", x)
        sev = dis.get("severity") or {}
        for x in sev.get("may_be_higher_due_to_unknown", []):
            add("severity", f"더 높은 병기 가능 — 미확인: {x}")
        for x in dis.get("staging_withheld", []):
            add("severity", x)
        for c in dis.get("cause_evaluation_candidates", []):
            add("cause", f"{c['test']} — 필요: {c['needs']}")
    for d in diff["candidates"]:
        for u in d["unknown_information"]:
            add("differential", f"{d['candidate']}: {u}")
    for row in contrast_rows:
        if row["category"] == "G":
            add("interpretation", f"{row['event_id']}({row['concept']}): {row['relations'][0]['why']} — 원 기록의 단위·방법·검체 확인")
    for k, ev in sorted((r["_result"].rule_evals or {}).items()):
        if k[0] == "renal_safety_b03" and ev.firing != "FIRED" and ev.missing:
            rr = cx.b03_rules[k]
            trig = rr.premises[0] if rr.premises else None          # 첫 전제 = 안전성 검토 계기(조영 예정 등). 계기가 기록된 경우만 나머지 미확인을 권고
            if trig and r["_record"].fact(trig).value == "TRUE":
                add("safety", f"{k[0]}:{k[1]}({trig}) 평가에 필요: {[m for m in ev.missing if m != trig]}")
    return {**need, "dropped_already_available": dropped, "note": "필요성과 이유만 — 질문·검사 우선순위 최적화는 BASE-06"}


def safety(cx, r, a) -> dict:
    acts = r["final_actions"]
    fired = {f"{k[0]}:{k[1]}": k for k, ev in (r["_result"].rule_evals or {}).items() if ev.firing == "FIRED"}
    rows = []
    for rid, k in sorted(fired.items()):
        if k not in cx.b03_rules:              # BASE-06 D9: 행동 온톨로지 제약 규칙(모듈 규칙 사전 밖) 제외
            continue
        rr = cx.b03_rules[k]
        c = rr.conclusion
        if k[0] == "renal_safety_b03" or c.startswith(("-do:", "do:REVIEW")) or "metformin" in c:
            s = rr.src()
            rows.append({"rule": rid, "action": c, "engine_status": acts.get(c), "source": {"id": s.get("id"), "location": s.get("location")}})
    return {"items": rows, "separate_from_diagnosis": True,
            "policy": "검토 권고만 — 투약 중단·용량 변경·치료 시행을 자동 결정하지 않음. 현재 잠정 진단의 타당성과 별개로 표시"}


def review(cx, r, wds, T) -> dict:
    a = r["assessment"]
    deps = ED.Deps(cx, r)
    act = [h for h in a["physician_hypotheses"] if h["in_engine_at_T"]]
    import hypothesis as H
    ur_ids = {u["id"] for u in r.get("wd_unregistered", [])}
    ur_act = {h.assertion_id for h in H.active_hypotheses_at([h for h in wds if h.assertion_id in ur_ids], T)[0]}
    act += [{"id": u["id"], "label": u["label"], "concept": u["concept"], "action": u["action"], "asserted_at": u["asserted_at"], "in_engine_at_T": False,
             "unregistered": True} for u in r.get("wd_unregistered", []) if u["id"] in ur_act]
    active_concepts = {h["concept"] for h in act}
    out = {"version": REVIEW_VERSION, "as_of": T.isoformat(), "kb": r.get("kb_key"), "reviews": [], "inactive_hypotheses": [h for h in a["physician_hypotheses"] if not h["in_engine_at_T"] and h["asserted_at"] <= T.isoformat()
                                                       and not any(x[1] == "ENTERED_AFTER_AS_OF" for x in h.get("skipped", []))],   # 미래 입력 가설은 목록에도 넣지 않음(누출 방지)
           "self_support_violations": deps.self_support_violations(), "hypothesis_derived_states": deps.hypothesis_derived_states()}
    for h in act:
        concept = h["concept"]
        claim = label_claim(h["label"])
        dis = a["diseases"].get(concept)
        rows = contrast(cx, r, deps, concept, dis, claim)
        diff = differentials(cx, r, deps, concept, a, active_concepts) if concept in DISEASE else {"candidates": [], "coexistence_reviews": [], "limit": None,
                                                                                               "knowledge_scope": f"{concept} 감별 지식 미등록 — 후보 없음"}
        by = defaultdict(list)
        for x in rows:
            by[x["category"]].append(x["event_id"])
        blk = {"hypothesis_id": h["id"], "label": h["label"], "concept": concept, "claimed_attributes": {k: v for k, v in claim.items() if k != "concept"},
               "hypothesis_role": "검토 대상 선택(근거 아님) — 의사 가설은 자기 자신을 지지하지 않음"}
        if dis is not None:
            crit = dis["criteria_applied"]
            blk.update({
                "knowledge_status": "REGISTERED_EXECUTABLE",
                "existence": {"status": dis["assessment"], "criteria_met_is_not_confirmed_diagnosis": True,
                              "not_met_is_not_exclusion": "배제 아님" in dis["assessment"] or dis["assessment"].startswith("CRITERIA_NOT_MET")},
                "activity": ("CURRENT_EPISODE(판단 시점 7일 평가 창 안 지표 측정에서 충족)" if concept == "MM:AKI" and dis["assessment"] == "CRITERIA_MET"
                             else "CHRONIC_PRESENT(만성 — 활성 상태 개념 적용 안 함)" if concept == "MM:CKD" and dis["assessment"] == "CHRONICITY_CRITERIA_MET" else "NOT_DETERMINED"),
                "criteria_defined": [{"literal": l, "label": v.get("label"), "status": v["status"], "why": v["why"]} for l, v in crit.items()],
                "criteria_met": [l for l, v in crit.items() if v["status"] == "PRESENT"],
                "criteria_not_met_observed": [l for l, v in crit.items() if v["status"] == "ABSENT"],
                "criteria_unconfirmed": [l for l, v in crit.items() if v["status"] not in ("PRESENT", "ABSENT")],
                "supporting": [deps.summary_for(c) for c in DISEASE[concept]["support"] if deps.fired_by_concl.get(c)] if concept in DISEASE else [],
                "weakening": [x for x in rows if x["category"] == "C"],
                "contradicting": contradictions(concept, claim, dis, r, deps),
                "subtype_severity": {k: dis.get(k) for k in ("severity", "gfr_category", "albuminuria_category", "staging_withheld") if k in dis},
                "rule_sources": dis.get("rule_sources", []),
                "engine_decision": dis.get("engine_decision")})
        else:
            mod_known = any(_disease_of(rr.conclusion) == concept for rr in cx.b03_rules.values())
            blk.update({"knowledge_status": "MODULE_RULES_ONLY(진단 기준 검토 표 미구현)" if mod_known else "NOT_REGISTERED(질병 지식 없음 — 평가 불가, 반박 아님)",
                        "existence": {"status": "NOT_EVALUABLE", "criteria_met_is_not_confirmed_diagnosis": True, "not_met_is_not_exclusion": True},
                        "criteria_defined": [], "criteria_met": [], "criteria_not_met_observed": [], "criteria_unconfirmed": ["질병 지식 미등록"],
                        "supporting": [], "weakening": [], "contradicting": [], "subtype_severity": {}, "rule_sources": []})
        blk.update({"findings": rows, "findings_by_category": {c: by.get(c, []) for c in PRIORITY},
                    "compatible": [x for x in rows if x["category"] == "B"], "unexplained": [x for x in rows if x["category"] == "E"],
                    "not_evaluable": [x for x in rows if x["category"] in ("F", "G", "I")],
                    "differential": diff, "info_needs": info_needs(cx, r, deps, concept, a, diff, rows)})
        out["reviews"].append(blk)
    out["safety"] = safety(cx, r, a)
    out["patient_record_fingerprint"] = sorted((e.event_id, e.concept, str(e.value), e.status) for e in deps.events.values() if deps.node_kind[e.event_id] == "ORIGINAL")
    out["_deps"] = deps
    return out

"""BASE-04 전체 경로(새 엔진 없음 — BASE-02 bridge.run_engine 의 연결점만 사용):

 환자 의료정보·검사(R1EvidenceV2 + 사건) → 통합(merge, 시점 반영) → [pre_normalize] 검사 결과 계약: 값·단위·방법·검체 검증, 표준 단위(labresult_b04)
 → [egfr_fn] 정규화 크레아티닌으로 eGFR 계산(lib_07) → 02B KG → md04 사건(의사 가설 = 입력 시각 부여, G4) → P2(R2 시간 정책: 가용·정정·철회)
 → [post_interpret] renal_interp(BASE-03, 결함 수정본) + lab_interp_b04 → EF.evaluate(K_B04, 04B-B0) → assess(근거 출력 + 원본 사건 추적)
K_B04 = K_B03(04A K1 + ckd04a 확장 + aki_b03 + renal_safety_b03) + lab_rules_b04(aki_b03·ckd04a 추가 규칙).
"""
from __future__ import annotations

from collections import Counter, defaultdict

import b04paths  # noqa: F401
import engine_b03 as E3
import kmod_v2 as KM
import lab_interp_b04 as LI
import labresult_b04 as LR
import renal_interp as RI
import yaml
import egfr_b04 as EG

KNOW = b04paths.HERE / "knowledge"
if str(KNOW / "sources_b04.yaml") not in map(str, KM.EXTRA_SOURCE_FILES):
    KM.EXTRA_SOURCE_FILES.append(KNOW / "sources_b04.yaml")


def doc_b04():
    return yaml.safe_load((KNOW / "lab_rules_b04.yaml").read_text(encoding="utf-8"))


EVIDENCE_ONLY_PREFIX = ("expl:", "sup:", "cue:", "rec:", "weak:")     # 진단 지지·소견 원인 설명 결론


def separate_hypothesis_states(mods):
    """BASE-04 §6(MIG-R010 검토) 최소 수정: 의사·실험 가설 규칙(전제 hyp:*)으로'만' 만들어지는 상태 literal 을, 진단 지지·소견 원인 설명 규칙
    (expl·sup·cue·rec·weak 결론)의 전제·조건에서 '근거 기반 상태'(<상태>:EVIDENCE_BASED — 가설 경로로는 만들어지지 않음)로 바꾼다.
    감별 검사 권고(do:)·중증도(sev:)·위험 맥락(risk:) 규칙은 그대로(가설로 검토 대상을 고르는 용도 — 지지 아님). 원 규칙 id 유지, 바꾼 내역 반환."""
    from dataclasses import replace as _rp
    rules = [r for m in mods for r in m.rules]
    hyp_states = {r.conclusion for r in rules if any(x.lstrip("-").startswith("hyp:") for x in r.premises + r.conditions) and r.conclusion.startswith("state:")}
    only_hyp = {s for s in hyp_states if all(any(x.lstrip("-").startswith("hyp:") for x in r.premises + r.conditions) for r in rules if r.conclusion == s)}
    changed, out = [], []
    for m in mods:
        new_rules = []
        for r in m.rules:
            if r.conclusion.startswith(EVIDENCE_ONLY_PREFIX) and only_hyp & set(r.premises + r.conditions):
                sub = lambda xs: tuple(f"{x}:EVIDENCE_BASED" if x in only_hyp else x for x in xs)   # noqa: E731
                r = _rp(r, premises=sub(r.premises), conditions=sub(r.conditions))
                changed.append((m.module_id, r.rule_id, sorted(only_hyp & set(x.removesuffix(":EVIDENCE_BASED") for x in r.premises + r.conditions))))
            new_rules.append(r)
        out.append(_rp(m, rules=new_rules) if new_rules != list(m.rules) else m)
    return out, {"hypothesis_only_states": sorted(only_hyp), "rules_changed": changed}


def context():
    from md04a import labs as LB
    cx = E3.context()
    d = doc_b04()
    KM.validate(d)
    mods = KM.extend(cx.b03_modules, d) + KM.new_modules(d)
    mods, cx.hyp_state_separation = separate_hypothesis_states(mods)
    cx.K["K_B04"] = cx._kb(mods, {"labs_spec": LB.spec()})
    cx.b04_modules = mods
    cx.b03_rules_orig = dict(cx.b03_rules)
    cx.b03_rules = {(r.module_id, r.rule_id): r for m in mods for r in m.rules}
    return cx


def pre_normalize(labs):
    out, rep = [], []
    for e in labs:
        ne, lr = LR.normalize_event(e)
        out.append(ne)
        if lr is not None:
            rep.append({"event_id": lr.event_id, "concept": lr.concept_id, "status": lr.status, "flags": list(lr.flags), "why": list(lr.why),
                        "value_raw": lr.value_raw, "unit_raw": lr.unit_raw, "value_std": lr.value_std, "unit_std": lr.unit_std, "conversion": lr.conversion})
    return out, rep


def run(cx, *, patient_key, T, evidences=(), lab_events=(), working_diagnoses=(), demographics=None, encounter_key=None, kb_key="K_B04", **bridge_kw):
    def post(rv, t):
        a, au = RI.interpret(rv, t)
        b, bu = LI.interpret(rv, t, demographics)
        au.b04 = bu
        return list(a) + list(b), au
    r = E3.B.run_engine(cx, patient_key=patient_key, T=T, evidences=list(evidences), lab_events=list(lab_events), working_diagnoses=list(working_diagnoses),
                        demographics_for_egfr=demographics, encounter_key=encounter_key, kb_key=kb_key, post_interpret=post,
                        egfr_fn=EG.egfr_events, pre_normalize=pre_normalize, **bridge_kw)
    r["assessment"] = E3.assess(cx, r, list(working_diagnoses), T, demographics)
    r["assessment"]["b04"] = assess_b04(cx, r, working_diagnoses, T)
    return r


def assess_b04(cx, r, wds, T):
    b, rec, au = r["_result"], r["_record"], r["extra_report"]
    bu = getattr(au, "b04", {}) or {}
    fired = {k: e for k, e in (b.rule_evals or {}).items() if e.firing == "FIRED"}
    rules = cx.b03_rules
    lit_parents = {}
    for e in rec.events:
        if str(e.event_id).startswith(("B03:", "B04:", "INT:", "TIME:")):
            lit_parents[e.concept] = [x for x in str(dict(e.provenance or ()).get("parents", dict(e.provenance or ()).get("interpretation_of", ""))).split(",") if x]
    derived_parents = {e.event_id: [x for x in str(dict(e.provenance or ()).get("parents", "")).split(",") if x]
                       for e in rec.events if dict(e.provenance or ()).get("derived")}
    # 원본 검사 사건별 6단계(요구 §14)
    layers = {}
    norm = {x["event_id"]: x for x in (r.get("lab_normalization") or [])}
    for e in rec.events:
        if e.kind not in ("LAB", "VITAL") or not e.concept.startswith("RAW:"):
            continue
        p = dict(e.provenance or ())
        # BASE-05 D6 수정: 사건 ID 부분 문자열 비교(any(e.event_id in str(x)…) → 'G_c1' 이 'G_c10:raw' 에 걸림) 대신 정확한 ID 의 부모 사슬(파생 eGFR → 원 크레아티닌)
        used_lits = sorted(l for l, ps in lit_parents.items() if e.event_id in _exact_ancestors(ps, derived_parents))
        cons = sorted(f"{k[0]}:{k[1]}" for k in fired if k in rules and any(x.lstrip("-") in used_lits for x in rules[k].premises + rules[k].conditions + rules[k].exceptions))
        decision = [c for c in cons if rules[tuple(c.split(":", 1))].conclusion.startswith(("state:", "sup:", "cue:", "rec:", "weak:"))]
        safety = [c for c in cons if c.startswith("renal_safety_b03") or rules[tuple(c.split(":", 1))].conclusion.lstrip("-").startswith(("do:REVIEW", "do:CONSIDER:metabolic"))]
        layers[e.event_id] = {"concept": e.concept, "preserved_raw": {"value_raw": p.get("value_raw", e.value), "unit_raw": p.get("unit_raw", e.unit)},
                              "standard_linked": p.get("lab_concept") is not None and p.get("b04_status") not in (None, "UNINTERPRETABLE") or False,
                              "contract_status": p.get("b04_status", "NOT_NORMALIZED"), "interpretable": e.status == "PRESENT" and p.get("b04_status") in ("RESULTED", "QUALITATIVE"),
                              "interp_literals": used_lits, "consumed_by_rules": cons, "contributed_to_decision": decision, "contributed_to_safety": safety}
    summ = Counter()
    for v in layers.values():
        summ["n_raw_lab_events"] += 1
        summ["preserved"] += 1
        summ["standard_linked"] += bool(v["standard_linked"])
        summ["interpretable"] += bool(v["interpretable"])
        summ["consumed_by_rule"] += bool(v["consumed_by_rules"])
        summ["contributed_to_decision"] += bool(v["contributed_to_decision"])
        summ["contributed_to_safety"] += bool(v["contributed_to_safety"])
    h = rec.fact("hyp:MM:AKI"), rec.fact("hyp:MM:CKD"), rec.fact("hyp:MM:PE")
    return {"lab_normalization": list(norm.values()), "evidence_layers": layers, "evidence_layer_summary": dict(summ),
            "b04_literals": bu.get("literals"), "status_counts": bu.get("status_counts"), "patterns": bu.get("patterns"), "retro": bu.get("retro"),
            "egfr_selection": au.series.get("egfr_selection") if au else None,
            "hypothesis_engine_facts": {"hyp:MM:AKI": h[0].value, "hyp:MM:CKD": h[1].value, "hyp:MM:PE": h[2].value},
            "hypotheses_timed": r.get("hypotheses_timed"),
            # BASE-06 D9 수정: 행동 온톨로지 제약 규칙(ONT-REQ-…)처럼 모듈 규칙 사전에 없는 발화 키는 건너뜀(이전: KeyError — 메트포르민 복용 표지 입력 시 중단)
            "aki_retrospective": [f"{k[0]}:{k[1]}" for k in fired if k in rules and rules[k].conclusion == "state:MM:AKI_CRITERIA_MET_RETROSPECTIVE"],
            "b04_actions": sorted({rules[k].conclusion for k in fired if k in rules and k[1] in ("L01", "L02", "L03")})}


def _exact_ancestors(ids, derived_parents):
    """BASE-05: 정확히 일치하는 ID 만 따라 부모 사슬 전체(자기 포함)."""
    seen, stack = set(), list(ids)
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        stack += derived_parents.get(x, [])
    return seen


def k_in(rules, fired):
    return all(k in rules for k in fired)

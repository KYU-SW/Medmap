"""BASE-03 실행 경로 = BASE-02 연결 경로(bridge.run_engine) + 지식 묶음 K_B03 + 신기능 해석 확장. 새 엔진·새 환자 그래프 없음.

  의사 잠정 진단(WorkingDiagnosis) + 환자 의료정보(R1EvidenceV2 + 검사 사건)
  → bridge.run_engine: 통합(merge, 시점 반영) → 03A-R1 convert_case → 02B build_patient_kg → md04 사건 → P2.interpret(R2 시간 정책)
  → renal_interp.interpret(post_interpret 연결점) → P2.interpret 재실행 → EF.evaluate(K_B03, 04B-B0)
  → assess(): 진단 근거 출력(지지·미충족·미확인·중증도·감별·추가 확인·출처·원본 사건)
K_B03 = 04A K1 모듈(copd·pe 확장·ckd04a·t2d04a) 중 ckd04a 만 v2 확장 + 새 모듈 aki_b03·renal_safety_b03. 기존 모듈 규칙은 그대로.
"""
from __future__ import annotations

from collections import defaultdict

import b03paths  # noqa: F401
import bridge as B
import kmod_v2 as KM
import renal_interp as RI

AKI_LITS = ("aki_scr_rise_ge_0_3_48h", "aki_scr_ge_1_5x_baseline_7d", "aki_uo_lt_0_5_6h")
STAGE_RAISERS = {2: ("aki_scr_stage_ge_2", "aki_uo_lt_0_5_12h"), 3: ("aki_scr_stage_ge_3", "aki_scr_ge_4_0", "krt_initiated", "aki_uo_lt_0_3_24h", "aki_uo_anuria_12h")}
CRIT_LABEL = {"aki_scr_rise_ge_0_3_48h": "SCr 48시간 안 ≥0.3 mg/dL 상승", "aki_scr_ge_1_5x_baseline_7d": "SCr 7일 안 기저치 대비 ≥1.5배",
              "aki_uo_lt_0_5_6h": "소변량 <0.5 mL/kg/h 6시간", "aki_scr_stage_ge_2": "SCr 기저치 대비 ≥2.0배", "aki_scr_stage_ge_3": "SCr 기저치 대비 ≥3.0배",
              "aki_scr_ge_4_0": "SCr ≥4.0 mg/dL(상승 동반)", "aki_uo_lt_0_5_12h": "소변량 <0.5 mL/kg/h ≥12시간", "aki_uo_lt_0_3_24h": "소변량 <0.3 mL/kg/h ≥24시간",
              "aki_uo_anuria_12h": "무뇨 ≥12시간", "krt_initiated": "신대체요법 시작", "egfr_persistent_lt_60_ge_3mo": "eGFR <60 ≥3개월 지속",
              "acr_ge_30_mg_g_persistent_ge_3mo": "ACR ≥30 mg/g ≥3개월 지속", "dx_ckd": "판단 시점 이전 CKD 진단 기록",
              "kidney_marker_abnormal_chronicity_unproven": "신장 표지 이상 — 만성성 미입증", "scr_not_steady_state": "크레아티닌 비정상 상태"}


def context():
    from md04.adapter03a import module_from_03a
    from md04a import labs as LB, loader as LD
    from ontology.store import load_module
    cx = B.context()
    if "base03_renal" not in cx.store03.modules:
        load_module(cx.store03, KM.KNOW / "renal_concepts_02b.yaml")
    base = [module_from_03a(cx.store03, mi) for mi in cx.mis]
    k1 = LD.k0_k1(list(base))["K1"]
    mods = KM.extend(k1) + KM.new_modules()
    cx.K["K_B03"] = cx._kb(mods, {"labs_spec": LB.spec()})
    cx.b03_modules = mods
    cx.k1_modules = k1
    cx.b03_rules = {(r.module_id, r.rule_id): r for m in mods for r in m.rules}
    return cx


def run(cx, *, patient_key, T, evidences=(), lab_events=(), working_diagnoses=(), demographics=None, encounter_key=None):
    r = B.run_engine(cx, patient_key=patient_key, T=T, evidences=list(evidences), lab_events=list(lab_events), working_diagnoses=list(working_diagnoses),
                     demographics_for_egfr=demographics, encounter_key=encounter_key, kb_key="K_B03",
                     post_interpret=lambda rv, t: RI.interpret(rv, t))
    r["assessment"] = assess(cx, r, list(working_diagnoses), T, demographics)
    return r


def _fact(rec, lit):
    f = rec.fact(lit)
    return f.value, f.reason


def _derived_true(b, lit):
    return [k for k, e in (b.rule_evals or {}).items() if e.firing == "FIRED" and _concl(k) == lit]


_RULES = {}


def _concl(k):
    return _RULES[k].conclusion if k in _RULES else None


def _src(cx, k):
    r = cx.b03_rules.get(k)
    if r is None:
        return None
    s = r.src()
    return {"rule": f"{k[0]}:{k[1]}", "source_id": s.get("id"), "location": s.get("location")}


def assess(cx, r, wds, T, demo):
    """진단 근거 출력(보고 층 — 판단을 새로 만들지 않고 엔진·해석 결과를 정리)."""
    _RULES.update(cx.b03_rules)
    b, rec, au = r["_result"], r["_record"], r["extra_report"]
    lits = au.literals if au else {}
    fired = {k for k, e in (b.rule_evals or {}).items() if e.firing == "FIRED"}

    def st(lit):
        if lit in lits:
            return lits[lit][0], lits[lit][1]
        v, why = _fact(rec, lit)
        return {"TRUE": "PRESENT", "FALSE": "ABSENT"}.get(v, "UNKNOWN"), why

    def fired_concl(c):
        return sorted(f"{k[0]}:{k[1]}" for k in fired if _concl(k) == c)

    out = {"as_of": T.isoformat(), "physician_hypotheses": [], "diseases": {}}
    act_ids = {h for h in r["hypotheses_in_record"]}
    import hypothesis as H
    act_now = {h.assertion_id for h in H.active_hypotheses_at(list(wds), T)[0]} - {s[0] for s in r["wd_skipped"]}
    for h in wds:
        out["physician_hypotheses"].append({"id": h.assertion_id, "label": h.diagnosis_label, "concept": h.concept_id, "action": h.action,
                                            "asserted_at": h.asserted_at.isoformat(),
                                            "in_engine_at_T": h.assertion_id in act_now and h.is_physician_hypothesis and f"hyp:{h.concept_id}|PHYSICIAN" in act_ids,
                                            "skipped": [s for s in r["wd_skipped"] if s[0] == h.assertion_id],
                                            "role": "검토 대상 가설(진단 근거로 쓰지 않음)"})
    # ── AKI ──
    met = fired_concl("state:MM:AKI_CRITERIA_MET")
    crit = {l: dict(zip(("status", "why"), st(l)), label=CRIT_LABEL[l]) for l in AKI_LITS}
    stage = max([n for n in (1, 2, 3) if fired_concl(f"state:MM:AKI_STAGE_GE_{n}")] or [0])
    higher_possible = [l for n, ls in STAGE_RAISERS.items() if n > stage for l in ls if st(l)[0] not in ("ABSENT",)] if met else []
    sts = [c["status"] for c in crit.values()]
    if met:
        label = "CRITERIA_MET"
    elif all(s == "ABSENT" for s in sts):
        label = "CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님)"
    elif "ABSENT" in sts:
        label = "OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN(배제 아님)"
    else:
        label = "INSUFFICIENT_DATA"
    aki_missing = [f"{CRIT_LABEL[l]}: {c['why']}" for l, c in crit.items() if c["status"] not in ("PRESENT", "ABSENT")]
    if au and ("UO_NOT_AVAILABLE",) in au.issues:
        aki_missing.append("소변량 기록 없음(정상으로 가정하지 않음)")
    if demo and demo.get("age") is not None and demo["age"] < 18:
        aki_missing.append("소아(<18세): 3단계 eGFR 기준 미구현 — 적용 대상 밖")
    acts = {k: v for k, v in (b.final_actions or {}).items()}
    aki_rules = [k for k in fired if k[0] == "aki_b03"]
    out["diseases"]["MM:AKI"] = {
        "assessment": label, "engine_decision": r["decisions"].get("aki_b03"),
        "criteria_applied": crit,
        "supporting": [{"criterion": CRIT_LABEL[l], "why": lits[l][1], "source_events": lits[l][2]} for l in AKI_LITS if crit[l]["status"] == "PRESENT"],
        "not_met_observed": [{"criterion": CRIT_LABEL[l], "why": lits[l][1]} for l in AKI_LITS if crit[l]["status"] == "ABSENT"],
        "unknown": aki_missing,
        "severity": {"stage_at_least": stage or None, "may_be_higher_due_to_unknown": [CRIT_LABEL.get(l, l) for l in higher_possible],
                     "per_criterion": {l: st(l)[0] for ls in STAGE_RAISERS.values() for l in ls}},
        "risk_context": fired_concl("risk:MM:AKI"),
        "other_conditions_to_review": ["MM:CKD(공존 가능 — KDIGO 2012 p.30)", "AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28)"] if (met or "UNCERTAIN" in sts) else [],
        "further_info": sorted(a for a in acts if a.split(":")[-1] and any(_concl(k) == a for k in aki_rules)) + (
            ["기저 크레아티닌(측정값) 확인"] if "NO_MEASURED_BASELINE" in crit["aki_scr_ge_1_5x_baseline_7d"]["why"] or "BASELINE_OLDER" in crit["aki_scr_ge_1_5x_baseline_7d"]["why"] else []) + (
            ["소변량·체중 기록 확인"] if any("소변량" in m for m in aki_missing) or "WEIGHT_MISSING" in str(crit["aki_uo_lt_0_5_6h"]) else []),
        "rule_sources": [s for s in (_src(cx, k) for k in sorted(aki_rules)) if s],
        "cause_evaluation_candidates": [{"rule": f"{k[0]}:{k[1]}", "test": _concl(k), "status": e.activation, "needs": list(e.missing) or [e.reason]}
                                        for k, e in sorted((b.rule_evals or {}).items()) if k[0] == "aki_b03" and k[1] in ("A21", "A22", "A23") and e.firing != "FIRED"] if met else [],
    }
    # ── CKD ──
    ckd_present = fired_concl("state:MM:CKD_PRESENT")
    g = [c.split("_")[-1] for c in (f"state:MM:CKD_{x}" for x in ("G1", "G2", "G3a", "G3b", "G4", "G5")) if fired_concl(c)]
    a = [c.split("_")[-1] for c in (f"state:MM:CKD_{x}" for x in ("A1", "A2", "A3")) if fired_concl(c)]
    pers = {l: dict(zip(("status", "why"), st(l))) for l in ("egfr_persistent_lt_60_ge_3mo", "acr_ge_30_mg_g_persistent_ge_3mo", "dx_ckd")}
    unpr = st("kidney_marker_abnormal_chronicity_unproven")
    stale_egfr = bool(au) and any(x[0] == "NEWER_SCR_WITHOUT_EGFR" for x in au.issues)
    if ckd_present:
        clabel = "CHRONICITY_CRITERIA_MET"
    elif stale_egfr:
        clabel = "INSUFFICIENT_DATA(최신 크레아티닌의 eGFR 없음 — 이전 eGFR 로 미충족 판정하지 않음)"
    elif unpr[0] == "PRESENT":
        clabel = "ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함)"
    elif any(v["status"] == "ABSENT" for v in pers.values()):
        clabel = "CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님)"
    else:
        clabel = "INSUFFICIENT_DATA"
    ckd_rules = [k for k in fired if k[0] == "ckd04a"]
    ns = st("scr_not_steady_state")
    out["diseases"]["MM:CKD"] = {
        "assessment": clabel, "engine_decision": r["decisions"].get("ckd04a"),
        "criteria_applied": {l: dict(v, label=CRIT_LABEL[l]) for l, v in pers.items()},
        "supporting": [f"{k[0]}:{k[1]}" for k in sorted(ckd_rules) if _concl(k) == "state:MM:CKD_PRESENT"],
        "gfr_category": g, "albuminuria_category": a,
        "staging_withheld": (["G 범주 보류: 크레아티닌 비정상 상태(" + ns[0] + ":" + str(ns[1]) + ") — KDIGO 2024 pdf 61"] if (ckd_present and not g) else []),
        "egfr_source": (au.series.get("egfr_reported_vs_calculated") if au else None),
        "unknown": [f"{CRIT_LABEL[l]}: {v['why']}" for l, v in pers.items() if v["status"] not in ("PRESENT", "ABSENT")] + (["UACR 결과 없음"] if st("uacr_result_available")[0] == "ABSENT" else []) + (
            ["최신 크레아티닌의 eGFR 미계산(단위 μmol/L 등 — 기존 계산기 mg/dL 전용)"] if stale_egfr else []),
        "other_conditions_to_review": (["최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)"] if fired_concl("do:CONSIDER:recent_aki_or_akd") else []),
        "further_info": sorted(a2 for a2 in acts if any(_concl(k) == a2 for k in ckd_rules)),
        "rule_sources": [s for s in (_src(cx, k) for k in sorted(ckd_rules)) if s],
    }
    saf = [k for k in fired if k[0] == "renal_safety_b03"]
    out["safety"] = {"actions": {a3: acts.get(a3) for a3 in sorted({_concl(k) for k in saf})}, "rule_sources": [s for s in (_src(cx, k) for k in sorted(saf)) if s]}
    out["interp_literals"] = {k: v[:2] for k, v in lits.items()}
    out["interp_issues"] = [list(map(str, x)) for x in (au.issues if au else [])]
    out["baseline_used"] = au.baseline if au else {}
    return out

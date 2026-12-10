"""BASE-05 실행 경로 = BASE-04 경로(bridge.run_engine + 04B-B0 엔진) 그대로 + 세 가지 연결점만:
  ① 지식 묶음 K_B05 = K_B04 의 같은 모듈 목록에 hyp_guard_b05.guard(가설 차단 강화 — 간접 경로·sev·risk 포함) 적용
  ② 검사 카탈로그 b05(실데이터 표기 반영) — labresult_b04 의 시험용 카탈로그 쌓기(_OVERRIDE) 경로로 적용(b04 원본·동결 파일 수정 없음)
  ③ 해석 후처리: eGFR 보고 하한('>60')을 '<60 아님'으로만 반영(interp_b05.egfr_lower_bound) — G1·G2 는 구분하지 않음
새 추론 엔진·새 환자 그래프 없음. 진단 검토 출력은 dx_review_b05(보고 층)가 이 결과를 정리한다."""
from __future__ import annotations

from dataclasses import replace

import b05paths  # noqa: F401
import engine_b03 as E3
import engine_b04 as E4
import egfr_b04 as EG
import hyp_guard_b05 as HG
import interp_b05 as IB
import kmod_v2 as KM
import lab_interp_b04 as LI
import labresult_b04 as LR
import renal_interp as RI

CATALOG_B05 = b05paths.HERE / "knowledge" / "lab_catalog_b05.yaml"


def use_catalog_b05():
    cat = LR.load_catalog(CATALOG_B05)
    if not (LR._OVERRIDE and LR._OVERRIDE[-1].get("version") == cat["version"]):
        LR._OVERRIDE.append(cat)
    return cat


def context(*, missing_unit_policy: bool | None = None, extra_modules=()):
    """extra_modules: 시험용 추가 모듈(C15 간접 자기 지지 시험 전용) — K_B04·K_B05 양쪽에 같은 방식으로 넣어 차단 차이만 비교."""
    from md04a import labs as LB
    use_catalog_b05()
    cx = E3.context()
    d = E4.doc_b04()
    KM.validate(d)
    raw = KM.extend(cx.b03_modules, d) + KM.new_modules(d) + list(extra_modules)
    b04_mods, cx.hyp_state_separation = E4.separate_hypothesis_states(raw)
    cx.K["K_B04"] = cx._kb(b04_mods, {"labs_spec": LB.spec()})
    mods, cx.hyp_guard_b05 = HG.guard(raw)
    cx.K["K_B05"] = cx._kb(mods, {"labs_spec": LB.spec()})
    cx.b04_modules, cx.b05_modules = b04_mods, mods
    cx.b03_rules_orig = dict(cx.b03_rules)
    cx.b03_rules = {(r.module_id, r.rule_id): r for m in mods for r in m.rules}
    cx.rules_by_kb = {"K_B04": {(r.module_id, r.rule_id): r for m in b04_mods for r in m.rules}, "K_B05": dict(cx.b03_rules)}
    pol = LR.catalog()["concepts"]["EGFR"].get("b05_missing_unit_policy", {})
    cx.b05_missing_unit_policy = bool(pol.get("enabled")) if missing_unit_policy is None else missing_unit_policy
    return cx


def pre_normalize_factory(cx):
    pol = LR.catalog()["concepts"]["EGFR"].get("b05_missing_unit_policy", {})

    def pre(labs):
        out = []
        for e in labs:
            p = dict(e.provenance or ())
            if e.concept == "RAW:EGFR" and (e.unit in (None, "")) and e.status in ("PRESENT", "UNINTERPRETABLE"):
                if cx.b05_missing_unit_policy and (e.method or p.get("method")):
                    e = replace(e, unit=pol["implied_unit"], provenance=tuple(e.provenance or ()) + (("b05_unit_implied", pol["implied_unit"]),))
                else:
                    e = replace(e, provenance=tuple(e.provenance or ()) + (("b05_unit_missing", "POLICY_DISABLED" if not cx.b05_missing_unit_policy else "NO_METHOD"),))
            out.append(e)
        return E4.pre_normalize(out)
    return pre


def run(cx, *, patient_key, T, evidences=(), lab_events=(), working_diagnoses=(), demographics=None, encounter_key=None, kb_key="K_B05", **bridge_kw):
    cx.b03_rules = cx.rules_by_kb.get(kb_key, cx.b03_rules)          # 보고 층이 실행한 지식 묶음의 규칙 정의로 추적하도록
    # 온톨로지에 없는 개념의 의사 가설(예: 등록 안 된 질환)은 02B 환자 그래프가 거부(PatientKGError) → 엔진에는 넣지 않고 검토 층에 '지식 미등록'으로 넘김
    wds_all = list(working_diagnoses)
    unreg = [h for h in wds_all if h.concept_id and h.concept_id not in cx.store03.concepts]
    working_diagnoses = [h for h in wds_all if h not in unreg]

    def post(rv, t):
        a, au = RI.interpret(rv, t)
        b, bu = LI.interpret(rv, t, demographics)
        au.b04 = bu
        a = IB.egfr_lower_bound(rv, t, list(a), au)
        return list(a) + list(b), au
    r = E3.B.run_engine(cx, patient_key=patient_key, T=T, evidences=list(evidences), lab_events=list(lab_events), working_diagnoses=list(working_diagnoses),
                        demographics_for_egfr=demographics, encounter_key=encounter_key, kb_key=kb_key, post_interpret=post,
                        egfr_fn=EG.egfr_events, pre_normalize=pre_normalize_factory(cx), **bridge_kw)
    r["assessment"] = E3.assess(cx, r, list(working_diagnoses), T, demographics)
    r["assessment"]["b04"] = E4.assess_b04(cx, r, working_diagnoses, T)
    r["kb_key"] = kb_key
    r["wd_unregistered"] = [{"id": h.assertion_id, "label": h.diagnosis_label, "concept": h.concept_id, "action": h.action,
                             "asserted_at": h.asserted_at.isoformat(), "supersedes": h.supersedes} for h in unreg]
    return r

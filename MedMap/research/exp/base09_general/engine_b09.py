"""BASE-09 실행 경로 = BASE-06 경로(engine_b06 → engine_b05 → bridge.run_engine → 04B-B0 엔진) 그대로 + 등록 지점 4개(이전 단계 파일 무수정):
  ① 지식 묶음 K_B06 에 질병 지식 묶음 모듈(registry_b09.modules) 추가 — 같은 가설 경로 분리(hyp_guard_b06) 적용
  ② 02B 개념 저장소에 새 질병 개념(concepts_b09.yaml) 추가 · 의사 입력 이름표(names_b09.yaml → cases_b05.LOOKUP 갱신)
  ③ 검사 카탈로그 = b05 + b09 추가분(labresult_b04._OVERRIDE 쌓기 경로)
  ④ 해석 후처리(post_interpret)에 공통 소견 해석(finding_interp_b09) 연결 — renal_interp·lab_interp_b04·eGFR 하한 해석은 그대로 먼저 실행
새 추론 엔진 없음."""
from __future__ import annotations

import b09paths  # noqa: F401
import registry_b09 as R

_CX = {}


def install_catalog():
    import labresult_b04 as LR
    cat = R.catalog_b09()
    if not (LR._OVERRIDE and LR._OVERRIDE[-1].get("version") == cat["version"]):
        LR._OVERRIDE.append(cat)
    return cat


def install_names():
    import cases_b05 as C
    C.LOOKUP.update(R.names())
    return C.LOOKUP


def context(extra_modules=()):
    key = tuple(m.module_id for m in extra_modules)
    if key in _CX:
        install_catalog()
        return _CX[key]
    import engine_b06 as E6
    from ontology.store import load_module
    cx = E6.context(extra_modules=list(R.modules()) + list(extra_modules))
    if "base09_general" not in cx.store03.modules:
        load_module(cx.store03, R.KNOW / "concepts_b09.yaml")
    install_catalog()
    install_names()
    cx.b09_packs = R.packs()
    _CX[key] = cx
    return cx


def run(cx, *, patient_key, T, evidences=(), lab_events=(), working_diagnoses=(), demographics=None, encounter_key=None, kb_key="K_B06"):
    """engine_b05.run 과 같은 순서(코드 사본 — b05 는 실데이터 동결 대상이라 수정하지 않음) + 공통 소견 해석."""
    import engine_b03 as E3
    import engine_b04 as E4
    import engine_b05 as E5
    import egfr_b04 as EG
    import finding_interp_b09 as FI
    import interp_b05 as IB
    import lab_interp_b04 as LI
    import labresult_b04 as LR
    import renal_interp as RI
    cat = install_catalog()
    cx.b03_rules = cx.rules_by_kb.get(kb_key, cx.b03_rules)
    wds_all = list(working_diagnoses)
    unreg = [h for h in wds_all if h.concept_id and h.concept_id not in cx.store03.concepts]
    working_diagnoses = [h for h in wds_all if h not in unreg]
    holder = {}

    def post(rv, t):
        a, au = RI.interpret(rv, t)
        b, bu = LI.interpret(rv, t, demographics)
        au.b04 = bu
        a = IB.egfr_lower_bound(rv, t, list(a), au)
        prior = {e.concept: (e.status, dict(e.provenance or ()).get("why", ""), tuple(x for x in str(dict(e.provenance or ()).get("parents", "")).split(",") if x))
                 for e in list(a) + list(b)}
        c, audit = FI.interpret(rv, t, cx.b09_packs, prior, LR.catalog())
        holder["audit"] = audit
        au.b09 = audit
        return list(a) + list(b) + list(c), au
    r = E3.B.run_engine(cx, patient_key=patient_key, T=T, evidences=list(evidences), lab_events=list(lab_events), working_diagnoses=list(working_diagnoses),
                        demographics_for_egfr=demographics, encounter_key=encounter_key, kb_key=kb_key, post_interpret=post,
                        egfr_fn=EG.egfr_events, pre_normalize=E5.pre_normalize_factory(cx))
    r["assessment"] = E3.assess(cx, r, list(working_diagnoses), T, demographics)
    r["assessment"]["b04"] = E4.assess_b04(cx, r, working_diagnoses, T)
    r["kb_key"] = kb_key
    r["wd_unregistered"] = [{"id": h.assertion_id, "label": h.diagnosis_label, "concept": h.concept_id, "action": h.action,
                             "asserted_at": h.asserted_at.isoformat(), "supersedes": h.supersedes} for h in unreg]
    r["_rules"] = cx.rules_by_kb[kb_key]
    r["b09_findings"] = holder.get("audit", {})
    r["catalog_version"] = cat["version"]
    return r

"""통합 근거 → 기존 연구 엔진 연결(새 엔진 없음). 경로는 기존 실데이터 경로(run_04r1.build_record)와 같은 함수들을 순서대로 호출한다:
  R1EvidenceV2 목록 → 03A-R1 convert_case(extra_r1=…) → 02B build_patient_kg → md04 record_from_kg(Event) + 검사 Event(RAW:*) [+ CKD-EPI eGFR 파생, lib_07]
  → P2.interpret(검사 해석) → EF.evaluate(K1, 04B-B0) → 질병별 상태·근거·가설 표시.
추가 강제(이 모듈): 의사 입력(PHYSICIAN_INPUT) 근거에서 만들어진 환자 사실 사건은 제거하고 가설 사건(hyp:*, PHYSICIAN)만 남긴다 — 의사 판단 ≠ 환자 사실.
"""
from __future__ import annotations

from collections import Counter
from types import SimpleNamespace

import b02paths  # noqa: F401


def context():
    import run_06 as R6
    return R6.CtxV6()


def _lab_event_evidence_id(x) -> str:
    """검사 사건 → 대응 통합 근거 id(어댑터 C: provenance evidence_id, 어댑터 D: 'mimic:'+event_id)."""
    p = dict(x.provenance or ())
    return p.get("evidence_id") or f"mimic:{x.event_id}"


def run_engine(cx, *, patient_key: str, T, evidences: list, lab_events: list = (), working_diagnoses: list = (), demographics_for_egfr: dict | None = None,
               encounter_key: str | None = None, kb_key: str = "K1", post_interpret=None, time_aware: bool = True, egfr_fn=None, pre_normalize=None, time_hypotheses: bool = True):
    """BASE-03 수정(time_aware=True 기본):
      D1  가설 수정·철회는 판단 시점 T 에 입력된 것만 반영, T 이후 입력 가설은 제외(평가 중단 대신 제외 사유 기록)
      D2  정정은 정정 근거가 T 에 알려졌을 때만 적용(merge.assemble as_of)
      D3  검사 사건 경로도 통합 근거의 중복 제거·정정 결과를 따른다(병합된 중복·정정된 이전 값의 사건은 엔진에 넣지 않음).
          MIMIC 어댑터 근거(md04_event 보존)는 사건이 따로 주어지지 않으면 r1_to_event 로 복원해 넣는다(D6 연결)
      D5  의사 가설의 환자 키 불일치 → PatientMixError, encounter_key 가 주어지면 다른 방문 가설은 현재 가설로 쓰지 않음(제외 사유 기록)
    kb_key·post_interpret: BASE-03 지식 묶음 선택과 검사 해석 확장(신기능) 연결 지점(새 엔진 아님 — 같은 EF.evaluate).
    time_aware=False 는 BASE-02 동작 재현용."""
    import adapter_mimic as AM
    import hypothesis as H
    import merge as MG
    from ontology.patient_kg import build_patient_kg
    from r1.structural import StructCase, convert_case, current_encounter
    bad_wd = sorted({h.assertion_id for h in working_diagnoses if h.patient_key != patient_key})
    if bad_wd:
        raise MG.PatientMixError(f"다른 환자 의사 가설 {len(bad_wd)}건 — 중단")
    kept, mrep = MG.assemble(patient_key, list(evidences), as_of=T if time_aware else None)
    use = MG.active_for_engine(kept)
    hyps, wd_evs, wd_skipped = [], [], []
    if time_aware:
        act, wd_skipped = H.active_hypotheses_at(list(working_diagnoses), T)
    else:
        act = H.active_hypotheses(list(working_diagnoses))
    if encounter_key is not None:
        other = [h for h in act if h.encounter_id is not None and h.encounter_id != encounter_key]
        wd_skipped += [(h.assertion_id, "OTHER_ENCOUNTER_NOT_CURRENT_HYPOTHESIS") for h in other]
        act = [h for h in act if h not in other]
    for h in act:
        e, hi = H.to_engine_inputs(h)
        wd_evs.append(e)
        if hi is None:
            wd_skipped.append((h.assertion_id, "NOT_PHYSICIAN_OR_UNMAPPED_OR_WITHDRAWN"))
        else:
            hyps.append(hi)
    sc = StructCase(patient_key, T, T, (), ())
    kg_in = [e for e in use if e.provenance.get("usability") != "ENGINE_LAB_EVENT"]     # 검사 수치는 RAW 사건 경로로만(같은 사건 이중 입력 방지)
    cv = convert_case(sc, T, cx.CM.StandardMappingTable(), "LOCAL_TERM_CONFIRMED", with_hypothesis=False, extra_r1=tuple(kg_in) + tuple(wd_evs))
    cv.hypotheses.extend(hyps)
    kg = build_patient_kg(cx.store03, patient_key, current_encounter(patient_key), T, cv.legacy, cv.hypotheses, cv.measurements)
    rec = cx.record_from_kg(cx.store03, kg)
    wd_src = {e.source_record_key for e in wd_evs}
    wd_time = {h.assertion_id: h.asserted_at for h in act}
    evs, dropped_wd_fact, hyp_timed = [], 0, []
    for x in rec.events:
        if x.kind == "HYPOTHESIS" and x.hyp_origin == "PHYSICIAN" and x.available_at is None and time_aware and time_hypotheses:
            hid = str(x.event_id).removeprefix("HYP:")
            if hid in wd_time:                                   # BASE-04 G4 수정: 의사 가설 사건에 입력 시각을 관측·가용 시각으로(이전: 시각 없음 → R2 TIME_UNCERTAIN → UNKNOWN)
                from dataclasses import replace as _rp
                x = _rp(x, observed_at=wd_time[hid], available_at=wd_time[hid],
                        provenance=tuple(x.provenance or ()) + (("asserted_at", wd_time[hid].isoformat()), ("b04_hypothesis_time", "ASSERTED_AT")))
                hyp_timed.append(hid)
        if x.kind != "HYPOTHESIS" and (x.source_doc in wd_src or str(x.event_id).split("^")[0].removeprefix("obs:") in {e.evidence_id for e in wd_evs}):
            dropped_wd_fact += 1
            continue
        evs.append(x)
    labs = [x for x in lab_events if x.patient_id == patient_key]
    if len(labs) != len(list(lab_events)):
        raise MG.PatientMixError("다른 환자 검사 사건")
    lab_audit = {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}
    if time_aware:
        ev_ids = {e.evidence_id for e in evidences}
        active_ids = {e.evidence_id for e in use}
        keep_labs = []
        for x in labs:
            eid = _lab_event_evidence_id(x)
            if eid in ev_ids and eid not in active_ids:
                lab_audit["dropped_merged_or_corrected"].append(eid)
                continue
            if eid not in ev_ids:
                lab_audit["without_evidence"].append(eid)
            keep_labs.append(x)
        have = {_lab_event_evidence_id(x) for x in keep_labs}
        for e in use:
            if e.provenance.get("usability") == "ENGINE_LAB_EVENT" and e.evidence_id not in have and e.provenance.get("md04_event"):
                keep_labs.append(AM.r1_to_event(e))
                lab_audit["derived_from_mimic_evidence"].append(e.evidence_id)
        labs = keep_labs
    lab_norm = None
    if pre_normalize is not None:                           # BASE-04: 검사 결과 계약(값·단위·방법·검체 검증, 표준 단위)을 병합·시점 필터 뒤 엔진 입력 전에 적용
        labs, lab_norm = pre_normalize(labs)
    egfr = []
    if demographics_for_egfr:
        import run_07 as R7
        fn = egfr_fn or R7.egfr_events                      # BASE-04 G6: egfr_fn = 단위 정규화 후 같은 lib_07 계산(기본은 기존 mg/dL 전용 R7)
        egfr, _why = fn(labs, demographics_for_egfr.get("age"), demographics_for_egfr.get("capped", False), demographics_for_egfr.get("sex"))
        egfr = [x for x in egfr if x.available_at is not None and x.available_at <= T]
    raw_in = SimpleNamespace(patient_id=patient_key, as_of=T, events=tuple(evs) + tuple(labs) + tuple(egfr))
    rv = cx.P2.interpret(raw_in, [])
    extra_report = None
    if post_interpret is not None:
        add, extra_report = post_interpret(rv, T)
        if add:
            rv = cx.P2.interpret(SimpleNamespace(patient_id=patient_key, as_of=T, events=tuple(raw_in.events) + tuple(add)), [])
    kb, s = cx.K[kb_key]
    b = cx.EF.evaluate(kb, s, rv, "04B-B0")[0]
    consumed = {o.evidence.evidence_id for o in kg.observations.values() if o.usable}
    excluded = Counter(why.split(":")[0] for _id, why, _e in kg.excluded)
    unusable = Counter(str(o.mapping_reason).split(":")[0] for o in kg.observations.values() if not o.usable)
    return {"decisions": {m: d.status for m, d in b.decisions.items()},
            "support_rules": {m: list(getattr(d, "support_rules", ()) or ()) for m, d in b.decisions.items()},
            "evidence": {k: [i[0] for i in v] for k, v in (b.evidence or {}).items()},
            "final_actions": dict(b.final_actions or {}),
            "hypotheses_in_record": sorted(f"{x.concept}|{x.hyp_origin}" for x in rv.events if x.kind == "HYPOTHESIS"),
            "engine_concepts": sorted({x.concept for x in rv.events}),
            "consumed_evidence_ids": sorted(consumed), "kg_excluded": dict(excluded), "kg_not_usable": dict(unusable),
            "wd_fact_events_dropped": dropped_wd_fact, "wd_skipped": wd_skipped, "merge_report": mrep,
            "contract_errors": list(cv.contract_errors), "roundtrip_field_loss": dict(cv.roundtrip_field_loss),
            "n_lab_events": len(labs), "n_egfr_derived": len(egfr), "lab_audit": lab_audit, "extra_report": extra_report, "hypotheses_timed": hyp_timed, "lab_normalization": lab_norm,
            "_result": b, "_record": rv}

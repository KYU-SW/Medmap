"""BASE-02 결함 6건 — 수정 후 같은 입력으로 재실행(수정된 호출 경로: bridge time_aware 기본·merge as_of·encounter_key·MIMIC 사건 복원)."""
import json, os, sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import b03paths  # noqa
import adapter_lab as AL, adapter_mimic as AM, hypothesis as H, merge as MG, bridge as B
UTC = timezone.utc; T0 = datetime(2150, 3, 1, 10, 0, tzinfo=UTC); PK, ENC = "synP1", "enc:synP1"
def cr(rid, v, coll, avail):
    return AL.convert({"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": v, "unit": "mg/dL", "collected_at": coll.isoformat(),
                       "result_available_at": avail.isoformat(), "source": "EHR_LAB"}, patient_key=PK, encounter_key=ENC, record_id=rid)
def wd(iid, at, action="SET", sup=None, pk=PK, enc=ENC):
    return H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id=iid, label="폐색전증", entered_at=at, concept_lookup={"폐색전증": "MM:PE"}, action=action, supersedes=sup)
cx = B.context(); out = {}
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=[wd("w1", T0 - timedelta(hours=1)), wd("w2", T0 + timedelta(hours=1), "WITHDRAW", "w1")])
out["D1_future_withdraw_affects_past"] = {"observed": r["hypotheses_in_record"], "status": "FIXED" if r["hypotheses_in_record"] == ["hyp:MM:PE|PHYSICIAN"] else "NOT_FIXED"}
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=[wd("w9", T0 + timedelta(hours=1))])
out["D1b_future_hypothesis_at_T"] = {"observed": {"hyp": r["hypotheses_in_record"], "skipped": r["wd_skipped"]}, "status": "FIXED" if not r["hypotheses_in_record"] else "NOT_FIXED"}
a_e, a_ev = cr("labA", 1.0, T0 - timedelta(hours=3), T0 - timedelta(hours=2)); b_e, b_ev = cr("labB", 1.2, T0 - timedelta(hours=3), T0 + timedelta(hours=2))
b_e = replace(b_e, provenance={**b_e.provenance, "corrects": "labA"})
kept, rep = MG.assemble(PK, [a_e, b_e], as_of=T0)
act = {e.evidence_id for e in MG.active_for_engine(kept)}
out["D2_correction_before_known_drops_old"] = {"active_after_merge_at_T": sorted(act), "corrections": rep["corrections"], "status": "FIXED" if "labA" in act else "NOT_FIXED"}
d1_e, d1_ev = cr("labD1", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4)); d2_e, d2_ev = cr("labD2", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4))
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[d1_e, d2_e], lab_events=[d1_ev, d2_ev])
out["D3_dedup_mismatch"] = {"lab_events_in_engine": r["n_lab_events"], "dropped": r["lab_audit"]["dropped_merged_or_corrected"], "status": "FIXED" if r["n_lab_events"] == 1 else "NOT_FIXED"}
r = B.run_engine(cx, patient_key=PK, T=T0 + timedelta(hours=3), evidences=[a_e, b_e], lab_events=[a_ev, b_ev])
out["D3b_correction_not_applied_to_lab_events"] = {"lab_events_in_engine": r["n_lab_events"], "status": "FIXED" if r["n_lab_events"] == 1 else "NOT_FIXED"}
k1, _ = cr("r1", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4)); k2, _ = cr("r2", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4))
kept, rep = MG.assemble(PK, [k1, k2], as_of=T0)
out["D4_same_specimen_not_detected"] = {"kept": len(kept), "merged": rep["merged_duplicates"], "status": "FIXED" if len(kept) == 1 else "NOT_FIXED"}
try:
    B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=[wd("wx", T0 - timedelta(hours=1), pk="synOTHER")]); st = "NOT_FIXED"
except MG.PatientMixError as ex:
    st = "FIXED(명시 검사: " + str(ex)[:40] + ")"
out["D5_other_patient_hypothesis"] = {"status": st}
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=[wd("wy", T0 - timedelta(hours=1), enc="enc:OTHER")], encounter_key=ENC)
out["D5b_other_visit_hypothesis"] = {"observed": r["hypotheses_in_record"], "skipped": r["wd_skipped"], "status": "FIXED" if not r["hypotheses_in_record"] else "NOT_FIXED"}
from md04.patient import Event
evs = [Event("m0", PK, "RAW:CREATININE", "PRESENT", kind="LAB", observed_at=T0 - timedelta(hours=30), available_at=T0 - timedelta(hours=29), value=1.0, unit="mg/dL", source_event_key="le0", provenance=(("lab_concept", "CREATININE"),)),
       Event("m1", PK, "RAW:CREATININE", "PRESENT", kind="LAB", observed_at=T0 - timedelta(hours=3), available_at=T0 - timedelta(hours=2), value=1.6, unit="mg/dL", source_event_key="le1", provenance=(("lab_concept", "CREATININE"),))]
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[AM.event_to_r1(e) for e in evs])
out["D6_mimic_engine_connection"] = {"derived": r["lab_audit"]["derived_from_mimic_evidence"], "raw_creatinine_in_engine": "RAW:CREATININE" in r["engine_concepts"],
                                     "status": "FIXED(시험 test_D6_mimic_adapter_engine_connection 추가)" if "RAW:CREATININE" in r["engine_concepts"] else "NOT_FIXED"}
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))

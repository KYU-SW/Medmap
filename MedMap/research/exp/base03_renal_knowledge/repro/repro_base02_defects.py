"""BASE-02 결함 6건 재현(수정 전 코드로 실행). 합성 입력만. 출력: 표준출력 JSON(결함별 OBSERVED/NOT_OBSERVED + 관측값)."""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
B02 = Path(__file__).resolve().parents[2] / "base02_integration"
sys.path.insert(0, str(B02))
import b02paths  # noqa
import adapter_lab as AL, adapter_mimic as AM, hypothesis as H, merge as MG, bridge as B, ucontract as U
from contract import MappingStatus as MS, PermittedUse as PU
UTC = timezone.utc
T0 = datetime(2150, 3, 1, 10, 0, tzinfo=UTC)
PK, ENC = "synP1", "enc:synP1"

def cr(rid, v, coll, avail, **extra):
    d = {"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": v, "unit": "mg/dL", "reference_range": "0.5-1.1",
         "collected_at": coll.isoformat(), "result_available_at": avail.isoformat(), "source": "EHR_LAB"}
    return AL.convert(d, patient_key=PK, encounter_key=ENC, record_id=rid)

def wd(iid, at, action="SET", sup=None, pk=PK, enc=ENC, label="폐색전증"):
    return H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id=iid, label=label, entered_at=at, concept_lookup={"폐색전증": "MM:PE"},
                               action=action, supersedes=sup)

out = {}
cx = B.context()
# D1 미래 철회가 과거 판단에 영향
ws = [wd("w1", T0 - timedelta(hours=1)), wd("w2", T0 + timedelta(hours=1), action="WITHDRAW", sup="w1")]
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=ws)
out["D1_future_withdraw_affects_past"] = {"expected_hyp_at_T": ["MM:PE|PHYSICIAN"], "observed": r["hypotheses_in_record"],
                                          "status": "OBSERVED" if r["hypotheses_in_record"] == [] else "NOT_OBSERVED"}
ws2 = [wd("w9", T0 + timedelta(hours=1))]
try:
    r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=ws2)
    out["D1b_future_hypothesis_at_T"] = {"expected": "가설 제외 + 판단 계속", "observed": r["hypotheses_in_record"],
                                         "status": "OBSERVED_USED" if r["hypotheses_in_record"] else "NOT_OBSERVED"}
except Exception as ex:  # noqa
    out["D1b_future_hypothesis_at_T"] = {"expected": "가설 제외 + 판단 계속", "observed": f"{type(ex).__name__}: {str(ex)[:100]}",
                                         "status": "OBSERVED_EVALUATION_ABORTED"}
# D2 정정 이전 시점에 기존 값 사라짐
a_e, a_ev = cr("labA", 1.0, T0 - timedelta(hours=3), T0 - timedelta(hours=2))
b_e, b_ev = cr("labB", 1.2, T0 - timedelta(hours=3), T0 + timedelta(hours=2))
from dataclasses import replace
b_e = replace(b_e, provenance={**b_e.provenance, "corrects": "labA"})
kept, rep = MG.assemble(PK, [a_e, b_e])
act = {e.evidence_id for e in MG.active_for_engine(kept)}
out["D2_correction_before_known_drops_old"] = {"T": T0.isoformat(), "correction_available": (T0 + timedelta(hours=2)).isoformat(),
                                               "active_after_merge": sorted(act), "status": "OBSERVED" if "labA" not in act else "NOT_OBSERVED"}
# D3 통합 근거(중복 제거·정정) 와 검사 사건 경로 불일치: 같은 값 두 출처 → 근거는 1건, 사건은 2건
d1_e, d1_ev = cr("labD1", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4))
d2_e, d2_ev = cr("labD2", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4))
d2_e = replace(d2_e, clinical_event_key="labD1")          # 같은 검체임을 알려준 경우에도
kept, rep = MG.assemble(PK, [d1_e, d2_e])
r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[d1_e, d2_e], lab_events=[d1_ev, d2_ev])
out["D3_dedup_mismatch"] = {"evidence_after_merge": len(kept), "lab_events_in_engine": r["n_lab_events"],
                            "status": "OBSERVED" if len(kept) == 1 and r["n_lab_events"] == 2 else "NOT_OBSERVED"}
# D3b 정정이 검사 사건 경로에 반영되지 않음(T 이후 정정 가용, T2 에서 확인)
T2 = T0 + timedelta(hours=3)
r = B.run_engine(cx, patient_key=PK, T=T2, evidences=[a_e, b_e], lab_events=[a_ev, b_ev])
out["D3b_correction_not_applied_to_lab_events"] = {"T": T2.isoformat(), "lab_events_in_engine": r["n_lab_events"],
                                                   "status": "OBSERVED" if r["n_lab_events"] == 2 else "NOT_OBSERVED"}
# D4 같은 검체 중복 vs 실제 반복: 어댑터가 record_id 를 사건 키로 써서 같은 검체(같은 채취 시각·검사) 두 보고를 구분 못함
k1, _ = cr("r1", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4))
k2, _ = cr("r2", 1.5, T0 - timedelta(hours=5), T0 - timedelta(hours=4))
kept, rep = MG.assemble(PK, [k1, k2])
out["D4_same_specimen_not_detected"] = {"clinical_event_keys": [k1.clinical_event_key, k2.clinical_event_key], "kept": len(kept),
                                        "repeated_measurements": rep["repeated_measurements"], "status": "OBSERVED" if len(kept) == 2 else "NOT_OBSERVED"}
# D5 의사 가설 환자·방문 귀속 미검증
try:
    r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=[wd("wx", T0 - timedelta(hours=1), pk="synOTHER")])
    out["D5_other_patient_hypothesis_accepted"] = {"observed": r["hypotheses_in_record"], "status": "OBSERVED"}
except Exception as ex:  # noqa
    out["D5_other_patient_hypothesis_accepted"] = {"observed": f"{type(ex).__name__}: {str(ex)[:120]}", "status": "NOT_OBSERVED"}
try:
    r = B.run_engine(cx, patient_key=PK, T=T0, evidences=[], working_diagnoses=[wd("wy", T0 - timedelta(hours=1), enc="enc:OTHER_VISIT")])
    out["D5b_other_visit_hypothesis_accepted"] = {"observed": r["hypotheses_in_record"], "status": "OBSERVED" if r["hypotheses_in_record"] else "NOT_OBSERVED"}
except Exception as ex:  # noqa
    out["D5b_other_visit_hypothesis_accepted"] = {"observed": f"{type(ex).__name__}: {str(ex)[:120]}", "status": "NOT_OBSERVED"}
# D6 MIMIC 어댑터 → 엔진 연결 시험 존재 여부(코드 grep)
src = (B02 / "tests" / "test_base02.py").read_text()
cls = src.split("class Mimic")[1].split("\nclass ")[0]
out["D6_mimic_engine_test_missing"] = {"mimic_test_calls_run_engine": "run_engine" in cls or "run_(" in cls,
                                       "status": "OBSERVED" if not ("run_engine" in cls or "run_(" in cls) else "NOT_OBSERVED"}
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))

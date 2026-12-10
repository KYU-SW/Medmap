"""FINAL PHASE A 합성 반례(실제 환자 아님, 2026-11-27 실행 전 기대 고정).

emulate_01a(p): 01A 로더(run_dev_pilot.real_cases → 03A-R1 to_struct)가 만드는 StructCase 를 합성 원천 테이블에서 같은 규칙으로 흉내 낸다
  (출처 이름·행 id 숫자·vitalsign 시각 원문 문자열·과거력은 개념당 가장 이른 이전 시각 1행·AGE 행·COPD 기록 키 형식). 실제 01A 로더 자체가 아니므로
  실제 경로 등가성의 근사이며, 실데이터에서는 parity 집계로 다시 확인한다.
cohort_v3(): 기존 synth.cohort 7명 + 반례 13명. 기대 = {항목: 주 상태}(T1), ctx = {개념: 문맥 판정}.
"""
from __future__ import annotations

from . import synth as S

LABITEMS = S.LABITEMS + [
    {"itemid": "9", "label": "Specimen Type", "fluid": "Blood"},
    {"itemid": "10", "label": "Troponin", "fluid": "Blood"},
    {"itemid": "11", "label": "Troponin I", "fluid": "Blood"},
    {"itemid": "12", "label": "High-Sensitivity Troponin T", "fluid": "Blood"},
    {"itemid": "13", "label": "High-Sensitivity Troponin I", "fluid": "Blood"},
]


def lab(sid, itemid, m, v, u, specimen_id="", value="", **k):
    r = S.lab(sid, itemid, m, v, u, **k)
    r.update(specimen_id=specimen_id, value=value)
    return r


def patient(n, cc="", labs=(), dx=(("J449", "10"),), drop_tables=(), **k):
    p = S.patient(n, cc, labs=labs, dx=dx, **k)
    p["key"] = f"syn_v3_{n}"
    p["tables"]["d_labitems"] = LABITEMS
    for t in drop_tables:
        del p["tables"][t]
    return p


def emulate_01a(p, drop_copd=False):
    import run_dev_pilot as P01
    from r1.copd_mapping import DiagnosisRecord
    from r1.structural import StructCase
    from .extract_v2 import ts
    key, sid, stay, it, t1 = p["key"], p["subject"], p["stay"], p["intime"], p["t1"]
    tb = p["tables"]
    rows = []

    def add(**k):
        rows.append({"case_key": key, "row_id": str(len(rows)), **k})
    for r in tb.get("triage", []):
        t = it.isoformat()
        for col, c, u in (("heartrate", "HR", "bpm"), ("resprate", "RR", "insp/min"), ("o2sat", "SPO2", "%"), ("sbp", "SBP", "mmHg"), ("temperature", "TEMP", "degF")):
            if r.get(col) not in ("", None):
                add(concept=c, performed_at=t, available_at=t, value=r[col], unit=u, source="ED_TRIAGE_ASSUMED_AT_ARRIVAL")
        for c, rx in P01.CC_RX.items():
            if rx.search(r.get("chiefcomplaint") or ""):
                add(concept=c, available_at=t, value_category="PRESENT", source="ED_TRIAGE_CHIEFCOMPLAINT")
    for r in tb.get("vitalsign", []):
        if not r.get("charttime"):
            continue
        for col, c, u in (("heartrate", "HR", "bpm"), ("resprate", "RR", "insp/min"), ("o2sat", "SPO2", "%"), ("sbp", "SBP", "mmHg"), ("temperature", "TEMP", "degF")):
            if r.get(col) not in ("", None):
                add(concept=c, performed_at=r["charttime"], available_at=r["charttime"], value=r[col], unit=u, source="ED_VITALSIGN")
    adm = {r["hadm_id"]: r for r in tb.get("admissions", [])}
    hx, copd = {}, []
    for j, r in enumerate(tb.get("diagnoses_icd", [])):
        d = ts(adm[r["hadm_id"]]["dischtime"])
        code = P01.norm(r["icd_code"])
        for c, pred in P01.HX_PRED.items():
            try:
                hit = pred(code, r.get("icd_version"))
            except TypeError:
                hit = pred(code)
            if hit and d < it and (c not in hx or d < hx[c]):
                hx[c] = d
        if P01.is_copd(code, r.get("icd_version")) and d < it and not drop_copd:
            copd.append(DiagnosisRecord(key, f"{key}:prior_hosp_{j}:{code}", "ICD10CM" if r["icd_version"] == "10" else "ICD9CM", code, d,
                                        "HOSP_DIAGNOSES_ICD", f"prior_hosp_{j}"))
    for c, d in sorted(hx.items()):
        add(concept=c, available_at=d.isoformat(), value_category="PRESENT", source="PRIOR_DX_CODE")
    add(concept="AGE_OVER_65", available_at=it.isoformat(), value_category="PRESENT", source="PATIENTS_ANCHOR")
    items = {r["itemid"]: r for r in tb.get("d_labitems", [])}
    for r in tb.get("labevents", []):
        lab_ = (items.get(r["itemid"], {}).get("label") or "").lower().strip()
        c = next((c for c, keys in P01.LAB_LABELS.items() if any(k in lab_ for k in keys) and not (c == "BNP" and lab_ not in ("bnp", "ntprobnp", "nt-probnp"))), None)
        ct = ts(r["charttime"])
        if c and it <= ct <= t1:
            add(concept=c, performed_at=r["charttime"], available_at=r["storetime"] or None, value=r["valuenum"] or None, unit=r["valueuom"] or None,
                value_category=P01.lab_category((r["flag"] or "").strip().lower(), r["valuenum"], r["ref_range_lower"], r["ref_range_upper"], r["storetime"]),
                source="LABEVENTS")
    return StructCase(key, it, t1, tuple(rows), tuple(copd))


def cohort_v3():
    P = [(p, {"T1": {k: v for k, v in exp["T1"].items()}}, {}) for p, exp in S.cohort()]
    for p, _e, _c in P:
        p["tables"]["d_labitems"] = LABITEMS
    A = []
    A.append((patient(8, "No pleuritic chest pain. SOB"), {"PLEURITIC_CHEST_PAIN": "AVAILABLE_OR_RULE", "CC_DYSPNEA": "PASS"},
              {"PLEURITIC_CHEST_PAIN": "ABSENT", "CC_DYSPNEA": "PRESENT", "CC_CHEST_PAIN": "ABSENT"}))
    A.append((patient(9, "evaluate for pleuritic chest pain"), {"PLEURITIC_CHEST_PAIN": "NOT_APPLICABLE"}, {"PLEURITIC_CHEST_PAIN": "NOT_EVALUATED"}))
    A.append((patient(10, "chest pain", labs=[lab("S10", "10", 30, 0.05, "ng/mL", hi="0.04", flag="abnormal")]), {"TROPONIN": "METADATA_MISSING"},
              {"TROPONIN": "TROPONIN_UNSPECIFIED"}))
    A.append((patient(11, "chest pain", labs=[lab("S11", "11", 30, 0.05, "ng/mL", hi="0.04", flag="abnormal")]), {"TROPONIN": "METADATA_MISSING"},
              {"TROPONIN": "TROPONIN_I"}))
    A.append((patient(12, "chest pain", labs=[lab("S12", "12", 30, 40, "ng/L", hi="14", flag="abnormal")]), {"TROPONIN": "METADATA_MISSING"},
              {"TROPONIN": "TROPONIN_T_HS"}))
    A.append((patient(13, "chest pain", labs=[lab("S13", "13", 30, 40, "", hi="26")]), {"TROPONIN": "METADATA_MISSING"}, {"TROPONIN": "TROPONIN_I_HS"}))
    A.append((patient(14, "chest pain", labs=[lab("S14", "4", 30, 0.05, "ng/mL")]), {"TROPONIN": "METADATA_MISSING"}, {"TROPONIN": "TROPONIN_T"}))
    A.append((patient(15, "SOB", labs=[lab("S15", "7", 30, 88, "%", specimen_id="SP15"), lab("S15", "9", 30, None, "", specimen_id="SP15", value="ART.")]),
              {"SAO2": "PASS"}, {"SAO2": "SAO2"}))
    A.append((patient(16, "SOB", labs=[lab("S16", "7", 30, 60, "%", specimen_id="SP16"), lab("S16", "9", 30, None, "", specimen_id="SP16", value="VEN.")]),
              {"SAO2": "METADATA_MISSING"}, {"SAO2": "SVO2"}))
    A.append((patient(17, "SOB", labs=[lab("S17", "7", 30, 88, "%", specimen_id="SP17")]), {"SAO2": "METADATA_MISSING"}, {"SAO2": "O2SAT_BLOOD_SPECIMEN_UNKNOWN"}))
    A.append((patient(18, "SOB", dx=(("J449", "10"), ("J441", "10"))), {"COPD_DX": "PASS"}, {"_drop_copd_in_01a": True}))
    A.append((patient(19, "no shortness of breath, cough"), {"CC_DYSPNEA": "AVAILABLE_OR_RULE"}, {"CC_DYSPNEA": "ABSENT", "CC_COUGH": "UNCERTAIN"}))
    A.append((patient(20, "SOB", drop_tables=("labevents",)), {"DDIMER": "SOURCE_UNCHECKED", "CRP": "SOURCE_UNCHECKED", "PRETEST_PROBABILITY": "SOURCE_UNCHECKED",
                                                               "HX_SURGERY_IMMOBILIZATION": "SOURCE_UNCHECKED", "CC_HEMOPTYSIS": "SOURCE_ABSENT"}, {}))
    return P + [(p, {"T1": e}, c) for p, e, c in A]


V2_TO_V3_EXPECTED_CHANGES = {      # 기존 synth 기대 중 v3 정의로 바뀌는 것(사전 고정, 사유)
    "PRETEST_PROBABILITY:SOURCE_ABSENT": "SOURCE_UNCHECKED — 검색 미구현·구조화 위치 없음은 부재가 아님",
    "PHYSICIAN_COPD_EXAC_HYPOTHESIS:SOURCE_ABSENT": "SOURCE_UNCHECKED — 같은 이유",
    "HX_SURGERY_IMMOBILIZATION:SOURCE_ABSENT": "SOURCE_UNCHECKED — 추출기 미구현",
    "COPD_DX:SOURCE_ABSENT": "SOURCE_UNCHECKED — ed.diagnosis 미검색(판단 시점 사용 가능 원천)",
    "SAO2:PASS(S1, fluid=Blood·검체 행 없음)": "METADATA_MISSING — 검체 미확인",
}

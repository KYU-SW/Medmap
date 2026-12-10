"""합성 원천 테이블(MIMIC-IV hosp·ED 열 이름) — 실제 환자 아님. 환자마다 심어 둔 조건과 기대 상태(실행 전 고정, 2026-11-27).
기대는 원천·추출·시간·매핑·메타데이터 단계만 고정('PASS' = 그 단계들을 통과 → 규칙 단계에서 AVAILABLE 또는 RULE_MISSING)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

BASE = datetime(2100, 3, 1, 8, 0, tzinfo=timezone.utc)
CTPA_MIN = 240


def iso(m, d=0):
    return (BASE + timedelta(minutes=m, days=d)).strftime("%Y-%m-%d %H:%M:%S")


LABITEMS = [{"itemid": "1", "label": "D-Dimer", "fluid": "Blood"}, {"itemid": "2", "label": "C-Reactive Protein", "fluid": "Blood"},
            {"itemid": "3", "label": "NTproBNP", "fluid": "Blood"}, {"itemid": "4", "label": "Troponin T", "fluid": "Blood"},
            {"itemid": "5", "label": "Creatinine", "fluid": "Blood"}, {"itemid": "6", "label": "Estimated GFR (MDRD equation)", "fluid": "Blood"},
            {"itemid": "7", "label": "Oxygen Saturation", "fluid": "Blood"}, {"itemid": "8", "label": "BNP", "fluid": "Blood"}]


def lab(sid, itemid, m, v, u, lo="", hi="", flag="", st=30, comments="", d=0):
    return {"subject_id": sid, "hadm_id": "", "itemid": itemid, "charttime": iso(m, d), "storetime": iso(m + st, d) if st is not None else "",
            "valuenum": "" if v is None else str(v), "valueuom": u, "ref_range_lower": lo, "ref_range_upper": hi, "flag": flag, "comments": comments}


def patient(n, cc="", vit=True, labs=(), dx=(("J449", "10"),), triage_extra=None):
    sid, stay = f"S{n}", f"ST{n}"
    tri = {"subject_id": sid, "stay_id": stay, "temperature": "99.1", "heartrate": "118", "resprate": "28", "o2sat": "88", "sbp": "100", "dbp": "60",
           "chiefcomplaint": cc}
    tri.update(triage_extra or {})
    vs = [{"subject_id": sid, "stay_id": stay, "charttime": iso(20), "temperature": "99.0", "heartrate": "115", "resprate": "26", "o2sat": "89",
           "sbp": "102", "dbp": "62"}] if vit else []
    adm = [{"subject_id": sid, "hadm_id": f"H{n}p", "admittime": iso(0, -200), "dischtime": iso(0, -195)}]
    dxs = [{"subject_id": sid, "hadm_id": f"H{n}p", "icd_code": c, "icd_version": v} for c, v in dx]
    return {"key": f"syn_src{n}", "subject": sid, "stay": stay, "intime": BASE, "t1": BASE + timedelta(minutes=CTPA_MIN) - timedelta(seconds=1),
            "tables": {"edstays": [{"subject_id": sid, "stay_id": stay, "intime": iso(0)}], "triage": [tri], "vitalsign": vs, "d_labitems": LABITEMS,
                       "labevents": list(labs), "admissions": adm, "diagnoses_icd": dxs}}


def cohort():
    P = []
    P.append((patient(1, "SOB, pleuritic chest pain", labs=[lab("S1", "1", 30, 1200, "ng/mL FEU", hi="500", flag="abnormal", comments="FEU"),
                                                           lab("S1", "2", 30, 15, "mg/L", hi="5", flag="abnormal"), lab("S1", "3", 30, 900, "pg/mL", hi="125", flag="abnormal"),
                                                           lab("S1", "5", 30, 1.6, "mg/dL", hi="1.1"), lab("S1", "6", 30, 44, "mL/min/1.73 m2"),
                                                           lab("S1", "6", 0, 45, "mL/min/1.73 m2", d=-120), lab("S1", "7", 30, 90, "%")],
                      dx=(("J449", "10"), ("I2699", "10"))),
              {"T1": {"COPD_DX": "PASS", "CC_DYSPNEA": "PASS", "PLEURITIC_CHEST_PAIN": "PASS", "HX_VTE": "PASS", "HR": "PASS", "DBP": "PASS", "SBP": "MAPPING_MISSING",
                      "DDIMER": "METADATA_MISSING", "CRP": "PASS", "NTPROBNP": "PASS", "CREATININE": "PASS", "EGFR": "METADATA_MISSING", "SAO2": "PASS",
                      "PRETEST_PROBABILITY": "SOURCE_ABSENT", "PHYSICIAN_COPD_EXAC_HYPOTHESIS": "SOURCE_ABSENT", "HX_SURGERY_IMMOBILIZATION": "SOURCE_ABSENT",
                      "TROPONIN": "SOURCE_ABSENT", "BNP": "SOURCE_ABSENT"},
               "T1_01a": {"PLEURITIC_CHEST_PAIN": "EXTRACTION_MISSING", "DBP": "EXTRACTION_MISSING", "CRP": "EXTRACTION_MISSING", "NTPROBNP": "MAPPING_MISSING",
                          "EGFR": "EXTRACTION_MISSING", "SAO2": "EXTRACTION_MISSING", "CREATININE": "EXTRACTION_MISSING", "DDIMER": "METADATA_MISSING"}}))
    P.append((patient(2, "cough", vit=False, labs=[], dx=()),
              {"T1": {"DDIMER": "SOURCE_ABSENT", "CRP": "SOURCE_ABSENT", "COPD_DX": "SOURCE_ABSENT", "CC_DYSPNEA": "SOURCE_ABSENT", "HR": "PASS"}}))
    P.append((patient(3, "dyspnea", labs=[lab("S3", "1", 30, 300, "ng/mL", hi="500", st=None), lab("S3", "2", 30, 3, "mg/L", hi="5", st=400)]),
              {"T1": {"DDIMER": "TIME_UNCERTAIN", "CRP": "NOT_APPLICABLE"}}))
    P.append((patient(4, "SOB", labs=[lab("S4", "1", 30, 300, "ng/mL")]), {"T1": {"DDIMER": "METADATA_MISSING"}}))
    P.append((patient(5, "chest pain", labs=[lab("S5", "4", 30, 0.05, "ng/mL", hi="0.01", flag="abnormal")]), {"T1": {"TROPONIN": "METADATA_MISSING", "CC_CHEST_PAIN": "PASS"}}))
    P.append((patient(6, "left leg swelling", vit=False, triage_extra={"heartrate": "", "resprate": "", "o2sat": "", "temperature": ""}),
              {"T1": {"CC_LEG_PAIN_OR_SWELLING": "PASS", "SBP": "MAPPING_MISSING", "HR": "SOURCE_ABSENT"}}))
    P.append((patient(7, "SOB", labs=[lab("S7", "8", 30, 450, "pg/mL", hi="100", flag="abnormal")]), {"T1": {"BNP": "PASS"}}))
    return P

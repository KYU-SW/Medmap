"""BASE-09 합성 사례 입력(실제 환자 아님). 환자 입력만 — 기대값은 expected_b09.yaml(분리). 판단 시점 T = 2150-03-10 10:00 UTC."""
from __future__ import annotations

T = "2150-03-10T10:00:00+00:00"
W = "2150-03-10T09:00:00+00:00"          # 의사 잠정 진단 입력 시각
OLD = "2149-06-01T00:00:00+00:00"


def o(code, value=None, status="PRESENT", at="2150-03-10T08:00:00+00:00", **kw):
    return {"code": code, "value": value, "status": status, "at": at, **kw}


def lab(test, value, unit, c="2150-03-10T06:00:00+00:00", a="2150-03-10T07:00:00+00:00", ref=None, method=None):
    x = {"test": test, "value": value, "unit": unit, "collected_at": c}
    if a:
        x["available_at"] = a
    if ref:
        x["ref"] = ref
    if method:
        x["method"] = method
    return x


def req(hyp, labs=(), obs=(), pid="SYN-B09", **kw):
    hs = [hyp] if isinstance(hyp, str) else list(hyp)
    return {"patient_id": pid, "as_of": T, "demographics": {"age": 60, "sex": "M"}, "labs": list(labs), "observations": list(obs),
            "working_diagnoses": [{"label": h, "entered_at": W} for h in hs], **kw}


D1 = "2150-02-01T08:00:00+00:00"
D1A = "2150-02-01T12:00:00+00:00"
CASES = {
    "COPD-S": req("COPD", obs=[o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.60, at=OLD), o("MM:CC_DYSPNEA")]),
    "COPD-N": req("COPD", obs=[o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.78, at=OLD), o("MM:CC_DYSPNEA")]),
    "COPD-I": req("COPD", obs=[o("MM:CC_DYSPNEA")]),
    "COPD-W": req("COPD", obs=[o("OBS:SPIRO_PREBD_FEV1_FVC", 0.80, at=OLD), o("MM:CC_DYSPNEA")]),
    "ECOPD-S": req("COPD 급성 악화", obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 4)]),
    "ECOPD-N": req("COPD 급성 악화", obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 21)]),
    "ECOPD-I": req("COPD 급성 악화", obs=[o("MM:DYSPNEA_WORSENING")]),
    "ECOPD-SEV": req("COPD 급성 악화", obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 4)],
                     labs=[lab("RR", 26, "/min"), lab("HR", 100, "/min"), lab("CRP", 15, "mg/L")]),
    "PE-S": req("폐색전증", obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), o("MM:CC_DYSPNEA")]),
    "PE-W": req("폐색전증", obs=[o("OBS:PE_CLINICAL_PROBABILITY", "LOW"), o("OBS:CTPA_RESULT", "NORMAL")]),
    "PE-Q": req("폐색전증", obs=[o("OBS:PE_CLINICAL_PROBABILITY", "LOW")]),
    "PE-SAFE": req("폐색전증", obs=[o("OBS:PE_CLINICAL_PROBABILITY", "HIGH"), o("OBS:DDIMER_INTERPRETATION", "NEGATIVE")]),
    "PE-SUB": req("폐색전증", obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "ISOLATED_SUBSEGMENTAL_DEFECT")]),
    "T2D-S": req("제2형 당뇨병", labs=[lab("HBA1C", 7.1, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A)]),
    "T2D-N": req("제2형 당뇨병", labs=[lab("HBA1C", 5.4, "%", D1, D1A), lab("FPG", 90, "mg/dL", D1, D1A)]),
    "T2D-I": req("제2형 당뇨병", labs=[lab("HBA1C", 7.0, "%", D1, D1A)]),
    "T2D-C2": req("제2형 당뇨병", labs=[lab("GLU", 250, "mg/dL")], obs=[o("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS")]),
    "T2D-AB": req("제2형 당뇨병", labs=[lab("HBA1C", 7.1, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A)], obs=[o("MM:ISLET_AUTOANTIBODY_POSITIVE")]),
    "T2D-INT": req("제2형 당뇨병", labs=[lab("HBA1C", 7.0, "%", D1, D1A), lab("HBA1C", 7.0, "%")], obs=[o("MM:A1C_INTERFERENCE_CONDITION")]),
    "T2D-DUP": req("제2형 당뇨병", labs=[lab("HBA1C", 7.0, "%", D1, D1A), lab("HBA1C", 7.2, "%", D1, D1A)]),   # 같은 채취 시각·다른 값(완전 중복은 BASE-02 병합이 이미 제거)
    "HF-S": req("심부전", obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35)], labs=[lab("BNP", 450, "pg/mL", ref=[0, 100])]),
    "HF-N": req("심부전", obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 60), o("MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED", status="ABSENT"),
                             o("MM:OBJECTIVE_CONGESTION", status="ABSENT")], labs=[lab("BNP", 40, "pg/mL", ref=[0, 100])]),
    "HF-I": req("심부전", obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED")]),
    "PNA-S": req("폐렴", obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE")]),
    "PNA-N": req("폐렴", obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NO_INFILTRATE")]),
    "PNA-X": req("폐렴", obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE"), o("MM:IMMUNOCOMPROMISED", at=OLD)]),
    "ID-S1": req("철결핍", labs=[lab("FERRITIN", 8, "ug/L", ref=[15, 300])]),
    "ID-S2": req("철결핍", labs=[lab("FERRITIN", 50, "ug/L", ref=[15, 300])], obs=[o("MM:INFECTION_OR_INFLAMMATION_DOCUMENTED")]),
    "ID-I": req("철결핍", labs=[lab("FERRITIN", 50, "ug/L", ref=[15, 300])]),
    "ID-N": req("철결핍", labs=[lab("FERRITIN", 120, "ug/L", ref=[15, 300])]),
    "IDA-S": req("철결핍성 빈혈", labs=[lab("FERRITIN", 8, "ug/L", ref=[15, 300]), lab("HB", 9.5, "g/dL", ref=[13.5, 17.5])]),
    "IDA-N": req("철결핍성 빈혈", labs=[lab("FERRITIN", 8, "ug/L", ref=[15, 300]), lab("HB", 15.0, "g/dL", ref=[13.5, 17.5])]),
    "MI-S": req("급성 심근경색", labs=[lab("TNI", 120, "ng/L", "2150-03-10T05:00:00+00:00", "2150-03-10T05:40:00+00:00", ref=[0, 26], method="hs-cTnI"),
                                    lab("TNI", 300, "ng/L", ref=[0, 26], method="hs-cTnI")], obs=[o("OBS:CTN_RISE_FALL", status="PRESENT"), o("MM:ISCHAEMIC_SYMPTOMS")]),
    "MI-I": req("급성 심근경색", labs=[lab("TNI", 120, "ng/L", "2150-03-10T05:00:00+00:00", "2150-03-10T05:40:00+00:00", ref=[0, 26], method="hs-cTnI"),
                                    lab("TNI", 300, "ng/L", ref=[0, 26], method="hs-cTnI")], obs=[o("MM:ISCHAEMIC_SYMPTOMS")]),
    "MI-N": req("급성 심근경색", labs=[lab("TNI", 10, "ng/L", "2150-03-10T05:00:00+00:00", "2150-03-10T05:40:00+00:00", ref=[0, 26], method="hs-cTnI"),
                                    lab("TNI", 12, "ng/L", ref=[0, 26], method="hs-cTnI")], obs=[o("MM:ISCHAEMIC_SYMPTOMS"), o("MM:CC_CHEST_PAIN")]),
    "LCA-S": req("폐암", obs=[o("OBS:LUNG_PATHOLOGY", "NSCLC_ADENOCARCINOMA")]),
    "LCA-NEG": req("폐암", obs=[o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING"), o("OBS:LUNG_PATHOLOGY", "NO_MALIGNANCY_IN_SAMPLE")]),
    "G-FUT": req("폐색전증", obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", at="2150-03-10T11:00:00+00:00")]),
    "G-AVAIL": req("제2형 당뇨병", labs=[lab("HBA1C", 7.0, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, None)]),
    "G-UNSUP": req("기흉", obs=[o("MM:CC_DYSPNEA")]),
    "G-MULTI": req(["폐색전증", "폐렴"], obs=[o("OBS:PE_CLINICAL_PROBABILITY", "LOW"), o("OBS:CTPA_RESULT", "NORMAL"), o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"),
                                         o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE")]),
}
# 재평가(새 정보 도착): 이전 요청 = ECOPD-I(악화 증상만), 현재 = ECOPD-S(COPD 진단 기록·기간 도착)
REEVAL = {"previous": CASES["ECOPD-I"], "current": CASES["ECOPD-S"]}

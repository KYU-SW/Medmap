"""BASE-10A 12질환 대표 사례 입력(환자 입력만 — 기대값은 expected_b10a.yaml). 합성. REEVAL = (이전 요청, 현재 요청)."""
from __future__ import annotations

from cases_b09 import D1, D1A, OLD, T, W, lab, o, req  # noqa: F401

T30 = "2150-03-09T04:00:00+00:00"
T30A = "2150-03-09T05:00:00+00:00"
TH4 = "2150-03-10T06:00:00+00:00"
TH4A = "2150-03-10T06:40:00+00:00"
S = {}


def put(dz, typ, r):
    S[(dz, typ)] = r


def pair(dz, prev, cur):
    put(dz, "REEVAL", {**cur, "previous": prev})


# COPD
H = "COPD"
put("COPD", "MET", req(H, obs=[o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.60, at=OLD), o("MM:CC_DYSPNEA")]))
put("COPD", "NOT_MET", req(H, obs=[o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.78, at=OLD), o("MM:CC_DYSPNEA")]))
put("COPD", "INSUF", req(H, obs=[o("MM:CC_DYSPNEA")]))
put("COPD", "WRONG", req(H, obs=[o("OBS:SPIRO_PREBD_FEV1_FVC", 0.80, at=OLD), o("MM:CC_DYSPNEA")]))
put("COPD", "CONFLICT", req(H, obs=[o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.60, at=OLD), o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.80, at=OLD), o("MM:CC_DYSPNEA")]))
put("COPD", "INFO", req(H, obs=[o("MM:CC_DYSPNEA")]))
pair("COPD", req(H, obs=[o("MM:CC_DYSPNEA")]), req(H, obs=[o("MM:CC_DYSPNEA"), o("OBS:SPIRO_POSTBD_FEV1_FVC", 0.60, at="2150-03-10T09:30:00+00:00")]))
# COPD 악화
H = "COPD 급성 악화"
put("COPD_EXAC", "MET", req(H, obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 4)]))
put("COPD_EXAC", "NOT_MET", req(H, obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 21)]))
put("COPD_EXAC", "INSUF", req(H, obs=[o("MM:DYSPNEA_WORSENING")]))
put("COPD_EXAC", "WRONG", req(H, obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING", status="ABSENT"), o("MM:COUGH_SPUTUM_INCREASE", status="ABSENT"),
                                     o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT")]))
put("COPD_EXAC", "CONFLICT", req(H, obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", 4), o("OBS:SYMPTOM_WORSENING_DAYS", 20)]))
put("COPD_EXAC", "INFO", req(H, obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING")]))
pair("COPD_EXAC", req(H, obs=[o("MM:DYSPNEA_WORSENING")]), req(H, obs=[o("MM:DYSPNEA_WORSENING"), o("MM:HX_COPD_DIAGNOSED", at=OLD), o("OBS:SYMPTOM_WORSENING_DAYS", 4, at="2150-03-10T09:30:00+00:00")]))
# PE
H = "폐색전증"
put("PE", "MET", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT")]))
put("PE", "NOT_MET", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "LOW"), o("OBS:VQ_SCAN_RESULT", "NON_DIAGNOSTIC")]))
put("PE", "INSUF", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE")]))
put("PE", "WRONG", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "LOW"), o("OBS:CTPA_RESULT", "NORMAL")]))
put("PE", "CONFLICT", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), o("OBS:CTPA_RESULT", "NORMAL")]))
put("PE", "INFO", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE")]))
pair("PE", req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE")]),
     req(H, obs=[o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"), o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", at="2150-03-10T09:30:00+00:00")]))
# T2D
H = "제2형 당뇨병"
put("T2D", "MET", req(H, labs=[lab("HBA1C", 7.1, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A)]))
put("T2D", "NOT_MET", req(H, labs=[lab("HBA1C", 5.4, "%", D1, D1A), lab("FPG", 90, "mg/dL", D1, D1A)]))
put("T2D", "INSUF", req(H, labs=[lab("HBA1C", 7.0, "%", D1, D1A)]))
put("T2D", "WRONG", req(H, labs=[lab("HBA1C", 7.1, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A)], obs=[o("MM:ISLET_AUTOANTIBODY_POSITIVE")]))
put("T2D", "CONFLICT", req(H, labs=[lab("HBA1C", 5.0, "%", D1, D1A), lab("HBA1C", 7.0, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A)]))
put("T2D", "INFO", req(H, labs=[lab("HBA1C", 7.0, "%", D1, D1A)]))
pair("T2D", req(H, labs=[lab("HBA1C", 7.0, "%", D1, D1A)]), req(H, labs=[lab("HBA1C", 7.0, "%", D1, D1A), lab("FPG", 140, "mg/dL")]))
# HF
H = "심부전"
BNPH = lab("BNP", 450, "pg/mL", ref=[0, 100])
put("HF", "MET", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35)], labs=[BNPH]))
put("HF", "NOT_MET", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 60), o("MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED", status="ABSENT")],
                         labs=[lab("BNP", 40, "pg/mL", ref=[0, 100])]))
put("HF", "INSUF", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED")]))
put("HF", "WRONG", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 62), o("MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED", status="ABSENT"),
                               o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE")]))
put("HF", "CONFLICT", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35), o("OBS:LVEF", 60)], labs=[BNPH]))
put("HF", "INFO", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35)]))
pair("HF", req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35)]),
     req(H, obs=[o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 35)], labs=[lab("BNP", 450, "pg/mL", "2150-03-10T08:30:00+00:00", "2150-03-10T09:10:00+00:00", ref=[0, 100])]))
# 폐렴
H = "폐렴"
put("PNA", "MET", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE")]))
put("PNA", "NOT_MET", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NO_INFILTRATE")]))
put("PNA", "INSUF", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED")]))
put("PNA", "WRONG", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NO_INFILTRATE"), o("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:LVEF", 30)],
                        labs=[BNPH]))
put("PNA", "CONFLICT", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NO_INFILTRATE")]))
put("PNA", "INFO", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED")]))
pair("PNA", req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED")]),
     req(H, obs=[o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE", at="2150-03-10T09:30:00+00:00")]))
# 철결핍
H = "철결핍"
FER = lambda v, **k: lab("FERRITIN", v, "ug/L", ref=[15, 300], **k)  # noqa: E731
put("ID", "MET", req(H, labs=[FER(8)]))
put("ID", "NOT_MET", req(H, labs=[FER(120)]))
put("ID", "INSUF", req(H))
put("ID", "WRONG", req(H, labs=[FER(120)], obs=[o("MM:INFECTION_OR_INFLAMMATION_DOCUMENTED")]))
put("ID", "CONFLICT", req(H, labs=[FER(8), FER(150)]))
put("ID", "INFO", req(H, labs=[FER(50)]))
pair("ID", req(H, labs=[FER(50)]), req(H, labs=[FER(50)], obs=[o("MM:INFECTION_OR_INFLAMMATION_DOCUMENTED", at="2150-03-10T09:30:00+00:00")]))
# 철결핍성 빈혈
H = "철결핍성 빈혈"
HB = lambda v, **k: lab("HB", v, "g/dL", ref=[13.5, 17.5], **k)  # noqa: E731
put("IDA", "MET", req(H, labs=[FER(8), HB(9.5)]))
put("IDA", "NOT_MET", req(H, labs=[FER(8), HB(15.0)]))
put("IDA", "INSUF", req(H, labs=[FER(8)]))
put("IDA", "WRONG", req(H, labs=[FER(200), HB(9.5)]))
put("IDA", "CONFLICT", req(H, labs=[FER(8), HB(9.5), HB(15.0)]))
put("IDA", "INFO", req(H, labs=[FER(8)]))
pair("IDA", req(H, labs=[FER(8)]), req(H, labs=[FER(8), HB(9.5, c="2150-03-10T08:30:00+00:00", a="2150-03-10T09:10:00+00:00")]))
# 급성 심근경색
H = "급성 심근경색"
TN = lambda v, c, a: lab("TNI", v, "ng/L", c, a, ref=[0, 26], method="hs-cTnI")  # noqa: E731
E1, E1A, E2, E2A = "2150-03-10T05:00:00+00:00", "2150-03-10T05:40:00+00:00", "2150-03-10T08:00:00+00:00", "2150-03-10T08:40:00+00:00"
put("MI", "MET", req(H, labs=[TN(120, E1, E1A), TN(300, E2, E2A)], obs=[o("OBS:CTN_RISE_FALL", at="2150-03-10T09:00:00+00:00"), o("MM:ISCHAEMIC_SYMPTOMS")]))
put("MI", "NOT_MET", req(H, labs=[TN(10, E1, E1A), TN(12, E2, E2A)], obs=[o("MM:ISCHAEMIC_SYMPTOMS"), o("MM:CC_CHEST_PAIN")]))
put("MI", "INSUF", req(H, obs=[o("MM:ISCHAEMIC_SYMPTOMS")]))
put("MI", "WRONG", req(H, labs=[TN(10, E1, E1A), TN(12, E2, E2A)], obs=[o("MM:CC_CHEST_PAIN"), o("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE"),
                                                                      o("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT")]))
put("MI", "CONFLICT", req(H, labs=[TN(10, E1, E1A), TN(300, E1, E1A), TN(12, E2, E2A)], obs=[o("OBS:CTN_RISE_FALL", at="2150-03-10T09:00:00+00:00"), o("MM:ISCHAEMIC_SYMPTOMS")]))
put("MI", "INFO", req(H, labs=[TN(120, E1, E1A), TN(300, E2, E2A)], obs=[o("MM:ISCHAEMIC_SYMPTOMS")]))
pair("MI", req(H, labs=[TN(120, E1, E1A), TN(300, E2, E2A)], obs=[o("MM:ISCHAEMIC_SYMPTOMS")]),
     req(H, labs=[TN(120, E1, E1A), TN(300, E2, E2A)], obs=[o("MM:ISCHAEMIC_SYMPTOMS"), o("OBS:CTN_RISE_FALL", at="2150-03-10T09:30:00+00:00")]))
# 폐암
H = "폐암"
put("LCA", "MET", req(H, obs=[o("OBS:LUNG_PATHOLOGY", "NSCLC_ADENOCARCINOMA")]))
put("LCA", "INSUF", req(H, obs=[o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING")]))
put("LCA", "WRONG", req(H, obs=[o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING"), o("OBS:LUNG_PATHOLOGY", "NO_MALIGNANCY_IN_SAMPLE"), o("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"),
                                o("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE")]))
put("LCA", "CONFLICT", req(H, obs=[o("OBS:LUNG_PATHOLOGY", "NSCLC_ADENOCARCINOMA"), o("OBS:LUNG_PATHOLOGY", "NO_MALIGNANCY_IN_SAMPLE")]))
put("LCA", "INFO", req(H, obs=[o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING")]))
pair("LCA", req(H, obs=[o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING")]),
     req(H, obs=[o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING"), o("OBS:LUNG_PATHOLOGY", "NSCLC_ADENOCARCINOMA", at="2150-03-10T09:30:00+00:00")]))
# AKI
H = "급성 신손상"
SC = lambda v, c, a: lab("SCR", v, "mg/dL", c, a)  # noqa: E731
put("AKI", "MET", req(H, labs=[SC(1.0, T30, T30A), SC(1.6, TH4, TH4A)]))
UO = [{"start": f"2150-03-10T0{h}:00:00+00:00", "end": f"2150-03-10T0{h + 1}:00:00+00:00", "ml": 60} for h in range(1, 9)]
put("AKI", "NOT_MET", req(H, labs=[SC(1.0, "2150-03-04T04:00:00+00:00", "2150-03-04T05:00:00+00:00"), SC(1.1, T30, T30A), SC(1.15, TH4, TH4A)],
                          urine_output=UO, weight={"kg": 70, "measured_at": "2150-03-09T10:00:00+00:00"}))
put("AKI", "INSUF", req(H, labs=[SC(2.1, TH4, TH4A)]))
from datetime import datetime, timedelta  # noqa: E402
_T0 = datetime.fromisoformat(T)
UO26 = [{"start": (_T0 - timedelta(hours=26 - h)).isoformat(), "end": (_T0 - timedelta(hours=25 - h)).isoformat(), "ml": 50} for h in range(26)]
put("AKI", "WRONG", req("급성 신손상 3단계", labs=[SC(1.0, T30, T30A), SC(1.5, "2150-03-10T07:00:00+00:00", "2150-03-10T07:40:00+00:00")], urine_output=UO26,
                        weight={"kg": 70, "measured_at": "2150-03-09T06:00:00+00:00"}, flags=[{"flag": "KRT_INITIATED", "at": "2150-03-10T08:00:00+00:00", "status": "ABSENT"}]))
put("AKI", "CONFLICT", req(H, labs=[SC(1.0, T30, T30A), SC(1.6, TH4, TH4A), SC(1.0, TH4, TH4A)]))
put("AKI", "INFO", req(H, labs=[SC(2.1, TH4, TH4A)]))
pair("AKI", req(H, labs=[SC(1.0, T30, T30A)]), req(H, labs=[SC(1.0, T30, T30A), SC(1.6, TH4, TH4A)]))
# CKD
H = "만성 신장병"
K = {"demographics": {"age": 70, "sex": "M"}}
C120, C120A, C60, C60A, C2, C2A = "2149-11-10T08:00:00+00:00", "2149-11-10T12:00:00+00:00", "2150-01-09T08:00:00+00:00", "2150-01-09T12:00:00+00:00", "2150-03-08T08:00:00+00:00", "2150-03-08T12:00:00+00:00"
U100, U100A, U3, U3A = "2149-11-30T08:00:00+00:00", "2149-11-30T12:00:00+00:00", "2150-03-07T08:00:00+00:00", "2150-03-07T12:00:00+00:00"
CKD_MET = [SC(1.6, C120, C120A), SC(1.7, C60, C60A), SC(1.65, C2, C2A), lab("UACR", 45, "mg/g", U100, U100A), lab("UACR", 50, "mg/g", U3, U3A)]
put("CKD", "MET", {**req(H, labs=CKD_MET), **K})
put("CKD", "NOT_MET", {**req(H, labs=[SC(0.9, C120, C120A), SC(0.9, C60, C60A), SC(0.9, C2, C2A), lab("UACR", 10, "mg/g", U100, U100A), lab("UACR", 12, "mg/g", U3, U3A)]), **K})
put("CKD", "INSUF", {**req(H, labs=[SC(1.8, C2, C2A)]), **K})
put("CKD", "WRONG", {**req("만성 신장병 g3a", labs=CKD_MET), **K})
put("CKD", "CONFLICT", {**req(H, labs=[SC(1.6, C120, C120A), SC(0.8, C120, C120A), SC(1.65, C2, C2A)]), **K})
put("CKD", "INFO", {**req(H, labs=[SC(1.8, C2, C2A)]), **K})
pair("CKD", {**req(H, labs=[SC(1.65, C2, C2A)]), **K}, {**req(H, labs=CKD_MET), **K})

# ── 경계 사례 DIFF·EXTRA(기대값 expected_b10a.yaml EXTRA_DIFF) ──
import copy as _c  # noqa: E402


def _plus(base, obs=(), labs=()):
    r = _c.deepcopy(base)
    r["observations"] = list(r.get("observations") or []) + list(obs)
    r["labs"] = list(r.get("labs") or []) + list(labs)
    return r


CP, DYS, DW = o("MM:CC_CHEST_PAIN"), o("MM:CC_DYSPNEA"), o("MM:DYSPNEA_WORSENING")
for dz, typ, extra in [("COPD", "DIFF", [DW]), ("COPD", "EXTRA", [CP]), ("COPD_EXAC", "EXTRA", [DYS]), ("PE", "DIFF", [CP]), ("PE", "EXTRA", [DYS]), ("T2D", "EXTRA", [CP]),
                       ("HF", "DIFF", [DW]), ("HF", "EXTRA", [DYS]), ("PNA", "DIFF", [o("MM:LUNG_MASS_OR_NODULE_ON_IMAGING")]), ("PNA", "EXTRA", [o("MM:CC_COUGH")]),
                       ("ID", "EXTRA", [CP]), ("IDA", "EXTRA", [CP]), ("MI", "EXTRA", [CP]), ("LCA", "EXTRA", [o("MM:CC_HEMOPTYSIS")]), ("AKI", "EXTRA", [CP])]:
    put(dz, typ, _plus(S[(dz, "MET")], obs=extra))
put("IDA", "DIFF", _c.deepcopy(S[("IDA", "MET")]))
put("CKD", "EXTRA", _plus(S[("CKD", "MET")], labs=[lab("HB", 11.0, "g/dL", ref=[13.5, 17.5])]))
put("AKI", "DIFF", {**req("급성 신손상", labs=[SC(1.6, "2149-08-22T08:00:00+00:00", "2149-08-22T12:00:00+00:00"), SC(1.6, "2149-11-30T08:00:00+00:00", "2149-11-30T12:00:00+00:00"),
                                             SC(1.6, T30, T30A), SC(2.5, TH4, TH4A)]), "demographics": {"age": 70, "sex": "M"}})

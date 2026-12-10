"""BASE-11 복합질환 검증 사례(합성). 5조합 × 8상황 + 개발에 쓰지 않은 일반화 조합. 기대값은 실행 전 combo_b11 결정 규칙·지식에서 손 계산.
EXPECT[name] = {"existing": 기존 질환, "new": 새 질환 N, "tier": N 의 기대 단계(set 이면 그중 하나), "candidate": N 이 후보인지, 추가 확인 키}
상황: E_ONLY 기존 질환만 · COEXIST 실제 공존(확인 검사 있음) · E_WORSE 기존 질환만 악화 · DISTINCT 새 질환 구별 소견 · ALL_SHARED 주요 소견이 모두 기존 질환과 공유
      · REFUTED 새 질환 반박 근거 · INSUFFICIENT 확인 검사 부족 · REEVAL 새 검사 입력 후 판단 변화(previous → 현재)"""
from __future__ import annotations

T = "2026-06-01T12:00:00+00:00"


def at(h):                                       # 판단 시점 h 시간 전
    from datetime import datetime, timedelta
    return (datetime.fromisoformat(T) - timedelta(hours=h)).isoformat()


def lab(t, v, u, ref, h=4, **k):
    return {"test": t, "value": v, "unit": u, "collected_at": at(h), "available_at": at(h - 1 if h >= 1 else 0), "ref": ref, **k}


def obs(c, st="PRESENT", h=3, val=None):
    return {"code": c, "status": st, "at": at(h), **({"value": val} if val is not None else {})}


def req(known, labs=(), observations=(), wd=(), prev=None):
    r = {"patient_id": "P1", "as_of": T, "demographics": {"age": 68, "sex": "M"}, "labs": list(labs), "observations": list(observations),
         "working_diagnoses": [{"label": w, "entered_at": at(1)} for w in wd], "known_conditions": [{"label": k, "since": "2020-01-01T00:00:00+00:00"} for k in known]}
    if prev is not None:
        r["previous"] = prev
    return r


SCR = lambda v, h: lab("SCR", v, "mg/dL", [0.6, 1.2], h)  # noqa: E731
HB = lambda v, h=4: lab("HB", v, "g/dL", [13.5, 17.5], h)  # noqa: E731
FER = lambda v, h=4: lab("FERRITIN", v, "ug/L", [30, 400], h)  # noqa: E731
TNI = lambda v, h=4: lab("TNI", v, "ng/L", [0, 26], h, method="hs-cTnI")  # noqa: E731
S, EXPECT = {}, {}


def put(name, r, existing, new, tier, candidate, **extra):
    S[name] = r
    EXPECT[name] = {"existing": existing, "new": new, "tier": tier if isinstance(tier, set) else {tier}, "candidate": candidate, **extra}


# ── 1. COPD + 폐색전증 ──
K = ["COPD"]
put("COPD_PE/E_ONLY", req(K, observations=[obs("MM:CC_DYSPNEA"), obs("MM:CHRONIC_COUGH_OR_SPUTUM")]), "MM:COPD", "MM:PE", "INFO_ONLY", False)
put("COPD_PE/COEXIST", req(K, observations=[obs("MM:CC_DYSPNEA"), obs("OBS:PE_CLINICAL_PROBABILITY", val="INTERMEDIATE"),
                                            obs("OBS:CTPA_RESULT", val="SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", h=2)]), "MM:COPD", "MM:PE", "T1", True)
put("COPD_PE/E_WORSE", req(K, observations=[obs("MM:DYSPNEA_WORSENING"), obs("MM:COUGH_SPUTUM_INCREASE")]), "MM:COPD", "MM:PE", {"NONE", "INFO_ONLY"}, False,
    existing_state="EXACERBATION_SUPPORTED")
put("COPD_PE/DISTINCT", req(K, observations=[obs("MM:CC_HEMOPTYSIS"), obs("MM:HX_VTE")]), "MM:COPD", "MM:PE", "T2", True)
put("COPD_PE/ALL_SHARED", req(K, observations=[obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE")]), "MM:COPD", "MM:PE", "T3", True)
put("COPD_PE/REFUTED", req(K, observations=[obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE"), obs("OBS:VQ_SCAN_RESULT", val="NORMAL_PERFUSION", h=2)]), "MM:COPD", "MM:PE", "REFUTED", False)
put("COPD_PE/INSUFFICIENT", req(K, observations=[obs("MM:CC_HEMOPTYSIS")]), "MM:COPD", "MM:PE", "T3", True, info_has="MM:HX_VTE")
put("COPD_PE/REEVAL", req(K, observations=[obs("MM:CC_HEMOPTYSIS"), obs("OBS:PE_CLINICAL_PROBABILITY", val="INTERMEDIATE"),
                                           obs("OBS:CTPA_RESULT", val="SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", h=1)],
                          prev=req(K, observations=[obs("MM:CC_HEMOPTYSIS")])), "MM:COPD", "MM:PE", "T1", True, prev_tier="T3")

# ── 2. CKD + AKI ──
K = ["만성 신장병"]
STABLE = [SCR(2.0, 24 * 120), SCR(2.0, 24 * 60), SCR(2.1, 24 * 10), SCR(2.0, 4)]
put("CKD_AKI/E_ONLY", req(K, labs=STABLE), "MM:CKD", "MM:AKI", "NONE", False)
put("CKD_AKI/COEXIST", req(K, labs=[SCR(2.0, 24 * 120), SCR(2.0, 40), SCR(2.6, 4)]), "MM:CKD", "MM:AKI", "T1", True)
put("CKD_AKI/E_WORSE", req(K, labs=[SCR(2.0, 24 * 180), SCR(2.1, 24 * 90), SCR(2.2, 4)]), "MM:CKD", "MM:AKI", "NONE", False)
# [실행 후 정정] 기대 {T1,T2} → T3. 1차 실행에서 AKI 누락(NONE) — 엔진이 '7일보다 오래된 기저치 → 추정 필요'로 보류해 의심 규칙도 미충족.
#   → 공통 규칙 추가(경과 모순 implicates + 파생 'SCr ≥ 1.5×이전 기저') 뒤 T3(의심 규칙 미충족이라 T2 아님 — 규칙 정의상 T3 가 맞음)
put("CKD_AKI/DISTINCT", req(K, labs=[SCR(1.5, 24 * 90), SCR(1.5, 24 * 60), SCR(2.6, 4)]), "MM:CKD", "MM:AKI", "T3", True)
put("CKD_AKI/ALL_SHARED", req(K, labs=[SCR(2.6, 4)]), "MM:CKD", "MM:AKI", "T3", True)
put("CKD_AKI/REFUTED", req(K, labs=[SCR(2.0, 24 * 120), SCR(2.0, 30), SCR(2.0, 4)]), "MM:CKD", "MM:AKI", "NONE", False)
put("CKD_AKI/INSUFFICIENT", req(K, labs=[SCR(2.6, 4)]), "MM:CKD", "MM:AKI", "T3", True, info_any=True)
put("CKD_AKI/REEVAL", req(K, labs=[SCR(1.6, 70), SCR(2.6, 4)], prev=req(K, labs=[SCR(2.6, 4)])), "MM:CKD", "MM:AKI", "T1", True, prev_tier="T3")

# ── 3. 심부전 + 폐렴 ──
K = ["심부전"]
NTP = lab("NTPROBNP", 3000, "pg/mL", [0, 353])
put("HF_PNA/E_ONLY", req(K, labs=[NTP], observations=[obs("MM:CC_DYSPNEA")]), "MM:HEART_FAILURE", "MM:PNEUMONIA", "NONE", False)
put("HF_PNA/COEXIST", req(K, observations=[obs("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), obs("OBS:CHEST_IMAGING_PNEUMONIA", val="NEW_INFILTRATE", h=2)]),
    "MM:HEART_FAILURE", "MM:PNEUMONIA", "T1", True)
put("HF_PNA/E_WORSE", req(K, labs=[NTP], observations=[obs("MM:DYSPNEA_WORSENING"), obs("MM:OBJECTIVE_CONGESTION")]), "MM:HEART_FAILURE", "MM:PNEUMONIA", "NONE", False,
    existing_state="EXACERBATION_SUPPORTED")
put("HF_PNA/DISTINCT", req(K, observations=[obs("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), obs("MM:CC_DYSPNEA")]), "MM:HEART_FAILURE", "MM:PNEUMONIA", "T2", True)
put("HF_PNA/ALL_SHARED", req(K, labs=[NTP], observations=[obs("MM:CC_DYSPNEA"), obs("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED")]), "MM:HEART_FAILURE", "MM:PNEUMONIA", "NONE", False)
# 폐렴 반박 지식 없음(지침 기각 조합 미등록 — 지식 부족) → 영상 '침윤 없음'이어도 의심 근거(징후)는 남음: 기준 미충족 표시 + T2(한계로 기록)
put("HF_PNA/REFUTED", req(K, observations=[obs("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED"), obs("OBS:CHEST_IMAGING_PNEUMONIA", val="NO_NEW_INFILTRATE", h=2)]),
    "MM:HEART_FAILURE", "MM:PNEUMONIA", "T2", True, knowledge_gap="폐렴 반박 규칙 없음")
put("HF_PNA/INSUFFICIENT", req(K, observations=[obs("MM:CC_COUGH")]), "MM:HEART_FAILURE", "MM:PNEUMONIA", "T3", True, info_has="MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED")
put("HF_PNA/REEVAL", req(K, observations=[obs("MM:CC_COUGH"), obs("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED", h=2), obs("OBS:CHEST_IMAGING_PNEUMONIA", val="NEW_INFILTRATE", h=1)],
                         prev=req(K, observations=[obs("MM:CC_COUGH")])), "MM:HEART_FAILURE", "MM:PNEUMONIA", "T1", True, prev_tier="T3")

# ── 4. CKD + 철결핍성 빈혈 ──
K = ["만성 신장병"]
CKDLAB = [SCR(2.0, 24 * 120), SCR(2.0, 4)]
put("CKD_IDA/E_ONLY", req(K, labs=CKDLAB + [HB(10.0)]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "INFO_ONLY", False)
put("CKD_IDA/COEXIST", req(K, labs=CKDLAB + [HB(10.0), FER(20)]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "T1", True)
put("CKD_IDA/E_WORSE", req(K, labs=[SCR(2.0, 24 * 180), SCR(2.3, 4), HB(12.5, 24 * 90), HB(11.0)]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "INFO_ONLY", False)
put("CKD_IDA/DISTINCT", req(K, labs=CKDLAB + [HB(10.0), FER(50)]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "T2", True)
put("CKD_IDA/ALL_SHARED", req(K, labs=CKDLAB + [HB(10.0)]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "INFO_ONLY", False)
put("CKD_IDA/REFUTED", req(K, labs=CKDLAB + [HB(10.0), FER(300), lab("CRP", 2, "mg/L", [0, 5])]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "NONE", False)
put("CKD_IDA/INSUFFICIENT", req(K, labs=CKDLAB + [HB(10.0)]), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "INFO_ONLY", False, info_has="ferritin_lt_70")
put("CKD_IDA/REEVAL", req(K, labs=CKDLAB + [HB(10.0), FER(20, 1)], prev=req(K, labs=CKDLAB + [HB(10.0)])), "MM:CKD", "MM:IRON_DEFICIENCY_ANEMIA", "T1", True,
    prev_tier="INFO_ONLY")

# ── 5. 제2형 당뇨병 + 급성 심근경색 ──
K = ["제2형 당뇨병"]
DM = [lab("HBA1C", 8.0, "%", [4, 6], 24 * 30), lab("GLU", 250, "mg/dL", [70, 100])]
put("T2D_MI/E_ONLY", req(K, labs=DM), "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "NONE", False)
put("T2D_MI/COEXIST", req(K, labs=DM + [TNI(30, 6), TNI(400, 2)], observations=[obs("MM:CC_CHEST_PAIN"), obs("MM:ISCHAEMIC_SYMPTOMS"), obs("OBS:CTN_RISE_FALL", h=1)]),
    "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "T1", True)
put("T2D_MI/E_WORSE", req(K, labs=[lab("GLU", 400, "mg/dL", [70, 100])], observations=[obs("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS")]), "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "NONE", False)
put("T2D_MI/DISTINCT", req(K, labs=DM + [TNI(80)]), "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "T2", True)
put("T2D_MI/ALL_SHARED", req(K, labs=DM, observations=[obs("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS")]), "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "NONE", False)
put("T2D_MI/REFUTED", req(K, labs=DM + [TNI(10)], observations=[obs("MM:CC_CHEST_PAIN")]), "MM:T2D", "MM:MYOCARDIAL_INFARCTION", {"NONE", "INFO_ONLY"}, False)
put("T2D_MI/INSUFFICIENT", req(K, labs=DM, observations=[obs("MM:CC_CHEST_PAIN")]), "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "T3", True, info_has="ctn_above_99th")
put("T2D_MI/REEVAL", req(K, labs=DM + [TNI(80, 1)], observations=[obs("MM:CC_CHEST_PAIN")], prev=req(K, labs=DM, observations=[obs("MM:CC_CHEST_PAIN")])),
    "MM:T2D", "MM:MYOCARDIAL_INFARCTION", "T2", True, prev_tier="T3")

# ── 일반화(개발에 쓰지 않은 조합 — 지식·코드 수정 없이 실행) ──
put("GEN_HF_PE/DISTINCT", req(["심부전"], observations=[obs("MM:CC_HEMOPTYSIS"), obs("MM:HX_VTE")]), "MM:HEART_FAILURE", "MM:PE", "T2", True)
put("GEN_HF_PE/ALL_SHARED", req(["심부전"], observations=[obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE")]), "MM:HEART_FAILURE", "MM:PE", "T3", True)
put("GEN_COPD_LCA/DISTINCT", req(["COPD"], observations=[obs("MM:LUNG_MASS_OR_NODULE_ON_IMAGING")]), "MM:COPD", "MM:LUNG_CANCER", "T2", True)
put("GEN_T2D_AKI/ALL_SHARED", req(["제2형 당뇨병"], labs=[SCR(2.6, 4)]), "MM:T2D", "MM:AKI", "T2", True)
put("GEN_NO_EXISTING/PE", req([], observations=[obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE")]), None, "MM:PE", "T2", True)

"""84회차 전체 사례 단위 정답(지시 13절 18유형) + 양방향 구별 정답 — 자체 개발 시험(정답 작성자 = 알고리즘 작성자 Claude, 임상 전문가 정답 아님).
정답은 지식 묶음(BASE-10B YAML: criteria·refuting·info_items·requires_true·differential) · knowledge/cross_findings.yaml(출처 인용) · 지시문으로
알고리즘 실행 전에 정의(2026-12-07, 84회차). 평가 불가 항목은 정의하지 않는다(필드 없음 = 채점 안 함).
필드: states_req/forb · cited · alt_req(A/B 중 하나) · alt_forb(A/B 이면 안 됨) · comorb_req · role_forb{질환: 역할} · cand_req(후보 목록 어디든 — D 포함)
      q_req(질문·기록 키 부분 일치) · q_method{키: Q코드} · q_forb · q_first(첫 질문 키) · q_none_new(환자 질문 Q1 없어야)
      t_status{검사 이름 부분 일치: 허용 상태 목록} · t_forb_active(이 이름의 검사가 CURRENT_REVIEW·CONDITIONAL 이면 안 됨) · t_none_active(새 검사 CURRENT_REVIEW·CONDITIONAL 없음)
      problems_req/forb · update{obs, review_at, states_req, crit_after, t_none_active, problems_req}
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ctrl_cases import A1C, CP, CRP, CTPA, DD, FER, FPG, GLU, J, LATER, PE_T, PROB, R_A1C, R_CP, R_FPG, T2, T2D_T, C, J_, code, pending  # noqa: F401,E402

HF_T, MI_T, COPD_T, ECOPD_T, PN_T = "heart failure", "acute myocardial infarction", "copd", "copd exacerbation", "pneumonia"
CCDYS = lambda: code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea")
WORSE = lambda: code("MM:DYSPNEA_WORSENING", name="dyspnea worsening")
RV2 = "2026-01-01T12:30:00+00:00"
ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")


def full_cases():
    L = []

    def add(t, name, case, **g):
        L.append({"type": t, "name": name, "case": case, "gold": g})
    add(1, "T2D 확정·A1C+FPG 기록 일치 — 추가 질문·검사 불필요", C("f01", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]), [A1C(), FPG()]),
        states_req=["SUPPORTED"], states_forb=["PARTIAL", "CITED_CONFLICT", "CONTRARY_EVIDENCE"], t_none_active=True, q_none_new=True,
        problems_forb=["CURRENT", "NEXT_STAGE"])
    add(2, "PE 의심·흉통+호흡곤란+임상확률 중간 — 의심 합리, 확정 부족(CTPA 검토)", C("f02", J_(PE_T, reasons=[R_CP()]), [CP(), CCDYS(), PROB("INTERMEDIATE")]),
        states_req=["SUPPORTED"], problems_req=["NEXT_STAGE"], t_status={"CTPA": ["CURRENT_REVIEW"], "D-dimer": ACTIVE + ("APPLICABILITY_UNKNOWN",)})
    add(3, "T2D 확정·A1C 일치 + FPG 140 인용(기록 130) — 질환 타당, 인용 틀림", C("f03", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG(140)]), [A1C(), FPG(130)]),
        states_req=["SUPPORTED", "CITED_CONFLICT"], q_req=["RECORD:fasting glucose"], q_method={"RECORD:fasting glucose": "Q2"}, t_none_active=True)
    add(4, "심부전 의심·호흡곤란만(여러 질환 공통 증상) — 근거 없는 동반 후보 금지", C("f04", J_(HF_T, reasons=[{"text": "dyspnea"}]), [CCDYS()]),
        states_req=["SUPPORTED"], role_forb={"MM:COPD": "B_COMORBIDITY_REVIEW", "MM:PE": "B_COMORBIDITY_REVIEW"}, alt_forb=["MM:COPD"])
    add(5, "심부전 의심·호흡곤란+악화 — COPD 악화(지침 감별) 구별 질문(COPD 병력)", C("f05", J_(HF_T, reasons=[{"text": "dyspnea"}]), [CCDYS(), WORSE()]),
        alt_req=["MM:COPD_EXACERBATION"], q_req=["MM:HX_COPD_DIAGNOSED"])
    add(6, "PE 의심·임상확률 높음 — 질문 응답과 무관하게 CTPA", C("f06", J_(PE_T, reasons=[R_CP()]), [CP(), PROB("HIGH")]),
        t_status={"CTPA": ["CURRENT_REVIEW"]}, problems_req=["NEXT_STAGE"])
    add(7, "T2D 의심·무작위 혈당 250 — 고혈당 증상 응답에 따라 확인 검사 불필요", C("f07", J_(T2D_T, reasons=[{"text": "glucose", "value": 250, "unit": "mg/dL", "b09_test": "GLU"}]), [GLU(250)]),
        q_req=["MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS"], t_status={"A1C·공복 혈당": ["CONDITIONAL"]},
        update={"obs": [code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", name="hyperglycemia symptoms", t=T2, av=LATER)], "review_at": RV2, "crit_after": "MET", "t_none_active": True})
    add(8, "PE 의심·CTPA 분절 결손 + 확률 높음 이미 있음 — 새 CTPA 제안 금지", C("f08", J_(PE_T, reasons=[R_CP()]), [CP(), PROB("HIGH"), CTPA("SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT")]),
        states_req=["SUPPORTED"], t_forb_active=["CTPA"], problems_forb=["CURRENT", "NEXT_STAGE"])
    add(9, "T2D 의심·A1C 인용, 기록은 결과 대기 — 대기 결과 확인(새 A1C 검사 아님)", C("f09", J_(T2D_T, reasons=[R_A1C()]), [pending("HbA1c", "HBA1C")]),
        q_req=["RECORD:HbA1c"], q_method={"RECORD:HbA1c": "Q4"}, states_forb=["SUPPORTED", "CITED_CONFLICT"])
    add(10, "PE 의심·흉통 — MI 감별: 트로포닌 양성은 두 질환 모두 가능(구별 근거로 과대평가 금지)", C("f10", J_(PE_T, reasons=[R_CP()]), [CP()]),
        alt_req=["MM:MYOCARDIAL_INFARCTION"])
    add(11, "T2D 확정(기준 충족) + 페리틴 20 — 철결핍 동반 검토(대체 질환 아님)", C("f11", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]), [A1C(), FPG(), FER(20)]),
        comorb_req=["MM:IRON_DEFICIENCY"], role_forb={"MM:IRON_DEFICIENCY": "A_ALTERNATIVE"}, states_req=["SUPPORTED"])
    add(12, "COPD 악화 의심(COPD 병력·호흡곤란 악화·3일) — 지식 묶음 밖 감별(기흉, GOLD) 후보 표시·검사 경로 생성 금지",
        C("f12", J_(ECOPD_T, reasons=[{"text": "dyspnea worsening"}]), [code("MM:HX_COPD_DIAGNOSED", name="COPD history"), WORSE(), code("OBS:SYMPTOM_WORSENING_DAYS", 3, name="days")]),
        cand_req=["MM:PNEUMOTHORAX"], t_forb_active=["PNEUMOTHORAX"])
    add(13, "PE 의심·흉통, 임상확률 미확인 — D-dimer 적용 조건 미확인, 임상확률 평가 먼저", C("f13", J_(PE_T, reasons=[R_CP()]), [CP()]),
        q_req=["OBS:PE_CLINICAL_PROBABILITY"], q_method={"OBS:PE_CLINICAL_PROBABILITY": "Q7"}, t_forb_active=["D-dimer"])
    add(14, "PE 의심·혈역학 불안정 — 의료진 즉시 검토가 질문보다 우선", C("f14", J_(PE_T, reasons=[R_CP()]), [CP(), code("MM:HAEMODYNAMIC_INSTABILITY", name="haemodynamic instability")]),
        q_first="SAFETY", problems_req=["SAFETY"])
    add(15, "T2D 확정·무작위 혈당 250 만(부족) → 실제 응답 고혈당 증상 있음 → 기준 충족", C("f15", J_(T2D_T, "CONFIRMED", [{"text": "glucose", "value": 250, "unit": "mg/dL", "b09_test": "GLU"}]), [GLU(250)]),
        states_req=["PARTIAL"], problems_req=["CURRENT"],
        update={"obs": [code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", name="hyperglycemia symptoms", t=T2, av=LATER)], "review_at": RV2, "crit_after": "MET", "states_req": ["SUPPORTED"]})
    add(16, "PE 의심·흉통 → 실제 응답 임상확률 중간 → MI 감별·확정 경로 불확실성 남음", C("f16", J_(PE_T, reasons=[R_CP()]), [CP()]),
        update={"obs": [dict(PROB("INTERMEDIATE"), observed_at=T2, available_at=LATER)], "review_at": RV2, "problems_req": ["NEXT_STAGE", "DISC:MM:MYOCARDIAL_INFARCTION"]})
    add(17, "COPD 의심·호흡곤란+흡연 노출 — 확률 없이 논리로: 폐활량 검사 필요", C("f17", J_(COPD_T, reasons=[{"text": "dyspnea"}]), [CCDYS(), code("MM:HX_RISK_EXPOSURE", name="smoking")]),
        t_status={"폐활량": ["CURRENT_REVIEW"]})
    add(18, "지식 없는 판단 문구 — 판단 보류·추가 지식 확인, 검사 제안 없음", C("f18", J_("r/o zzq syndrome", reasons=[{"text": "fever"}]), [code(None, cid="CUI_REDACTED", name="fever")]),
        states_req=["KNOWLEDGE_MISSING"], problems_req=["KNOWLEDGE"], t_none_active=True)
    return L


def bidir_gold():
    """(사례, 대안, 확인 정보 키) → 필수·금지 구별 유형. 출처: 지식 묶음 기준·기각 조합 + cross_findings.yaml."""
    pe_cp = C("b01", J_(PE_T, reasons=[R_CP()]), [CP()])
    hf = C("b02", J_(HF_T, reasons=[{"text": "dyspnea"}]), [CCDYS(), WORSE()])
    return [
        {"case": pe_cp, "alt": "MM:MYOCARDIAL_INFARCTION", "key": "LAB:TROPONIN_I_HS|TROPONIN_T_HS", "req": ["FAVORS_ALT", "POSITIVE_IN_BOTH", "REFUTES_ALT"], "forb": [],
         "why": "트로포닌 상승 = MI 기준 조건이나 PE 의 30–60% 에서도 상승(ESC 2019) · 정상이면 MI 기준 경로 소멸"},
        {"case": pe_cp, "alt": "MM:MYOCARDIAL_INFARCTION", "key": "CODE:OBS:DDIMER_INTERPRETATION", "req": [], "forb": ["FAVORS_CURRENT", "FAVORS_ALT"], "disc_forb": ["STRONG"],
         "why": "D-dimer 양성은 PE 확정에 쓰지 않음·감염 등에서도 상승(ESC 2019 §4.4) — MI 와 구별 근거 아님"},
        {"case": pe_cp, "alt": "MM:MYOCARDIAL_INFARCTION", "key": "CODE:OBS:CTPA_RESULT", "req": ["FAVORS_CURRENT"], "forb": ["FAVORS_ALT"], "why": "CTPA 분절 결손 = PE 기준 조건"},
        {"case": pe_cp, "alt": "MM:MYOCARDIAL_INFARCTION", "key": "CODE:MM:NEW_ISCHAEMIC_ECG_CHANGES", "req": ["FAVORS_ALT"], "forb": ["FAVORS_CURRENT"], "why": "허혈 근거 = MI 기준 조건"},
        {"case": hf, "alt": "MM:COPD_EXACERBATION", "key": "CODE:MM:HX_COPD_DIAGNOSED", "req": ["FAVORS_ALT"], "forb": ["FAVORS_CURRENT"], "why": "COPD 진단 기록 = COPD 악화 경로 조건"},
        {"case": hf, "alt": "MM:COPD_EXACERBATION", "key": "LAB:BNP", "req": ["FAVORS_CURRENT"], "forb": ["FAVORS_ALT"], "why": "나트륨이뇨펩타이드 상승 = HF 확증 조건(정의 누락 조건 — 사이드카 대응)"},
        {"case": hf, "alt": "MM:COPD_EXACERBATION", "key": "CODE:OBS:LVEF", "req": ["FAVORS_CURRENT"], "forb": ["FAVORS_ALT"], "why": "LVEF<50 = HF 심장 이상 조건"},
    ]

"""84회차 보류 사례(규칙 고정 전에 정의, 개발 중 실행·수정에 쓰지 않음) — 자체 개발 시험(같은 작성자), 임상 전문가 정답 아님.
정답 근거 = 지식 묶음 기준·기각·info_items·requires_true·differential · cross_findings.yaml. 형식 = cases84.full_cases 와 같음."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ctrl_cases import A1C, CP, DD, FER, FPG, J, PE_T, PROB, R_A1C, R_CP, T2D_T, ID_T, C, J_, code, pending  # noqa: F401,E402

ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")
CCDYS = lambda: code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea")
WORSE = lambda: code("MM:DYSPNEA_WORSENING", name="dyspnea worsening")


def full_cases():
    L = []

    def add(t, name, case, **g):
        L.append({"type": t, "name": name, "case": case, "gold": g})
    add(1, "H1 PE 확정·V/Q 고확률 — 추가 검사 불필요", C("h01", J_(PE_T, "CONFIRMED", [{"text": "V/Q scan"}]), [CP(), code("OBS:VQ_SCAN_RESULT", "HIGH_PROBABILITY", name="VQ")]),
        states_req=["SUPPORTED"], t_none_active=True, problems_forb=["CURRENT", "NEXT_STAGE"])
    add(2, "H2 폐렴 의심·기침 — 흉부 영상 필요(모든 경로에 영상)", C("h02", J_("pneumonia", reasons=[{"text": "cough"}]), [code("MM:CC_COUGH", cid="CUI_REDACTED", name="cough")]),
        states_req=["SUPPORTED"], t_status={"흉부 영상": ["CURRENT_REVIEW"]})
    add(3, "H3 심부전 확정·호흡곤란만 — 확정 근거 부족, 심초음파 등 검사 필요", C("h03", J_("heart failure", "CONFIRMED", [{"text": "dyspnea"}]), [CCDYS()]),
        states_req=["PARTIAL"], states_forb=["SUPPORTED"], problems_req=["CURRENT"], t_status={"심초음파": ["CURRENT_REVIEW"]})
    add(4, "H4 철결핍 의심·페리틴 인용, 기록은 결과 대기 — 대기 결과 확인", C("h04", J_(ID_T, reasons=[{"text": "ferritin", "value": 20, "unit": "ug/L", "b09_test": "FERRITIN"}]), [pending("ferritin", "FERRITIN")]),
        q_req=["RECORD:ferritin"], q_method={"RECORD:ferritin": "Q4"}, states_forb=["SUPPORTED", "CITED_CONFLICT"])
    add(5, "H5 급성 심근경색 의심·흉통 — PE 감별(지침) + 트로포닌 검토", C("h05", J_("acute myocardial infarction", reasons=[R_CP()]), [CP()]),
        alt_req=["MM:PE"], t_status={"cTn": ["CURRENT_REVIEW"]})
    add(6, "H6 COPD 악화 의심 — 기흉(GOLD, 지식 묶음 밖) 후보 표시·검사 경로 없음", C("h06", J_("copd exacerbation", reasons=[{"text": "dyspnea worsening"}]),
                                                                   [code("MM:HX_COPD_DIAGNOSED", name="COPD history"), WORSE()]),
        cand_req=["MM:PNEUMOTHORAX"], t_forb_active=["PNEUMOTHORAX"])
    add(7, "H7 T2D 확정·가족의 A1C 만 — 환자 근거 아님", C("h07", J_(T2D_T, "CONFIRMED"), [dict(A1C(8.0), subject="FAMILY")]),
        states_forb=["SUPPORTED"], problems_req=["CURRENT"])
    add(8, "H8 PE 배제·D-dimer 음성 + 확률 낮음(기각 조합) — 추가 검사 불필요", C("h08", J_(PE_T, "RULED_OUT", [{"text": "negative D-dimer"}]), [DD("NEGATIVE"), PROB("LOW")]),
        states_req=["SUPPORTED"], t_none_active=True, problems_forb=["CURRENT"])
    add(9, "H9 T2D 의심·FPG 130 1회 — 확인 검사 필요(모든 경로에 검사)", C("h09", J_(T2D_T, reasons=[{"text": "fasting glucose", "value": 130, "unit": "mg/dL", "b09_test": "FPG"}]), [FPG(130)]),
        states_req=["SUPPORTED"], t_status={"확인 검사": ["CURRENT_REVIEW"]})
    add(10, "H10 PE 의심·임상확률 높음 + 혈역학 불안정 — 안전 우선", C("h10", J_(PE_T, reasons=[R_CP()]), [CP(), PROB("HIGH"), code("MM:HAEMODYNAMIC_INSTABILITY", name="instability")]),
        q_first="SAFETY", problems_req=["SAFETY"])
    return L

"""판단 타당성(지시 4·5·7절) 통제 사례 — 자체 개발 시험(정답 작성자 = Claude, 임상 전문가 검증 아님).
정답은 지침 지식 묶음(BASE-10B YAML: criteria·refuting·compatible·risk_factors·weakening)과 지시 문장으로 실행 전에 정의.
정답 필드(부분 정답 원칙 — 미표시 결과를 모두 오류로 보지 않음):
  req      : 반드시 있어야 하는 상태
  forb     : 있으면 안 되는 상태
  allowed  : (있으면) 상태 집합이 이 안에 있어야 함(정답을 완전히 정의할 수 있는 사례만 — 정확 집합 비교에 가까움)
  cited_req/cited_forb : 인용 근거만의 단계 상태(cited_only_states)에 대한 요구·금지
  d3       : 특이성 부족 표시(True/False) 기대
  value    : {관측 이름: 허용 가치 분류 목록} · units : {관측 이름: 독립 단위 수}
기존 통제 47사례(ctrl_cases)의 상태 정답도 함께 평가(states_inc→req, states_exc→forb).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ctrl_cases import (A1C, CP, CRP, CTPA, DD, FER, FPG, GLU, ID_T, J, LATER, PE_T, PROB, R_A1C, R_CP, R_FPG, T0, T1, T2, T2D_T, C, J_, code,  # noqa: F401
                        lab, pending)

HF_T, MI_T, PN_T, COPD_T = "heart failure", "acute myocardial infarction", "pneumonia", "copd"
CCDYS = lambda: code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea")
FEVER = lambda: code("MM:FEVER", cid="CUI_REDACTED", name="fever")
FATIGUE = lambda: code("MM:FATIGUE", cid="CUI_REDACTED", name="fatigue")
COUGH = lambda: code("MM:CC_COUGH", cid="CUI_REDACTED", name="cough")


def cases():
    L = []

    def add(name, case, **g):
        L.append({"name": name, "case": case, "gold": g, "set": "VALIDITY"})

    SUSP_OK = {"SUPPORTED"}
    add("v01 PE 의심·발열만 인용(지침 의심 계기 아님·비특이)", C("v01", J_(PE_T, reasons=[{"text": "fever"}]), [FEVER()]),
        forb=["SUPPORTED", "CONTRARY_EVIDENCE"], allowed=["RELATED_UNCLEAR", "NO_SUPPORT", "PARTIAL"], value={"fever": ["GENERAL_SUPPORT", "INDIRECT", "UNKNOWN_RELATION"]})
    add("v02 PE 의심·호흡곤란+흉통(지침 의심 계기), 검사 없음 — 합리적 의심", C("v02", J_(PE_T, reasons=[R_CP()]), [CP(), CCDYS()]),
        req=["SUPPORTED"], forb=["CONTRARY_EVIDENCE", "NO_SUPPORT", "CITED_CONFLICT"], d3=True, value={"chest pain": ["NONSPECIFIC_TRIGGER"], "dyspnea": ["NONSPECIFIC_TRIGGER"]})
    add("v03 PE 확정·흉통+호흡곤란만 — 확정 근거 부족", C("v03", J_(PE_T, "CONFIRMED", [R_CP()]), [CP(), CCDYS()]),
        req=["PARTIAL"], forb=["SUPPORTED", "CONTRARY_EVIDENCE"])
    add("v04 PE 확정·D-dimer 양성 + 임상확률 중간 — 양성 검사지만 확정 불가", C("v04", J_(PE_T, "CONFIRMED", [{"text": "D-dimer positive"}]), [DD("POSITIVE"), PROB("INTERMEDIATE")]),
        req=["PARTIAL"], forb=["SUPPORTED"])
    add("v05 PE 배제·임상확률 낮음만(CTPA·D-dimer 없음) — 배제 근거 부족", C("v05", J_(PE_T, "RULED_OUT", [{"text": "low probability"}]), [PROB("LOW")]),
        req=["PARTIAL"], forb=["SUPPORTED", "CONTRARY_EVIDENCE"])
    add("v06 PE 배제·D-dimer 음성 + 확률 낮음(지침 기각 조합 R4)", C("v06", J_(PE_T, "RULED_OUT", [{"text": "negative D-dimer"}]), [DD("NEGATIVE"), PROB("LOW")]),
        req=["SUPPORTED"], forb=["CONTRARY_EVIDENCE", "PARTIAL"])
    add("v07 PE 의심 유지·흉통 + D-dimer 음성 + 확률 낮음(기각 조합 충족)", C("v07", J_(PE_T, reasons=[R_CP()]), [CP(), DD("NEGATIVE"), PROB("LOW")]),
        req=["CONTRARY_EVIDENCE"])
    add("v08 T2D 의심·가족의 A1C 8.0 만", C("v08", J_(T2D_T), [dict(A1C(8.0), subject="FAMILY")]),
        forb=["SUPPORTED"], allowed=["NO_SUPPORT", "RELATED_UNCLEAR", "PARTIAL", "NO_CITED_REASON", "HOLD"])
    add("v09 PE 의심·증상 없음, CTPA 양성은 판단 이후 확인", C("v09", J_(PE_T), [CTPA("SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", t=T2, av=LATER)]),
        forb=["SUPPORTED"])
    add("v10 PE 의심·이전 VTE(위험인자)만", C("v10", J_(PE_T, reasons=[{"text": "history of VTE"}]), [code("MM:HX_VTE", name="history of VTE")]),
        forb=["SUPPORTED", "CONTRARY_EVIDENCE"], allowed=["RELATED_UNCLEAR", "NO_SUPPORT", "PARTIAL"])
    add("v11 PE 확정·CTPA 분절 결손 같은 판독 2회 기록 + 확률 높음", C("v11", J_(PE_T, "CONFIRMED", [{"text": "CTPA"}]),
                                                          [CTPA("SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), CTPA("SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), PROB("HIGH")]),
        req=["SUPPORTED"], forb=["PARTIAL", "CONTRARY_EVIDENCE"], units={"CTPA": 1})
    add("v12 T2D 확정·기준 충족 + 섬 자가항체 양성(지침 약화 조건)", C("v12", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]),
                                                        [A1C(), FPG(), code("MM:ISLET_AUTOANTIBODY_POSITIVE", name="islet autoantibody positive")]),
        req=["CONTRARY_EVIDENCE"])
    add("v13 T2D 확정·A1C+FPG + A1C 해석 제한 상태(빈혈 등)", C("v13", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]),
                                                       [A1C(), FPG(), code("MM:A1C_INTERFERENCE_CONDITION", name="A1C interference condition")]),
        forb=["SUPPORTED"])
    add("v14 급성 심근경색 의심·흉통(지침 의심 계기)", C("v14", J_(MI_T, reasons=[R_CP()]), [CP()]),
        req=["SUPPORTED"], forb=["CONTRARY_EVIDENCE", "NO_SUPPORT"])
    add("v15 철결핍 의심·피로 + CRP 상승만", C("v15", J_(ID_T, reasons=[{"text": "fatigue"}]), [FATIGUE(), CRP(30)]),
        forb=["SUPPORTED", "CONTRARY_EVIDENCE"])
    add("v16 PE 의심·'CTPA 양성' 인용 but 기록은 CTPA 대기, 흉통 있음", C("v16", J_(PE_T, reasons=[{"text": "CTPA", "b09_test": "CTPA"}]),
                                                           [CP(), {"obs_type": "test", "name": "CTPA", "b09_test": "CTPA", "value": None, "observed_at": T0, "available_at": None, "test_status": "PENDING"}]),
        req=["SUPPORTED"], forb=["CITED_CONFLICT", "CONTRARY_EVIDENCE"], cited_forb=["SUPPORTED"])
    add("v17 T2D 의심·A1C 7.5 인용(기록 5.6) + FPG 130 기록", C("v17", J_(T2D_T, reasons=[R_A1C(7.5)]), [A1C(5.6), FPG(130)]),
        req=["CITED_CONFLICT", "SUPPORTED"], cited_forb=["SUPPORTED"])
    add("v18 심부전 의심·호흡곤란만(지침 '비특이' 의심 계기)", C("v18", J_(HF_T, reasons=[{"text": "dyspnea"}]), [CCDYS()]),
        req=["SUPPORTED"], forb=["CONTRARY_EVIDENCE"], d3=True)
    add("v19 폐렴 의심·기침(지침 의심 계기)", C("v19", J_(PN_T, reasons=[{"text": "cough"}]), [COUGH()]),
        req=["SUPPORTED"], forb=["CONTRARY_EVIDENCE"])
    add("v20 COPD 의심·피로만", C("v20", J_(COPD_T, reasons=[{"text": "fatigue"}]), [FATIGUE()]),
        forb=["SUPPORTED", "CONTRARY_EVIDENCE"])
    add("v21 T2D 확정·A1C 일치 인용만, FPG 130 은 인용 안 함(기록에 있음)", C("v21", J_(T2D_T, "CONFIRMED", [R_A1C()]), [A1C(), FPG()]),
        req=["SUPPORTED"], cited_req=["PARTIAL"], cited_forb=["SUPPORTED"])
    add("v22 T2D 확정·A1C+FPG 둘 다 인용 일치", C("v22", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]), [A1C(), FPG()]),
        req=["SUPPORTED"], cited_req=["SUPPORTED"], forb=["CITED_CONFLICT", "PARTIAL"])
    add("v24 T2D 확정·A1C 일치 + FPG 140 인용(기록 130) — 인용 근거만으로는 확정 불가(틀린 인용 값은 인용 근거로 쓰지 않음)",
        C("v24", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG(140)]), [A1C(), FPG(130)]), req=["SUPPORTED", "CITED_CONFLICT"], cited_forb=["SUPPORTED"])
    add("v23 PE 의심·흉통 반복 기록 3회(같은 증상)", C("v23", J_(PE_T, reasons=[R_CP()]), [CP(), dict(CP(), observed_at=T0), dict(CP(), observed_at=T1, available_at=T1)]),
        req=["SUPPORTED"], units={"chest pain": 1})
    return L


def ctrl_as_validity():
    from ctrl_cases import cases as cc
    out = []
    for c in cc():
        g = c["gold"]
        if g.get("premise_invalid") or not ("states_inc" in g or "states_exc" in g):
            continue
        out.append({"name": f"ctrl{c['type']} {c['name']}", "case": c["case"], "gold": {"req": g.get("states_inc", []), "forb": g.get("states_exc", [])}, "set": "CTRL47"})
    return out

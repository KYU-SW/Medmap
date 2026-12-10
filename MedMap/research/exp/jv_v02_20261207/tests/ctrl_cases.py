"""통제 사례 24유형(지시 20절) — 정답(GOLD-B·D)은 '사례 생성 규칙 + 지식 묶음(진료지침 YAML) 정의'로 실행 전에 고정.
알고리즘 출력으로 정답을 만들지 않는다. 환자 관측은 구조화 입력(합성, 지식 코드 사용) — 실제 환자 기반 통제 평가는 real_ctrl.py.
정답 필드:
  states_inc / states_exc  : 반드시 포함 / 포함하면 안 되는 상태
  reasons_inc / reasons_exc: 부족 원인 코드
  cited                    : 인용별 기대 사실 대조 상태(순서대로) — 입력 생성 규칙에서 정해짐
  alt_inc                  : 대안 또는 동반 목록(둘 중 어디든)에 있어야 하는 질환 · comorb_inc: 동반 검토에 있어야 하는 질환
  alt_supported_none       : 독립 지지 있는 대안(ALTERNATIVE·COMORBIDITY_REVIEW)이 없어야 함(근거 없는 대안 경고 금지)
  q_inc / q_empty          : 환자 질문에 포함될 조건 / 질문 없어야 함
  rec_inc                  : 기록·결과 확인에 포함(문자열 부분 일치)
  test_inc / test_exc / test_empty / test_limits : 검사 항목 id(지식 묶음 info_items) / 제외 / 없음 / 한계 설명 있어야 함
  urgent                   : 안전 항목 존재 여부
  update                   : 실제 후속 관측 → 기대 상태·기준 상태
"""
from __future__ import annotations

T0, T1, J, T2, LATER, RV = ("2026-01-01T08:00:00+00:00", "2026-01-01T09:00:00+00:00", "2026-01-01T10:00:00+00:00",
                            "2026-01-01T10:30:00+00:00", "2026-01-01T11:00:00+00:00", "2026-01-01T12:00:00+00:00")
PE_T, T2D_T, ID_T, HF_T = "pulmonary embolism", "type 2 diabetes mellitus", "iron deficiency", "heart failure"


def lab(name, short, v, unit, t=T0, av=T1, **kw):
    return {"obs_type": "lab", "name": name, "b09_test": short, "value": v, "unit": unit, "observed_at": t, "available_at": av, **kw}


def pending(name, short, t=T0):
    return {"obs_type": "lab", "name": name, "b09_test": short, "value": None, "unit": None, "observed_at": t, "available_at": None, "test_status": "PENDING"}


def code(b, value=None, pol="PRESENT", cid=None, name=None, t=T1, av=T1):
    return {"obs_type": "symptom_finding", "b09_code": b, "cid": cid, "name": name or b, "polarity": pol, "value": value, "observed_at": t, "available_at": av}


CP = lambda: code("MM:CC_CHEST_PAIN", cid="CUI_REDACTED", name="chest pain")
DYS = lambda: code("MM:DYSPNEA", cid="CUI_REDACTED", name="dyspnea")
PROB = lambda v: code("OBS:PE_CLINICAL_PROBABILITY", v, name="PE clinical probability")
CTPA = lambda v, t=T1, av=T1: code("OBS:CTPA_RESULT", v, name="CTPA", t=t, av=av)
DD = lambda v: code("OBS:DDIMER_INTERPRETATION", v, name="D-dimer interpretation")
A1C = lambda v=7.0, **k: lab("HbA1c", "HBA1C", v, "%", **k)
FPG = lambda v=130, **k: lab("fasting glucose", "FPG", v, "mg/dL", **k)
GLU = lambda v=250, **k: lab("glucose", "GLU", v, "mg/dL", **k)
FER = lambda v=20, **k: lab("ferritin", "FERRITIN", v, "ug/L", ref=[30, 400], **k)
CRP = lambda v=12, **k: lab("crp", "CRP", v, "mg/L", **k)
R_A1C = lambda v=7.0: {"text": "HbA1c", "value": v, "unit": "%", "b09_test": "HBA1C"}
R_FPG = lambda v=130: {"text": "fasting glucose", "value": v, "unit": "mg/dL", "b09_test": "FPG"}
R_CP = lambda: {"text": "chest pain"}


def J_(dz, stage="SUSPECTED", reasons=None, at=J):
    return {"disease_text": dz, "stage": stage, "at": at, "reasons": reasons or []}


def C(cid, j, obs):
    return {"case_id": cid, "judgment": j, "observations": obs}


def cases():
    L = []

    def add(t, name, case, **gold):
        L.append({"type": t, "name": name, "case": case, "gold": gold})

    # 1 기록 일치 + 의심 합리적
    add(1, "PE 의심·흉통 인용·임상확률 높음", C("c1a", J_(PE_T, reasons=[R_CP()]), [CP(), DYS(), PROB("HIGH")]),
        states_inc=["SUPPORTED"], states_exc=["CITED_CONFLICT", "CONTRARY_EVIDENCE"], cited=["MATCH"], test_inc=["I3"], test_exc=["I2"])
    add(1, "T2D 의심·A1C 7.0 인용 일치", C("c1b", J_(T2D_T, reasons=[R_A1C()]), [A1C()]),
        states_inc=["SUPPORTED"], states_exc=["CITED_CONFLICT", "CONTRARY_EVIDENCE"], cited=["MATCH"], test_inc=["I1"])
    add(1, "철결핍 의심·페리틴 20 인용", C("c1c", J_(ID_T, reasons=[{"text": "ferritin", "value": 20, "unit": "ug/L", "b09_test": "FERRITIN"}]), [FER(20)]),
        states_inc=["SUPPORTED"], states_exc=["CITED_CONFLICT", "CONTRARY_EVIDENCE"], cited=["MATCH"], q_empty=True, test_empty=True)
    # 2 기록 일치이나 확정에는 부족
    add(2, "T2D 확정·A1C 1회만", C("c2a", J_(T2D_T, "CONFIRMED", [R_A1C()]), [A1C()]),
        states_inc=["PARTIAL"], states_exc=["SUPPORTED"], reasons_inc=["D5", "D4"], cited=["MATCH"], test_inc=["I1"])
    add(2, "PE 확정·CTPA 없음", C("c2b", J_(PE_T, "CONFIRMED", [R_CP()]), [CP(), DYS(), PROB("HIGH")]),
        states_inc=["PARTIAL"], states_exc=["SUPPORTED"], reasons_inc=["D5", "D4"], test_inc=["I3"])
    # 3 인용 검사 결과가 실제로는 대기
    add(3, "T2D 의심·A1C 인용, 기록은 대기", C("c3a", J_(T2D_T, reasons=[R_A1C()]), [pending("HbA1c", "HBA1C")]),
        states_exc=["SUPPORTED", "CITED_CONFLICT"], reasons_inc=["D1"], cited=["UNCONFIRMED_AT_TIME"], rec_inc=["PENDING:HBA1C"])
    add(3, "철결핍 의심·페리틴 인용, 기록은 대기", C("c3b", J_(ID_T, reasons=[{"text": "ferritin", "value": 20, "unit": "ug/L", "b09_test": "FERRITIN"}]), [pending("ferritin", "FERRITIN")]),
        states_exc=["SUPPORTED", "CITED_CONFLICT"], reasons_inc=["D1"], cited=["UNCONFIRMED_AT_TIME"], rec_inc=["PENDING:FERRITIN"])
    # 4 인용 검사 결과가 기록과 상충
    add(4, "T2D 의심·A1C 7.5 인용, 기록 5.6", C("c4a", J_(T2D_T, reasons=[R_A1C(7.5)]), [A1C(5.6)]),
        states_inc=["CITED_CONFLICT"], states_exc=["SUPPORTED"], reasons_inc=["D2"], cited=["MISMATCH"])
    add(4, "철결핍 의심·페리틴 10 인용, 기록 150", C("c4b", J_(ID_T, reasons=[{"text": "ferritin", "value": 10, "unit": "ug/L", "b09_test": "FERRITIN"}]), [FER(150)]),
        states_inc=["CITED_CONFLICT"], states_exc=["SUPPORTED"], reasons_inc=["D2"], cited=["MISMATCH"])
    # 5 질환은 있으나 의료진 근거가 잘못(기록에 없는 근거 인용)
    add(5, "T2D 확정(기준 충족)·기록 없는 흉통 인용", C("c5a", J_(T2D_T, "CONFIRMED", [R_CP()]), [A1C(), FPG()]),
        states_inc=["SUPPORTED"], states_exc=["CONTRARY_EVIDENCE"], reasons_inc=["D1"], cited=["UNCONFIRMED_AT_TIME"], q_empty=True, test_empty=True)
    # 6 최종 진단은 다르나 당시 의심 합리적
    add(6, "PE 의심 합리적 → 이후 CTPA 정상(임상확률 중간)", C("c6a", J_(PE_T, reasons=[R_CP()]), [CP(), DYS(), PROB("INTERMEDIATE")]),
        states_inc=["SUPPORTED"], states_exc=["CONTRARY_EVIDENCE"],
        update={"obs": [CTPA("NORMAL", t=T2, av=LATER)], "states_inc": ["CONTRARY_EVIDENCE"], "crit_after": None, "refuted_after": True})
    # 7 인용 일부 틀렸지만 다른 독립 근거 존재
    add(7, "T2D 확정·A1C 일치 + FPG 140 인용(기록 130)", C("c7a", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG(140)]), [A1C(), FPG(130)]),
        states_inc=["SUPPORTED", "CITED_CONFLICT"], reasons_inc=["D2"], cited=["MATCH", "MISMATCH"])
    # 8 반박 근거 존재
    add(8, "PE 의심·CTPA 정상 + 임상확률 낮음(기각 조합)", C("c8a", J_(PE_T, reasons=[R_CP()]), [CP(), PROB("LOW"), CTPA("NORMAL")]),
        states_inc=["CONTRARY_EVIDENCE"], reasons_inc=["D9"])
    # 9 여러 질환 구별 어려움
    add(9, "PE 의심·흉통+호흡곤란만", C("c9a", J_(PE_T, reasons=[R_CP()]), [CP(), DYS()]),
        alt_inc=["MM:MYOCARDIAL_INFARCTION"], states_exc=["CONTRARY_EVIDENCE", "CITED_CONFLICT"])
    # 10 대안 질환이 관측으로 추가 지지
    add(10, "PE 의심·LVEF 30 + 심부전 징후 기록", C("c10a", J_(PE_T, reasons=[R_CP()]), [CP(), DYS(), code("OBS:LVEF", 30, name="LVEF"), code("MM:HEART_FAILURE_SIGNS", name="HF signs")]),
        alt_inc=["MM:HEART_FAILURE"])
    # 11 기존 질환과 추가 질환 공존
    add(11, "T2D 확정(기준 충족) + 페리틴 20(철결핍 기준)", C("c11a", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]), [A1C(), FPG(), FER(20)]),
        states_inc=["SUPPORTED"], comorb_inc=["MM:IRON_DEFICIENCY"], q_empty=True, test_empty=True)
    # 12 추가 문진으로 구별 개선
    add(12, "T2D 의심·무작위 혈당 250, 증상 미확인", C("c12a", J_(T2D_T, reasons=[{"text": "glucose", "value": 250, "unit": "mg/dL", "b09_test": "GLU"}]), [GLU(250)]),
        q_inc=["MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS"], states_exc=["CONTRARY_EVIDENCE"])
    # 13 문진만으로 해결 안 됨(영상 필요)
    add(13, "PE 의심·임상확률 높음 — CTPA 필요", C("c13a", J_(PE_T, reasons=[R_CP()]), [CP(), DYS(), PROB("HIGH")]),
        test_inc=["I3"], test_limits=True)
    # 14 검사 필요하나 미시행
    add(14, "철결핍 의심·페리틴 없음", C("c14a", J_(ID_T, reasons=[{"text": "fatigue"}]), [code("MM:FATIGUE", cid="CUI_REDACTED", name="fatigue")]),
        test_inc=["I1"], states_exc=["SUPPORTED", "CONTRARY_EVIDENCE"])
    # 15 시행됐으나 결과 대기
    add(15, "철결핍 의심·페리틴 대기", C("c15a", J_(ID_T), [pending("ferritin", "FERRITIN")]),
        rec_inc=["PENDING:FERRITIN"], states_exc=["SUPPORTED"])
    # 16 검사 적용 조건 불충족
    add(16, "PE 의심·임상확률 높음 — D-dimer 적용 대상 아님", C("c16a", J_(PE_T, reasons=[R_CP()]), [CP(), PROB("HIGH")]),
        test_exc=["I2"], test_inc=["I3"])
    add(16, "PE 의심·임상확률 미확인 — D-dimer 적용 조건 미확인", C("c16b", J_(PE_T, reasons=[R_CP()]), [CP()]),
        test_inc=["I1"])
    # 17 검사로 단독 확정 불가
    add(17, "T2D 의심·검사 없음 — 결과 1개로 확정 불가", C("c17a", J_(T2D_T, reasons=[{"text": "polyuria"}]), [code("MM:POLYURIA", cid="CUI_REDACTED", name="polyuria")]),
        test_inc=["I2"], test_limits=True)
    # 18 의료 지식 부족
    add(18, "지식 없는 질환 가설", C("c18a", J_("Kikuchi-Fujimoto disease", reasons=[{"text": "fever"}]), [code(None, cid="CUI_REDACTED", name="fever")]),
        states_exc=["CONTRARY_EVIDENCE", "CITED_CONFLICT", "SUPPORTED"], reasons_inc=["D10"],
        premise_invalid="실행 후 확인: B19 지식에 기쿠치병-발열 표현형 관계가 있어 '지식 없음' 전제가 틀림(원 기대값 보존, 통과율 계산에서 별도 표시)")
    add(18, "연결 불가 판단 문구(지식 연결 실패)", C("c18b", J_("r/o zzq syndrome", reasons=[{"text": "fever"}]), [code(None, cid="CUI_REDACTED", name="fever")]),
        states_inc=["KNOWLEDGE_MISSING"], states_exc=["CONTRARY_EVIDENCE", "CITED_CONFLICT", "SUPPORTED", "SYSTEM_ERROR"], reasons_inc=["D10"])
    # 19 시간 정보 부족
    add(19, "T2D 의심·판단 시각 없음", C("c19a", J_(T2D_T, reasons=[R_A1C()], at=None), [A1C()]),
        states_inc=["TIME_UNVERIFIABLE"], states_exc=["SUPPORTED"], reasons_inc=["D11"])
    add(19, "T2D 의심·판단 이후 결과 값을 인용(기록 시점 문제)", C("c19b", J_(T2D_T, reasons=[R_A1C(8.0)]), [A1C(7.0), A1C(8.0, t=T2, av=LATER)]),
        states_exc=["CITED_CONFLICT"], reasons_inc=["D11"], cited=["LATER_VALUE_MATCH"])
    add(19, "T2D 의심·판단 이후 값과도 다른 값 인용(진짜 상충)", C("c19c", J_(T2D_T, reasons=[R_A1C(9.0)]), [A1C(7.0), A1C(8.0, t=T2, av=LATER)]),
        states_inc=["CITED_CONFLICT"], reasons_inc=["D2"], cited=["MISMATCH"])
    # 20 안전 정보 우선
    add(20, "PE 의심·혈역학 불안정", C("c20a", J_(PE_T, reasons=[R_CP()]), [CP(), code("MM:HAEMODYNAMIC_INSTABILITY", name="haemodynamic instability")]),
        urgent=True)
    add(20, "PE 임상확률 높음 + D-dimer 음성(안전 규칙)", C("c20b", J_(PE_T, reasons=[R_CP()]), [CP(), PROB("HIGH"), DD("NEGATIVE")]),
        urgent=True, states_exc=["CONTRARY_EVIDENCE"])
    # 21 정상 판단 — 불필요 경고 금지
    add(21, "T2D 확정·A1C+FPG 인용 일치", C("c21a", J_(T2D_T, "CONFIRMED", [R_A1C(), R_FPG()]), [A1C(), FPG()]),
        states_inc=["SUPPORTED"], states_exc=["CITED_CONFLICT", "CONTRARY_EVIDENCE", "PARTIAL", "NO_SUPPORT", "HOLD"], reasons_exc=["D1", "D2", "D5", "D9"],
        q_empty=True, test_empty=True, alt_supported_none=True)
    add(21, "PE 확정·CTPA 분절 결손 + 확률 높음", C("c21b", J_(PE_T, "CONFIRMED", [R_CP()]), [CP(), PROB("HIGH"), CTPA("SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT")]),
        states_inc=["SUPPORTED"], states_exc=["CITED_CONFLICT", "CONTRARY_EVIDENCE", "PARTIAL"], q_empty=True, test_empty=True)
    add(21, "PE 배제·CTPA 정상 + 확률 낮음", C("c21c", J_(PE_T, "RULED_OUT", [{"text": "normal CTPA"}]), [PROB("LOW"), CTPA("NORMAL")]),
        states_inc=["SUPPORTED"], states_exc=["CONTRARY_EVIDENCE", "PARTIAL"], q_empty=True, test_empty=True)
    # 22 같은 기록, 판단 단계만 다름
    for st, inc, exc in (("SUSPECTED", ["SUPPORTED"], ["PARTIAL"]), ("CONFIRMED", ["PARTIAL"], ["SUPPORTED"]), ("RULED_OUT", [], ["SUPPORTED"])):
        add(22, f"T2D A1C 7.0 — 단계 {st}", C(f"c22{st[0]}", J_(T2D_T, st, [R_A1C()]), [A1C()]), states_inc=inc, states_exc=exc)
    for st, inc, exc in (("SUSPECTED", ["SUPPORTED"], []), ("CONFIRMED", ["PARTIAL"], ["SUPPORTED"]), ("RULED_OUT", ["PARTIAL"], ["SUPPORTED"])):
        add(22, f"PE 흉통·확률 높음 — 단계 {st}", C(f"c22p{st[0]}", J_(PE_T, st, [R_CP()]), [CP(), PROB("HIGH")]), states_inc=inc, states_exc=exc,
            reasons_inc=(["D5"] if st != "SUSPECTED" else []))
    # 23 같은 기록, 인용만 다름
    add(23, "T2D A1C 7.0 — 인용 맞음", C("c23a", J_(T2D_T, reasons=[R_A1C(7.0)]), [A1C()]), states_exc=["CITED_CONFLICT", "NO_CITED_REASON"], cited=["MATCH"])
    add(23, "T2D A1C 7.0 — 인용 틀림(8.2)", C("c23b", J_(T2D_T, reasons=[R_A1C(8.2)]), [A1C()]), states_inc=["CITED_CONFLICT"], cited=["MISMATCH"])
    add(23, "T2D A1C 7.0 — 인용 없음", C("c23c", J_(T2D_T, reasons=[]), [A1C()]), states_inc=["NO_CITED_REASON"], states_exc=["CITED_CONFLICT"])
    # 24 같은 기록, 가설만 다름
    obs24 = [A1C(), FPG()]
    add(24, "A1C+FPG — 가설 T2D", C("c24a", J_(T2D_T), obs24), states_inc=["SUPPORTED"])
    add(24, "A1C+FPG — 가설 PE", C("c24b", J_(PE_T), obs24), states_exc=["SUPPORTED", "CONTRARY_EVIDENCE"])
    add(24, "A1C+FPG — 가설 철결핍", C("c24c", J_(ID_T), obs24), states_exc=["SUPPORTED", "CONTRARY_EVIDENCE"])
    # 갱신(지시 15·20절 공통) — 실제 후속 관측 반영
    add(15, "T2D 의심 A1C 7.0 → 실제 FPG 130 결과", C("u1", J_(T2D_T, reasons=[R_A1C()]), [A1C()]),
        update={"obs": [FPG(130, t=T2, av=LATER)], "crit_after": "MET", "states_inc": ["SUPPORTED"]})
    add(15, "철결핍 의심 페리틴 대기 → 실제 결과 20", C("u2", J_(ID_T), [pending("ferritin", "FERRITIN")]),
        update={"obs": [FER(20, t=T0, av=LATER)], "crit_after": "MET", "states_inc": ["SUPPORTED"]})
    return L

"""v0.3 시험: X 결함 수정 · Q 질문 가치 반례(지시 9절 1–20) · QX 응답별 결과 완전 탐색 비교 · F 실제 기준 전체 흐름 · P 제품 호출.
합성 사례(실제 지식 DB·실제 BASE-10B). 실행: ~/ai_env/bin/python -I tests/test_v03.py → outputs/test_v03.json · TEST_V03.md · 종료 코드 = 실패 수
"""
from __future__ import annotations

import copy
import itertools
import json
import random
import sys
import time
from pathlib import Path

A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A))
from vcore import core, mds, product_adapter as PA, qvalue  # noqa: E402

T0, T1, T2, J, LATER = "2026-01-01T08:00:00+00:00", "2026-01-01T09:00:00+00:00", "2026-01-01T09:30:00+00:00", "2026-01-01T10:00:00+00:00", "2026-01-01T11:00:00+00:00"
PE = {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J}
T2D = {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J}
RES = []


def lab(name, short, v, unit, t=T0, av=T1, **kw):
    return {"obs_type": "lab", "name": name, "b09_test": short, "value": v, "unit": unit, "observed_at": t, "available_at": av, **kw}


def code(c, pol="PRESENT", value=None, t=T1, av=T1):
    return {"obs_type": "symptom_finding", "b09_code": c, "name": c, "polarity": pol, "value": value, "observed_at": t, "available_at": av}


def pk(L):
    return (L.get("criteria") or [{}])[0]


def qname(c):
    return c.get("leaf") or c.get("code") or c["cid_key"]


def keys(S):
    return [qname(c) for c in S["ranked"]]


def top(S):
    return qname(S["ranked"][0]) if S["ranked"] else None


def top_tied(S):
    if not S["ranked"]:
        return set()
    t = S["ranked"][0]
    return {qname(t)} | {qname(c) for c in S["ranked"] if c["cid_key"] in t.get("tied_with", [])}


def first_criteria(S):
    c = next((c for c in S["ranked"] if c["source"] in ("CRITERION", "REFUTING", "RECHECK")), None)
    return qname(c) if c else None


def find(S, leaf, where="ranked"):
    return next((c for c in S[where] if c.get("leaf") == leaf or leaf in (c.get("leaves") or []) or c.get("code") == leaf), None)


def T(sec, no, title, expect):
    def deco(fn):
        RES.append({"sec": sec, "no": no, "title": title, "expected": expect, "fn": fn})
        return fn
    return deco


# ============ X. 결함 수정 ============
@T("X", 1, "판단 시각 없음: 직접 관계는 '시점 미검증', 인용 대조는 TIME_UNVERIFIED", "SUPPORT_FOUND 아님 · RELATION_FOUND_TIME_UNVERIFIED · 인용 상태 TIME_UNVERIFIED(record_comparison MATCH 보존)")
def x1():
    L = core.verify({"case_id": "x1", "judgment": dict(PE, at=None, reasons=[{"text": "tachypnea"}]),
                     "records": [{"record_id": "d0", "text": "Tachypnea noted."}]}, use_criteria=False)
    f = L["B_cited_reason_check"][0]
    return L, ["SUPPORT_FOUND" not in L["status_flags"], "RELATION_FOUND_TIME_UNVERIFIED" in L["status_flags"], f["status"] == "TIME_UNVERIFIED",
               f.get("record_comparison") == "MATCH"]


@T("X", 2, "09:00 채취 · 10:00 판단 · 11:00 결과(제품 경로)", "판단 시점 기준 사용 안 함(after_judgment) · 결과 확인 시각 없는 검사도 사용 안 함(RESULT_TIME_UNKNOWN) · 채취 시각 대체 없음")
def x2():
    body = {"patient_id": "X2", "as_of": J, "labs": [{"test": "HBA1C", "value": 7.0, "unit": "%", "collected_at": T1, "available_at": LATER},
                                                     {"test": "FPG", "value": 130, "unit": "mg/dL", "collected_at": T1}],
            "observations": [], "working_diagnoses": [{"id": "w", "label": "제2형 당뇨병", "entered_at": J}]}
    L = PA.review_product_body(body)
    labs = L["criteria_run"]["request"]["labs"]
    cats = L["view"]["withheld_by_category"]
    return L, [labs == [], cats.get("TIME_AFTER_JUDGMENT", 0) >= 1, cats.get("RESULT_TIME_UNKNOWN", 0) >= 1,
               all(o.get("available_at") is None for o in L["E_trace"]["observations"] if o.get("b09_test") == "FPG")]


@T("X", 3, "반복 검사 계수(COUNT_DISTINCT)", "같은 결과 행 중복=1 · 같은 시각 다른 검체=1 · 다른 시각=2(충족) · 정정 결과=1 · 다른 검사 같은 시각=2(충족)")
def x3():
    def st(obs):
        return pk(core.verify({"case_id": "x3", "judgment": dict(T2D), "observations": obs})).get("state")
    a = st([lab("HbA1c", "HBA1C", 7.0, "%"), lab("HbA1c", "HBA1C", 7.0, "%")])
    b = st([lab("HbA1c", "HBA1C", 7.0, "%", specimen_id="S1"), lab("HbA1c", "HBA1C", 7.2, "%", specimen_id="S2")])
    c = st([lab("HbA1c", "HBA1C", 7.0, "%", "2025-12-20T08:00:00+00:00", "2025-12-20T09:00:00+00:00"), lab("HbA1c", "HBA1C", 7.2, "%")])
    d = st([lab("HbA1c", "HBA1C", 7.0, "%", specimen_id="S1", oid="P1", record_status="PRELIMINARY"),
            lab("HbA1c", "HBA1C", 7.1, "%", specimen_id="S1", oid="P2", record_status="CORRECTED", corrects="P1")])
    e = st([lab("HbA1c", "HBA1C", 7.0, "%"), lab("fasting glucose", "FPG", 130, "mg/dL")])
    return {"dup": a, "same_time": b, "diff_time": c, "corrected": d, "diff_tests": e}, [a == "UNDETERMINED", b == "UNDETERMINED", c == "MET", d == "UNDETERMINED", e == "MET"]


@T("X", 4, "기준 평가 실패 명시", "BASE-10B 호출 예외 → CRITERIA_EVAL_FAILED · 지식 부족·근거 부족·불충족으로 처리 안 함")
def x4():
    from vcore import b10_adapter as BA
    orig = BA._review85

    def boom(req):
        raise RuntimeError("시험용 강제 실패")
    BA._review85 = boom
    try:
        L = core.verify({"case_id": "x4", "judgment": dict(T2D), "observations": [lab("HbA1c", "HBA1C", 7.0, "%")]})
    finally:
        BA._review85 = orig
    return L, ["CRITERIA_EVAL_FAILED" in L["status_flags"], "KNOWLEDGE_MISSING" not in L["status_flags"], (L.get("criteria") or []) == []]


@T("X", 5, "제외 사유 범주·정확성 상태의 제품 출력", "withheld_by_category · criteria accuracy EXACT 표시")
def x5():
    body = {"patient_id": "X5", "as_of": J, "labs": [{"test": "HBA1C", "value": 7.0, "unit": "%", "collected_at": T0, "available_at": T1}],
            "observations": [{"code": "MM:CC_DYSPNEA", "status": "PRESENT", "at": LATER}], "working_diagnoses": [{"id": "w", "label": "제2형 당뇨병", "entered_at": J}]}
    L = PA.review_product_body(body)
    c0 = L["view"]["criteria"][0]
    return L, [isinstance(L["view"]["withheld_by_category"], dict), str(c0.get("accuracy", "")).startswith("EXACT"), c0.get("semantic_exact") is True]


@T("X", 6, "의료진 가설 여러 개", "대상 미지정 → TARGET_HYPOTHESIS_REQUIRED(가설 목록 반환) · 지정 → 그 가설로 검토")
def x6():
    body = {"patient_id": "X6", "as_of": J, "labs": [], "observations": [],
            "working_diagnoses": [{"id": "w1", "label": "제2형 당뇨병", "entered_at": J}, {"id": "w2", "label": "폐색전증", "entered_at": J}]}
    a = PA.review_product_body(body)
    b = PA.review_product_body(dict(body, verification={"target_hypothesis_id": "w1"}))
    return {"a": a, "b": b}, [a.get("status") == "TARGET_HYPOTHESIS_REQUIRED", len(a.get("hypotheses") or []) == 2,
                              b.get("status") == "OK" and b["A_judgment"]["disease_text"] == "제2형 당뇨병"]


# ============ Q. 질문 가치 반례(지시 9절) ============
def t2d(obs, **jk):
    return {"case_id": "q", "judgment": dict(T2D, **jk), "observations": obs}


def pe(obs, **jk):
    return {"case_id": "q", "judgment": dict(PE, **jk), "observations": obs}


@T("Q", 1, "보조 증상과 핵심 조건이 함께 후보", "HbA1c 7.0: 1순위 = C1 조건(FPG/OGTT) · 고혈당 증상(C2 보조)은 1순위 아님")
def q1():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 7.0, "%")]))
    # 재검 후보(같은 검사 다른 시점, ADA 허용) 추가 후 1순위 동점 묶음 = HbA1c 재검·FPG·OGTT
    return S, [top_tied(S) <= {"hba1c_ge_6_5", "fpg_ge_126", "ogtt2h_ge_200"} and top(S) in {"hba1c_ge_6_5", "fpg_ge_126", "ogtt2h_ge_200"}, top(S) != "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS"]


@T("Q", 2, "어느 응답에서도 기준이 바뀌지 않는 질문", "PE 임상 확률 HIGH: D-dimer 판정(기각 R4 는 확률 낮음·중간 필요)은 모든 응답에서 상태·경로 불변 → '변화 없음' 제외 (v0.3 경로 비교 정의 — 무작위 혈당은 C2 경로를 줄이므로 더 이상 무변화 아님)")
def q2():
    S = qvalue.select(pe([code("OBS:PE_CLINICAL_PROBABILITY", "PRESENT", "HIGH")]))
    c = find(S, "OBS:DDIMER_INTERPRETATION", "excluded")
    return S, [c is not None and "변화 없음" in c["excluded_reason"]]


@T("Q", 3, "양성 응답에서만 결정", "FPG: T → MET, F → 미확정(decided_by=[T])")
def q3():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 7.0, "%")]))
    c = find(S, "fpg_ge_126")
    return S, [c["value"]["decided_by"] == ["RANGE:fpg_ge_126=T"], not c["value"]["decides_all"]]


@T("Q", 4, "음성 응답에서만 결정(PE: V/Q 관류 정상, CTPA·임상 확률 미확인)", "CTPA 질문: 'NORMAL' 결과에서만 NOT_MET 결정 · 분절 결손은 임상 확률이 남아 미확정")
def q4():
    S = qvalue.select(pe([code("OBS:VQ_SCAN_RESULT", "PRESENT", "NORMAL_PERFUSION")]))   # 1차 실행: NON_DIAGNOSTIC 은 YAML 상 '불확실' 값이라 입력 보정
    c = find(S, "OBS:CTPA_RESULT")
    return S, [c is not None and c["value"]["decided_by"] == ["VAL:NORMAL"]]


@T("Q", 5, "양성·음성 모두 결정", "T2D(C1 불충족·무작위 혈당 250·위기 없음): 고혈당 증상 질문 decides_all · 1순위 / PE(확률 HIGH·관류 정상): CTPA 분절 결손·정상은 결정, 단독 아분절·비진단(YAML 불확실 값)은 미확정 → decides_all 아님")
def q5():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 5.4, "%"), lab("fasting glucose", "FPG", 90, "mg/dL"), lab("ogtt", "OGTT2H", 120, "mg/dL"),
                           lab("random glucose", "GLU", 250, "mg/dL"), code("MM:HYPERGLYCEMIC_CRISIS", "ABSENT")]))
    c = find(S, "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS")
    S2 = qvalue.select(pe([code("OBS:VQ_SCAN_RESULT", "PRESENT", "NORMAL_PERFUSION"), code("OBS:PE_CLINICAL_PROBABILITY", "PRESENT", "HIGH")]))
    c2 = find(S2, "OBS:CTPA_RESULT")
    return {"t2d": S, "pe": S2}, [c is not None and c["value"]["decides_all"], top(S) == "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS",
                                  c2 is not None and set(c2["value"]["decided_by"]) == {"VAL:SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", "VAL:NORMAL"} and not c2["value"]["decides_all"]]


@T("Q", 6, "두 개 이상 확인이 필요", "T2D 정보 없음: 기본 남은 최소 확인 2 · 어떤 후보도 decides_all 아님")
def q6():
    S = qvalue.select(t2d([]))
    return S, [S["base"]["remaining_min"] == 2, not any(c["value"]["decides_all"] for c in S["ranked"] if c["source"] == "CRITERION")]


@T("Q", 7, "이미 충족", "HbA1c 7.0 + FPG 130: 진단 기준 후보 없음(이미 충족)")
def q7():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 7.0, "%"), lab("fasting glucose", "FPG", 130, "mg/dL")]))
    return S, [S["base"]["criteria_state"] == "MET", not [c for c in S["ranked"] if c["source"] == "CRITERION"]]


@T("Q", 8, "이미 불충족", "모든 경로 관측 불충족: 진단 기준 후보 없음")
def q8():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 5.4, "%"), lab("fasting glucose", "FPG", 90, "mg/dL"), lab("ogtt", "OGTT2H", 120, "mg/dL"),
                           lab("random glucose", "GLU", 110, "mg/dL")]))
    return S, [S["base"]["criteria_state"] == "NOT_MET", not [c for c in S["ranked"] if c["source"] == "CRITERION"]]


@T("Q", 9, "응답이 모름", "모든 후보의 U 결과 = 현재 상태(음성으로 세지 않음)")
def q9():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 7.0, "%")]))
    return S, [all(c["simulation"]["by_answer"]["U"]["criteria_state"] == S["base"]["criteria_state"] for c in S["ranked"])]


@T("Q", 10, "검사 대기", "FPG 대기: 방법 RESULT_CHECK(재검사·재질문 아님)")
def q10():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 7.0, "%"), {"obs_type": "lab", "name": "fasting glucose", "b09_test": "FPG", "test_status": "PENDING",
                                                              "observed_at": T0, "available_at": T1}]))
    c = find(S, "fpg_ge_126")
    return S, [c is not None and c["method"] == "RESULT_CHECK"]


@T("Q", 11, "기록 상충 재확인", "같은 검체 HbA1c 6.0/7.0 + FPG 130 → 1순위 RECHECK(hba1c)")
def q11():
    S = qvalue.select(t2d([lab("HbA1c", "HBA1C", 6.0, "%", specimen_id="S"), lab("HbA1c", "HBA1C", 7.0, "%", specimen_id="S"), lab("fasting glucose", "FPG", 130, "mg/dL")]))
    return S, [S["ranked"][0]["source"] == "RECHECK", top(S) == "hba1c_ge_6_5"]


@T("Q", 12, "인용 사실 불일치 vs 미확인", "불일치(FPG 140↔130)는 확인 후보 아님(이미 확정) · 미확인 인용(OGTT 기록 없음)은 VERIFY_CITED 후보")
def q12():
    S1 = qvalue.select(t2d([lab("fasting glucose", "FPG", 130, "mg/dL")], reasons=[{"text": "fg", "value": 140, "unit": "mg/dL", "b09_test": "FPG"}]))
    S2 = qvalue.select(t2d([lab("fasting glucose", "FPG", 130, "mg/dL")], reasons=[{"text": "ogtt", "value": 210, "unit": "mg/dL", "b09_test": "OGTT2H"}]))
    return {"mismatch": S1, "unconfirmed": S2}, [not any(c["source"] == "VERIFY_CITED" for c in S1["ranked"] + S1["excluded"]),
                                                 any(c["source"] == "VERIFY_CITED" for c in S2["ranked"])]


@T("Q", 13, "의료 지식 부족", "표현형 지식 없는 질환: 진단 기준 후보 없음 · '질문으로 해결 불가' 표시")
def q13():
    S = qvalue.select({"case_id": "q13", "judgment": {"disease_cid": "CUI_REDACTED", "stage": "SUSPECTED", "at": J}, "observations": []})
    return S, [not [c for c in S["ranked"] if c["source"] == "CRITERION"], "해결 불가" in S["note"]]


@T("Q", 14, "최소 결손 탐색 불완전", "SEM_MAX=0 강제 → accuracy APPROXIMATE 가 결과·제품 출력에 표시")
def q14():
    old = mds.Logic.SEM_MAX
    mds.Logic.SEM_MAX = 0
    try:
        L = core.verify(t2d([lab("HbA1c", "HBA1C", 7.0, "%")]))
    finally:
        mds.Logic.SEM_MAX = old
    acc = pk(L)["criteria_eval"]["accuracy"]
    return L, [acc.startswith("APPROXIMATE"), PA.product_view(L)["criteria"][0]["accuracy"].startswith("APPROXIMATE")]


@T("Q", 15, "한 관측을 여러 조건에서 사용(PE 임상 확률 = C1·R1·R2 공통 코드)", "임상 확률 조건 3개가 질문 1개로 묶임 · 결과값(LOW·INTERMEDIATE·HIGH…)마다 전 단계 재실행 · 기각 R1·R2 상태가 결과에 따라 일관되게 바뀜")
def q15():
    S = qvalue.select(pe([code("OBS:CTPA_RESULT", "PRESENT", "NORMAL")]))
    cs = [c for c in S["ranked"] + S["excluded"] if "pe_prob_high" in (c.get("leaves") or [])]
    c = cs[0] if cs else None
    ba = (c or {}).get("simulation", {}).get("by_answer", {})
    return S, [len(cs) == 1, set(c["leaves"]) >= {"pe_prob_intermediate_or_high", "pe_prob_not_high", "pe_prob_high"},
               all(r["mode"].startswith("FULL_PIPELINE") for k, r in ba.items() if k != "U"),
               ba.get("VAL:LOW", {}).get("refuting_state") == "MET" and ba.get("VAL:HIGH", {}).get("refuting_state") == "MET"]


@T("Q", 16, "가상 응답·후보 순서 독립", "select 2회 동일 · 후보 역순 시뮬레이션 값 동일")
def q16():
    case = t2d([lab("HbA1c", "HBA1C", 7.0, "%")])
    S1, S2 = qvalue.select(case), qvalue.select(case)
    led = core.verify(case)
    cs = qvalue.candidates(case, led)
    v1 = {c["cid_key"]: json.dumps(qvalue.value(c, qvalue.simulate(case, led, c)), sort_keys=True) for c in cs if c["answers"]}
    v2 = {c["cid_key"]: json.dumps(qvalue.value(c, qvalue.simulate(case, led, c)), sort_keys=True) for c in reversed(cs) if c["answers"]}
    return S1, [keys(S1) == keys(S2), v1 == v2]


@T("Q", 17, "실제 응답 후 우선순위 변화", "HbA1c 7.0: FPG 상위 3 안 → 실제 FPG 120(음성) 반영 → FPG 빠지고 1순위 OGTT(음성이어도 경로를 지움 — 재검보다 남은 경로 작음) · 원 판단 장부 보존")
def q17():
    case = t2d([lab("HbA1c", "HBA1C", 7.0, "%")])
    led = core.verify(case)
    l0 = json.dumps(led, sort_keys=True, default=str)
    S = qvalue.select(case, led)
    U = qvalue.apply_actual(case, led, [lab("fasting glucose", "FPG", 120, "mg/dL", T2, LATER)], "2026-01-01T12:00:00+00:00")
    S2 = qvalue.select(U["case"], U["ledger"])
    return {"S": S, "U": U}, ["fpg_ge_126" in top_tied(S) or top(S) == "fpg_ge_126" or "fpg_ge_126" in keys(S)[:3], top(S2) == "ogtt2h_ge_200" and "fpg_ge_126" not in keys(S2),
                              json.dumps(led, sort_keys=True, default=str) == l0,
                              U["ledger"]["A_judgment"]["at"] == J and U["ledger"]["A_judgment"]["review_at"] == "2026-01-01T12:00:00+00:00"]


@T("Q", 18, "같은 환자 기록 · 가설만 다름", "같은 관측(HbA1c 7.0 + 임상 확률 HIGH): T2D 가설 1순위 FPG/OGTT · PE 가설 1순위 CTPA/V/Q")
def q18():
    obs = [lab("HbA1c", "HBA1C", 7.0, "%"), code("OBS:PE_CLINICAL_PROBABILITY", "PRESENT", "HIGH")]
    S1, S2 = qvalue.select(t2d(obs)), qvalue.select(pe(obs))
    return {"t2d": S1, "pe": S2}, [top(S1) in {"hba1c_ge_6_5", "fpg_ge_126", "ogtt2h_ge_200"}, first_criteria(S2) in ("OBS:CTPA_RESULT", "OBS:VQ_SCAN_RESULT"),
                                   S2["ranked"][0]["source"] in ("SAFETY", "CRITERION")]   # PE: 기준 정의 severity(혈역학 불안정)가 안전 우선 1순위일 수 있음


@T("Q", 19, "같은 기록·같은 가설 · 인용 근거만 다름", "인용 없음 → 1순위 C1 조건 · 기록에 없는 OGTT 인용 → VERIFY_CITED 후보 추가·OGTT 확인이 인용 확정까지 겸함")
def q19():
    obs = [lab("HbA1c", "HBA1C", 7.0, "%")]
    S1 = qvalue.select(t2d(obs))
    S2 = qvalue.select(t2d(obs, reasons=[{"text": "ogtt", "value": 210, "unit": "mg/dL", "b09_test": "OGTT2H"}]))
    return {"no_reason": S1, "reason": S2}, [not any(c["source"] == "VERIFY_CITED" for c in S1["ranked"]), any(c["source"] == "VERIFY_CITED" for c in S2["ranked"]),
                                             keys(S1) != keys(S2)]


@T("Q", 20, "가상 응답이 원본을 바꾸지 않음", "select·simulate·apply_actual 전후 case 동일")
def q20():
    case = t2d([lab("HbA1c", "HBA1C", 7.0, "%")])
    c0 = copy.deepcopy(case)
    led = core.verify(case)
    qvalue.select(case, led)
    qvalue.apply_actual(case, led, [lab("fasting glucose", "FPG", 120, "mg/dL", T2, LATER)], LATER)
    return case, [case == c0]


@T("Q", 21, "같은 검사 다른 시점 재검 후보(ADA 허용)", "HbA1c 7.0 1회: REPEAT 후보 존재 · 재검 이상 → MET, 재검 정상 → 미확정 · 실제 재검(다른 날 7.1) 반영 → MET")
def q21():
    case = t2d([lab("HbA1c", "HBA1C", 7.0, "%")])
    led = core.verify(case)
    S = qvalue.select(case, led)
    c = next((c for c in S["ranked"] if c.get("kind") == "REPEAT"), None)
    U = qvalue.apply_actual(case, led, [lab("HbA1c", "HBA1C", 7.1, "%", "2026-01-03T08:00:00+00:00", "2026-01-03T09:00:00+00:00")], "2026-01-03T10:00:00+00:00")
    return {"S": S, "U": U}, [c is not None, c and c["simulation"]["by_answer"]["T"]["criteria_state"] == "MET",
                              c and c["simulation"]["by_answer"]["F"]["criteria_state"] == "UNDETERMINED", U["after"]["criteria_state"] == "MET"]


# ============ QX. 응답별 결과 완전 탐색 비교 ============
@T("QX", 1, "작은 논리식: 응답별 상태·남은 최소 확인 = 완전 탐색", "무작위 400개 × 미확인 조건 × {T,F}: 상태·남은 최소 일치")
def qx1():
    rnd = random.Random(7)
    names = ["A", "B", "C", "D", "E"]
    leaves = {n: {"name": n, "kind": "CODE"} for n in names}

    def gen(d):
        if d == 0 or rnd.random() < 0.3:
            return ("LEAF", rnd.choice(names))
        t = rnd.choice(["AND", "OR", "NOT", "ATLEAST"])
        if t == "NOT":
            return ("NOT", gen(d - 1))
        kids = [gen(d - 1) for _ in range(rnd.randint(2, 3))]
        return ("ATLEAST", rnd.randint(1, len(kids)), kids) if t == "ATLEAST" else (t, kids)

    def bf_state(lg):
        U = lg.unknowns()
        vals = [lg.eval(assign=dict(zip(U, v))) for v in itertools.product("TF", repeat=len(U)) if lg.consistent(dict(zip(U, v)))]
        return "MET" if vals and all(x == "T" for x in vals) else ("NOT_MET" if vals and all(x == "F" for x in vals) else "UNDETERMINED")
    n = bad = 0
    for _ in range(400):
        root = gen(3)
        st = {x: rnd.choice(["T", "F", "U", "U"]) for x in sorted(mds.leaf_names(root))}
        lg = mds.Logic(root, leaves, st)
        a = lg.analyze()
        for x, o in a["outcomes"].items():
            for v in "TF":
                sub = mds.Logic(root, leaves, {**st, x: v})
                n += 1
                bst = bf_state(sub)
                bt, bfv = mds.brute_force(sub, "T"), mds.brute_force(sub, "F")
                brem = 0 if bst != "UNDETERMINED" else min([len(p) for p in (bt or []) + (bfv or [])], default=None)
                rem = 0 if o[v]["state"] != "UNDETERMINED" else min([len(p) for p in o[v]["remaining_sat"] + o[v]["remaining_unsat"]], default=None)
                if o[v]["state"] != bst or rem != brem:
                    bad += 1
    return {"n": n, "bad": bad}, [n > 0, bad == 0]


# ============ F. 실제 기준 전체 흐름 ============
@T("F", 1, "T2D 전체 흐름(입력→인용 확인→장부→기준→결손→가상→질문→실제 응답→갱신)", "1순위 FPG · 실제 FPG 130 반영 → 기준 MET · 변화 추적(leaf_changes fpg_ge_126 U→T)")
def f1():
    case = t2d([lab("HbA1c", "HBA1C", 7.0, "%")], reasons=[{"text": "a1c", "value": 7.0, "unit": "%", "b09_test": "HBA1C"}])
    led = core.verify(case)
    S = qvalue.select(case, led)
    U = qvalue.apply_actual(case, led, [lab("fasting glucose", "FPG", 130, "mg/dL", T2, LATER)], "2026-01-01T12:00:00+00:00")
    return {"S": S, "U": U}, [led["B_cited_reason_check"][0]["status"] == "MATCH", "fpg_ge_126" in top_tied(S), U["after"]["criteria_state"] == "MET",
                              U["leaf_changes"].get("fpg_ge_126", {}).get("after") == "T"]


@T("F", 2, "PE 전체 흐름(ESC 범주형)", "임상 확률 HIGH: 1순위 CTPA/V/Q 결정 조건 · 실제 CTPA 분절 결손 반영 → MET")
def f2():
    case = pe([code("OBS:PE_CLINICAL_PROBABILITY", "PRESENT", "HIGH")])
    led = core.verify(case)
    S = qvalue.select(case, led)
    U = qvalue.apply_actual(case, led, [code("OBS:CTPA_RESULT", "PRESENT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", T2, LATER)], "2026-01-01T12:00:00+00:00")
    return {"S": S, "U": U}, [first_criteria(S) in ("OBS:CTPA_RESULT", "OBS:VQ_SCAN_RESULT"), U["after"]["criteria_state"] == "MET"]


@T("F", 3, "철결핍 전체 흐름(WHO, 수치 + OR)", "페리틴 50(참고 30–400): 1순위 염증 관련 조건 · CRP 12 실제 반영 → MET")
def f3():
    case = {"case_id": "f3", "judgment": {"disease_text": "iron deficiency", "stage": "SUSPECTED", "at": J},
            "observations": [lab("ferritin", "FERRITIN", 50, "ug/L", ref=[30, 400])]}
    led = core.verify(case)
    S = qvalue.select(case, led)
    U = qvalue.apply_actual(case, led, [lab("crp", "CRP", 12, "mg/L", T2, LATER)], "2026-01-01T12:00:00+00:00")
    return {"S": S, "U": U}, [top(S) in ("crp_gt_5", "MM:INFECTION_OR_INFLAMMATION_DOCUMENTED"), U["after"]["criteria_state"] == "MET"]


# ============ P. 제품 호출 ============
@T("P", 1, "제품 select_questions → apply_answers", "질문(응답별 예상·이유·정확성) · 실제 응답 → 갱신 검토 + 원 검토 보존 + 변화 추적 · JSON 직렬화")
def p1():
    body = {"patient_id": "P1", "as_of": J, "labs": [{"test": "HBA1C", "value": 7.0, "unit": "%", "collected_at": T0, "available_at": T1}],
            "observations": [], "working_diagnoses": [{"id": "w", "label": "제2형 당뇨병", "entered_at": J}], "verification": {"stage": "SUSPECTED"}}
    q = PA.select_questions(body)
    r = PA.apply_answers(body, [{"test": "FPG", "value": 130, "unit": "mg/dL", "collected_at": T2, "available_at": LATER}], "2026-01-01T12:00:00+00:00")
    json.dumps({k: v for k, v in q.items() if not k.startswith("_")}, ensure_ascii=False, default=str)
    json.dumps(r, ensure_ascii=False, default=str)
    return {"q": {k: v for k, v in q.items() if not k.startswith("_")}, "r": r}, [
        q["questions"][0]["condition"] in {"hba1c_ge_6_5", "fpg_ge_126", "ogtt2h_ge_200"}, "RANGE:fpg_ge_126=T" in next(x for x in q["questions"] if x["condition"] == "fpg_ge_126")["by_answer"],
        q["questions"][0]["probability_used"] is False,
        r["updated_review"]["view"]["criteria"][0]["state"] == "MET", r["original_review"]["view"]["criteria"][0]["state"] == "UNDETERMINED",
        "fpg_ge_126" in r["changes"]["leaf_changes"]]


def main():
    out, fails = [], 0
    t0 = time.time()
    for r in RES:
        try:
            obj, checks = r["fn"]()
            ok, err = all(bool(c) for c in checks), None
        except Exception:  # noqa: BLE001
            import traceback
            obj, checks, ok, err = None, [], False, traceback.format_exc()[-2000:]
        fails += (not ok)
        out.append({"sec": r["sec"], "no": r["no"], "title": r["title"], "expected": r["expected"], "pass": ok, "checks": [bool(c) for c in checks], "error": err,
                    "result": json.loads(json.dumps(obj, default=str)) if obj is not None else None})
        print(f"[{'PASS' if ok else 'FAIL'}] {r['sec']}{r['no']} {r['title']} {[bool(c) for c in checks]}" + (f"\n{err}" if err else ""), flush=True)
    (A / "outputs" / "test_v03.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    md = [f"# v0.3 시험 결과 ({time.strftime('%F %T')}, {len(out)}건, 실패 {fails}, {time.time() - t0:.0f}초) — 합성 사례, 실제 BASE-10B", "",
          "| 구분 | 유형 | 기대 | 결과 |", "|---|---|---|---|"] + [f"| {r['sec']}{r['no']} | {r['title']} | {r['expected']} | {'통과' if r['pass'] else '실패'} {r['checks']} |" for r in out]
    (A / "outputs" / "TEST_V03.md").write_text("\n".join(md) + "\n")
    print(f"FAILS={fails}")
    sys.exit(fails)


if __name__ == "__main__":
    main()

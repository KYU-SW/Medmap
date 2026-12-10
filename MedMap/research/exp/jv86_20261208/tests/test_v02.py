"""v0.2 반례·연결·가상 응답·실제 기준 전체 흐름 시험(합성 사례 — 실제 지식 DB·실제 BASE-10B 호출, 모의 객체 없음).
실행: ~/ai_env/bin/python -I tests/test_v02.py → outputs/test_v02.json · outputs/TEST_V02.md · 종료 코드 = 실패 수
"""
from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path

A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A))
from vcore import core, record  # noqa: E402

T0, T1, T2, J, LATER = "2026-01-01T08:00:00+00:00", "2026-01-01T09:00:00+00:00", "2026-01-01T09:30:00+00:00", "2026-01-01T10:00:00+00:00", "2026-01-01T11:00:00+00:00"
PE = {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J}
T2D = {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J}
IDF = {"disease_text": "iron deficiency", "stage": "SUSPECTED", "at": J}
RES = []


def rec(text, t=T1, rid="N1", av=None):
    return {"record_id": rid, "text": text, "observed_at": t, "available_at": av or t}


def lab(name, short, v, unit, t=T0, av=T1, **kw):
    return {"obs_type": "lab", "name": name, "b09_test": short, "value": v, "unit": unit, "observed_at": t, "available_at": av, **kw}


def code(c, pol="PRESENT", value=None, t=T1, av=T1, **kw):
    return {"obs_type": "symptom_finding", "b09_code": c, "name": c, "polarity": pol, "value": value, "observed_at": t, "available_at": av, **kw}


def fc(L, rid="R1"):
    return next(f for f in L["B_cited_reason_check"] if f["rid"] == rid)


def ev_names(L, cat=None):
    cats = [cat] if cat else list(L["C_independent_evidence"])
    return [e["name"] for c in cats for e in L["C_independent_evidence"][c]]


def pack(L, i=0):
    return (L.get("criteria") or [{}])[i] if L.get("criteria") else {}


def req_codes(L):
    return [(o["code"], o["status"]) for o in ((L["criteria_run"].get("request") or {}).get("observations") or [])]


def req_labs(L):
    return [(x["test"], x["value"]) for x in ((L["criteria_run"].get("request") or {}).get("labs") or [])]


def T(sec, no, title, expect):
    def deco(fn):
        RES.append({"sec": sec, "no": no, "title": title, "expected": expect, "fn": fn})
        return fn
    return deco


# ===================== A. 근거 검증 반례 =====================
@T("A", 1, "환자 양성 + 가족 양성(같은 증상)", "근거 항목은 환자 관측만, 가족 관측은 other_subject · 대표 관측이 가족으로 바뀌지 않음")
def a1():
    L = core.verify({"case_id": "a1", "judgment": dict(PE), "records": [rec("Patient reports syncope.", T1, "N1"), rec("Her mother had syncope.", T2, "N2")]})
    e = [x for x in L["C_independent_evidence"]["DIRECT_SUPPORT"] if x["name"] == "Syncope"]
    return L, [len(e) == 1, e and e[0]["representative_oid"].startswith("N1"), any(x["subject"] == "FAMILY" for x in L["C_kept_separately"]["other_subject"])]


@T("A", 2, "환자 양성 + 가족 음성", "상충 아님 · 환자 지지 유지")
def a2():
    obs = [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1},
           {"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "ABSENT", "subject": "FAMILY", "observed_at": T1, "available_at": T1}]
    L = core.verify({"case_id": "a2", "judgment": dict(PE), "observations": obs})
    return L, ["CONFLICT_FOUND" not in L["status_flags"], "Syncope" in ev_names(L, "DIRECT_SUPPORT"), not any(e["record_conflict"] for e in sum(L["C_independent_evidence"].values(), []))]


@T("A", 3, "가족력과 환자 관측 구분", "가족 병력은 other_subject(가족력 표시) · 근거 항목·BASE-10B 요청에 없음")
def a3():
    L = core.verify({"case_id": "a3", "judgment": dict(PE), "records": [rec("Family history of deep vein thrombosis in her father. Patient has tachypnea.")]})
    fam = [x for x in L["C_kept_separately"]["other_subject"] if x["subject"] == "FAMILY"]
    return L, [bool(fam) and "가족력" in fam[0]["note"], "Deep Vein Thrombosis" not in ev_names(L), ("MM:HX_VTE", "PRESENT") not in req_codes(L)]


@T("A", 3.1, "가족 표현 앞의 환자 소견(회귀 점검에서 발견한 과적용 반례)", "'He has tachypnea and a family history of syncope' → 빈호흡=환자, 가족력 개념=가족(other_subject)")
def a3b():
    L = core.verify({"case_id": "a3b", "judgment": dict(PE), "records": [rec("He has tachypnea and a family history of syncope.")]}, use_criteria=False)
    subj = {o["name"]: o["subject"] for o in L["E_trace"]["observations"]}
    # 실제 추출기는 'Family history of syncope' 사전 결합 개념 하나로 냄(1차 실행에서 확인) — 그 개념이 가족력으로 분리되는지 확인
    return L, [subj.get("Tachypnea") == "PATIENT", subj.get("Family history of syncope") == "FAMILY", "Tachypnea" in ev_names(L, "DIRECT_SUPPORT"),
               any(x["name"] == "Family history of syncope" for x in L["C_kept_separately"]["other_subject"])]


@T("A", 4, "판단 시점 이후 확인된 검사", "인용 대조 UNCONFIRMED · 근거 장부 after_judgment · BASE-10B 요청 제외")
def a4():
    L = core.verify({"case_id": "a4", "judgment": dict(T2D, reasons=[{"text": "elevated HbA1c", "lab_group": record.lab_group_of("HbA1c")}]),
                     "observations": [lab("HbA1c", "HBA1C", 7.2, "%", T2, LATER)]})
    return L, [fc(L)["status"] == "UNCONFIRMED_AT_TIME", len(L["C_kept_separately"]["after_judgment"]) == 1, req_labs(L) == []]


@T("A", 5, "관측 시각(판단 전)과 결과 확인 시각(판단 후)이 다른 검사", "확인 시각 기준 → 판단 이후 정보로 분리")
def a5():
    L = core.verify({"case_id": "a5", "judgment": dict(T2D), "observations": [lab("HbA1c", "HBA1C", 7.2, "%", T0, LATER)]})
    return L, [len(L["C_kept_separately"]["after_judgment"]) == 1, req_labs(L) == []]


@T("A", 6, "시점 불명 기록(확인 시각 없음)", "판단 시점 근거로 세지 않음(시점 불명 직접 지지로 표시) · BASE-10B 요청 제외 · 삭제 아님")
def a6():
    obs = [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1}]
    L = core.verify({"case_id": "a6", "judgment": dict(PE), "observations": obs})
    e = sum(L["C_independent_evidence"].values(), [])
    return L, ["SUPPORT_FOUND" not in L["status_flags"], L["counts"]["independent_direct_time_unknown"] == 1, any(x["time_status"] == "AVAILABILITY_UNKNOWN" for x in e)]


@T("A", 7, "시간대가 서로 다른 입력", "+09:00 판단 vs UTC 확인 시각 정확 비교 · naive vs aware = 비교 불가 · case timezone 명시 시 naive 해석")
def a7():
    jk = dict(PE, at="2026-01-01T10:00:00+09:00")
    o_after = [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": "2026-01-01T01:30:00+00:00", "available_at": "2026-01-01T02:00:00+00:00"}]
    o_naive = [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": "2026-01-01T09:00:00", "available_at": "2026-01-01T09:30:00"}]
    L1 = core.verify({"case_id": "a7a", "judgment": jk, "observations": o_after}, use_criteria=False)
    L2 = core.verify({"case_id": "a7b", "judgment": jk, "observations": o_naive}, use_criteria=False)
    L3 = core.verify({"case_id": "a7c", "judgment": jk, "observations": o_naive, "timezone": "Asia/Seoul"}, use_criteria=False)
    e2 = sum(L2["C_independent_evidence"].values(), [])
    return {"a": L1, "b": L2, "c": L3}, [len(L1["C_kept_separately"]["after_judgment"]) == 1, any(x["time_status"] == "TZ_INCOMPARABLE" for x in e2),
                                         "SUPPORT_FOUND" in L3["status_flags"]]


@T("A", 8, "같은 검체에 서로 다른 검사 수치(100 vs 120), 인용 120", "RECORD_CONFLICT(일치로 판정 안 함) · BASE-10B 값 미전달 · 기준 조건 C")
def a8():
    obs = [lab("fasting glucose", "FPG", 100, "mg/dL", T0, T1, specimen_id="S1"), lab("fasting glucose", "FPG", 120, "mg/dL", T0, T1, specimen_id="S1")]
    L = core.verify({"case_id": "a8", "judgment": dict(T2D, reasons=[{"text": "fasting glucose", "value": 120, "unit": "mg/dL", "b09_test": "FPG"}]),
                     "observations": obs})
    lv = (pack(L).get("criteria_eval") or {}).get("leaves", {}).get("fpg_ge_126", {})
    return L, [fc(L)["status"] == "RECORD_CONFLICT", ("FPG", 100) not in req_labs(L) and ("FPG", 120) not in req_labs(L), lv.get("status") == "C"]


@T("A", 9, "같은 시각 다른 검체", "서로 다른 인스턴스(상충 아님) · 두 값 모두 전달")
def a9():
    obs = [lab("fasting glucose", "FPG", 100, "mg/dL", T0, T1, specimen_id="S1"), lab("fasting glucose", "FPG", 130, "mg/dL", T0, T1, specimen_id="S2")]
    L = core.verify({"case_id": "a9", "judgment": dict(T2D), "observations": obs})
    return L, [not any(e["record_conflict"] for e in sum(L["C_independent_evidence"].values(), [])), sorted(req_labs(L)) == [("FPG", 100), ("FPG", 130)]]


@T("A", 10, "검사값 정정(예비 100 → 정정 120)", "인스턴스 RESOLVED(출처 보존) · 인용 120 MATCH · 인용 100 MISMATCH")
def a10():
    obs = [lab("fasting glucose", "FPG", 100, "mg/dL", T0, T1, specimen_id="S1", oid="X1", record_status="PRELIMINARY"),
           lab("fasting glucose", "FPG", 120, "mg/dL", T0, T2, specimen_id="S1", oid="X2", record_status="CORRECTED", corrects="X1")]
    L = core.verify({"case_id": "a10", "judgment": dict(T2D, reasons=[{"text": "fg", "value": 120, "unit": "mg/dL", "b09_test": "FPG"},
                                                                        {"text": "fg", "value": 100, "unit": "mg/dL", "b09_test": "FPG"}]), "observations": obs})   # 입력 보정: 검사 코드
    inst = [i for i in L["E_trace"]["instances"] if i["status"] == "RESOLVED"]
    return L, [bool(inst) and inst[0]["resolution"]["by"] == "X2", fc(L, "R1")["status"] == "MATCH", fc(L, "R2")["status"] == "MISMATCH"]


@T("A", 11, "단위 없는 검사", "NOT_COMPARABLE(단위 확인 필요) — 같은 수치여도 일치 아님")
def a11():
    L = core.verify({"case_id": "a11", "judgment": dict(T2D, reasons=[{"text": "a1c", "value": 7.0, "unit": "%", "lab_group": record.lab_group_of("HbA1c")}]),
                     "observations": [lab("HbA1c", "HBA1C", 7.0, None)]})
    return L, [fc(L)["status"] == "NOT_COMPARABLE", "단위" in fc(L)["why"]]


@T("A", 12, "변환 가능한 다른 단위(혈색소 g/dL ↔ g/L, BASE-04)", "MATCH(BASE-04 변환 표시)")
def a12():
    lg = record.lab_group_of("hemoglobin")
    L = core.verify({"case_id": "a12", "judgment": dict(IDF, reasons=[{"text": "hb", "value": 10, "unit": "g/dL", "lab_group": lg}]),
                     "observations": [{"obs_type": "lab", "name": "hemoglobin", "value": 100, "unit": "g/L", "observed_at": T0, "available_at": T1}]}, use_criteria=False)
    return L, [fc(L)["status"] == "MATCH", "BASE-04" in fc(L)["why"]]


@T("A", 13, "변환 근거 없는 단위(혈당 mmol/L ↔ mg/dL)", "NOT_COMPARABLE(검증된 변환 없음)")
def a13():
    L = core.verify({"case_id": "a13", "judgment": dict(T2D, reasons=[{"text": "fg", "value": 7.0, "unit": "mmol/L", "b09_test": "FPG"}]),   # 입력 보정: 검사 코드
                     "observations": [lab("fasting glucose", "FPG", 126, "mg/dL")]}, use_criteria=False)
    return L, [fc(L)["status"] == "NOT_COMPARABLE", "변환" in fc(L)["why"]]


@T("A", 14, "정상과 음성의 의미 차이", "인용 '음성' ↔ 기록 NORMAL = NOT_COMPARABLE")
def a14():
    L = core.verify({"case_id": "a14", "judgment": dict(PE, reasons=[{"text": "troponin negative", "b09_test": "TNT"}]),   # 입력 보정: 검사 코드
                     "observations": [{"obs_type": "lab", "name": "troponin", "b09_test": "TNT", "result_state": "NORMAL", "test_status": "RESULTED", "observed_at": T0, "available_at": T1}]}, use_criteria=False)
    return L, [fc(L)["status"] == "NOT_COMPARABLE", "음성" in fc(L)["why"]]


@T("A", 15, "불확실한 의료 개념 연결(HPO 호흡곤란 ↔ UMLS 호흡곤란)", "NOT_COMPARABLE(불확실 연결만) — MATCH 아님")
def a15():
    L = core.verify({"case_id": "a15", "judgment": dict(PE, reasons=[{"text": "dyspnea", "cid": "HP:0002094"}]),
                     "observations": [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1}]}, use_criteria=False)
    return L, [fc(L)["status"] == "NOT_COMPARABLE", "UNCERTAIN_LINK" in fc(L)["why"]]


@T("A", 16, "같은 근거 · 의심 vs 배제 단계", "질환 지지(A)는 둘 다 SUPPORT_FOUND · 배제 단계만 '배제 판단 재검토 사유'(C)")
def a16():
    base = {"records": [rec("Tachypnea noted.")]}
    L1 = core.verify({"case_id": "a16s", "judgment": dict(PE), **base})
    L2 = core.verify({"case_id": "a16r", "judgment": dict(PE, stage="RULED_OUT"), **base})
    t1 = [i["type"] for i in L1["judgment_stage_review"]["items"]]
    t2 = [i["type"] for i in L2["judgment_stage_review"]["items"]]
    return {"suspected": L1, "ruled_out": L2}, ["SUPPORT_FOUND" in L1["status_flags"] and "SUPPORT_FOUND" in L2["status_flags"],
                                               "REVIEW_REASON_FOR_EXCLUSION" in t2, "REVIEW_REASON_FOR_EXCLUSION" not in t1]


@T("A", 17, "지지와 상충 동시", "SUPPORT_FOUND · CONFLICT_FOUND 둘 다")
def a17():
    L = core.verify({"case_id": "a17", "judgment": {"disease_cid": "CUI_REDACTED", "stage": "SUSPECTED", "at": J},
                     "observations": [{"cid": "HP:0001498", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1},
                                      {"cid": "HP:0000365", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1}]})
    return L, ["SUPPORT_FOUND" in L["status_flags"], "CONFLICT_FOUND" in L["status_flags"]]


@T("A", 18, "부정 표현(실제 추출기 경유)", "'No evidence of malignant neoplasm' 제외 사유 기록 · 근거에 없음")
def a18():
    L = core.verify({"case_id": "a18", "judgment": dict(PE), "records": [rec("No evidence of malignant neoplasm.")]})
    return L, [any(x["reason"].startswith("NEGATED_CONCEPT") for x in L["C_kept_separately"]["excluded"]), "No evidence of malignant neoplasm" not in ev_names(L)]


@T("A", 19, "검사 대기 표현(실제 추출기 경유 'CT pending')", "검사 대기 관측 생성(어댑터) · 대기 목록")
def a19():
    L = core.verify({"case_id": "a19", "judgment": dict(PE), "records": [rec("Tachypnea noted. CT pending.")]})
    return L, [any(p["status"] == "PENDING" for p in L["D_information_gaps"]["pending_tests"]),
               any(o.get("extractor", {}).get("adapter") == "PENDING_TEST_RX" for o in L["E_trace"]["observations"])]


@T("A", 20, "비임상 제목(실제 추출기 경유)", "'Medical History:' 아래 질환 = 과거력 · 'Vital signs' 비임상 후보 표시(지지로 안 셈) · 'Hemoglobin: 10 g/dL' 검사 유지")
def a20():
    L = core.verify({"case_id": "a20", "judgment": dict(PE), "records": [rec("Medical History: hypertension.\nVital signs stable.\nHemoglobin: 10.0 g/dL (low).")]})
    obs = L["E_trace"]["observations"]
    htn = [o for o in obs if o.get("name") == "Hypertensive disease"]
    sup = L["C_independent_evidence"]["DIRECT_SUPPORT"] + L["C_independent_evidence"]["INDIRECT_SUPPORT"]
    return L, [bool(htn) and htn[0]["temporality"] == "PAST", all(not e["nonclinical_candidate"] for e in sup),
               any(o.get("obs_type") == "lab" and not o.get("excluded") for o in obs)]


@T("A", 21, "의료진 질환명 언급만 존재(실제 추출기 경유)", "judgment_mentions · 지지 0 · BASE-10B 요청에 질환 관찰 없음(MM:HX_VTE 등)")
def a21():
    L = core.verify({"case_id": "a21", "judgment": dict(PE), "records": [rec("Concern for pulmonary embolism. Pulmonary embolism suspected.")]})
    return L, [len(L["C_kept_separately"]["judgment_mentions"]) >= 1, L["counts"]["independent_direct"] == 0, "SUPPORT_FOUND" not in L["status_flags"],
               not any(c.startswith("MM:HX_VTE") for c, _ in req_codes(L))]


# ===================== B. 모듈 연결 반례 =====================
@T("B", 1, "의료진 가설이 BASE-10B 환자 관측으로 전달되지 않음", "판단 질환 언급은 withheld(가설) · 요청 관찰에 없음 · BASE-10B hypothesis_leaks 0")
def b1():
    L = core.verify({"case_id": "b1", "judgment": dict(PE), "records": [rec("Possible pulmonary embolism. Tachypnea.")]})
    wh = (L["criteria_run"]["info"] or {}).get("withheld", [])
    return L, [any("가설" in w["reason"] for w in wh), not any(c == "MM:HX_VTE" for c, _ in req_codes(L)), (L["criteria_run"].get("hypothesis_leaks") or 0) == 0]


@T("B", 2, "기록 상충이 양성·정상으로 변환되지 않음", "같은 시각 PRESENT/ABSENT 관찰 → 요청 미전달 · 기준 조건 C · 기준 상태 미확정")
def b2():
    obs = [lab("random glucose", "GLU", 250, "mg/dL"), code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", "PRESENT"), code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", "ABSENT")]
    L = core.verify({"case_id": "b2", "judgment": dict(T2D), "observations": obs})
    lv = (pack(L).get("criteria_eval") or {}).get("leaves", {}).get("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", {})
    return L, [not any(c == "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS" for c, _ in req_codes(L)), lv.get("status") == "C", pack(L).get("state") != "MET"]


@T("B", 3, "제외된 관측이 기준 연결부에서 다시 포함되지 않음", "부정형 개념·다의 제외 관측은 withheld(제외 관측) · 요청에 없음")
def b3():
    L = core.verify({"case_id": "b3", "judgment": dict(PE), "records": [rec("No evidence of malignant neoplasm. No evidence of pulmonary embolism. Patient has dyspnea.")]})
    wh = (L["criteria_run"]["info"] or {}).get("withheld", [])
    ex = {x["oid"] for x in L["C_kept_separately"]["excluded"]}
    return L, [all(any(w["oid"] == e and "제외" in w["reason"] for w in wh) for e in ex), len(ex) >= 1]


@T("B", 4, "모든 모듈이 같은 판단 시점 정책 사용", "판단 이후 검사 = 사실 대조 later_info · 근거 after_judgment · 기준 요청 withheld(같은 oid)")
def b4():
    lg = record.lab_group_of("HbA1c")
    L = core.verify({"case_id": "b4", "judgment": dict(T2D, reasons=[{"text": "a1c", "value": 7.2, "unit": "%", "lab_group": lg}]),
                     "observations": [lab("HbA1c", "HBA1C", 7.2, "%", T0, LATER, oid="Q1")]})
    wh = (L["criteria_run"]["info"] or {}).get("withheld", [])
    return L, [any(x["oid"] == "Q1" for x in fc(L)["later_info"]), any(x["oid"] == "Q1" for x in L["C_kept_separately"]["after_judgment"]),
               any(w["oid"] == "Q1" and "AFTER" in w["reason"] for w in wh)]


@T("B", 5, "합성 고정 시각을 쓰지 않음", "요청 as_of = 판단 시점 · 검사 채취·확인 시각 = 관측 값 그대로 · '2150-' 합성 시각 없음")
def b5():
    L = core.verify({"case_id": "b5", "judgment": dict(T2D), "observations": [lab("HbA1c", "HBA1C", 7.0, "%", T0, T1)]})
    req = L["criteria_run"]["request"]
    return L, [req["as_of"] == J, req["labs"][0]["collected_at"] == T0 and req["labs"][0]["available_at"] == T1, "2150-" not in json.dumps(req)]


@T("B", 6, "실제 BASE-10B 가 근거 장부를 사용", "BASE-10B evidence_index = 보낸 항목만 · 기준 결과가 보낸 값으로 결정(HbA1c 7.0 + FPG 130 → 충족)")
def b6():
    L = core.verify({"case_id": "b6", "judgment": dict(T2D), "observations": [lab("HbA1c", "HBA1C", 7.0, "%"), lab("fasting glucose", "FPG", 130, "mg/dL")]})
    req = L["criteria_run"]["request"]
    return L, [pack(L).get("state") == "MET", len(req["labs"]) == 2, not (pack(L).get("base10b_consistency") or {}).get("differences")]


# ===================== C12 실제 묶음 적용 제외 =====================
@T("C", 12, "기준 적용 대상 아님(폐렴 묶음 적용 제외 리터럴, 실제 기준)", "MM:IMMUNOCOMPROMISED 존재 → NOT_APPLICABLE(불충족과 구분)")
def c12():
    L = core.verify({"case_id": "c12", "judgment": {"disease_text": "pneumonia", "stage": "SUSPECTED", "at": J}, "observations": [code("MM:IMMUNOCOMPROMISED", "PRESENT")]})
    return L, [pack(L).get("state") == "NOT_APPLICABLE", pack(L).get("state") != "NOT_MET"]


# ===================== D. 가상 응답 =====================
def _t2d_base():
    return {"case_id": "d", "judgment": dict(T2D), "observations": [lab("HbA1c", "HBA1C", 7.0, "%")]}


@T("D", 1, "가상 양성(조건 수준: fpg_ge_126=T)", "기준 충족")
def d1():
    L = core.verify(_t2d_base())
    R = core.reevaluate_conditions(L, {"fpg_ge_126": "T"})
    return {"base": L, "re": R}, [pack(L)["state"] == "UNDETERMINED", R[0]["state"] == "MET"]


@T("D", 2, "가상 음성(fpg_ge_126=F)", "미확정 유지 · 남은 충족 경로에 OGTT(또는 반복 HbA1c 아님 — 전달된 측정만)")
def d2():
    L = core.verify(_t2d_base())
    R = core.reevaluate_conditions(L, {"fpg_ge_126": "F"})
    rs = R[0]["criteria_eval"]["sat_paths"]
    return {"base": L, "re": R}, [R[0]["state"] == "UNDETERMINED", any("ogtt2h_ge_200" in p for p in rs), not any("fpg_ge_126" in p for p in rs)]


@T("D", 3, "가상 미확인(fpg_ge_126=U)", "현재와 같은 상태·경로")
def d3():
    L = core.verify(_t2d_base())
    R = core.reevaluate_conditions(L, {"fpg_ge_126": "U"})
    return {"base": L, "re": R}, [R[0]["state"] == pack(L)["state"], R[0]["criteria_eval"]["sat_paths"] == pack(L)["criteria_eval"]["sat_paths"]]


@T("D", 4, "원본 환자 기록·장부 불변", "verify·with_hypothetical·reevaluate 전후 case·ledger 동일")
def d4():
    case = _t2d_base()
    c0 = copy.deepcopy(case)
    L = core.verify(case)
    l0 = json.dumps(L, sort_keys=True, default=str)
    core.reevaluate_conditions(L, {"fpg_ge_126": "T"})
    core.verify(core.with_hypothetical(case, [lab("fasting glucose", "FPG", 130, "mg/dL")]))
    return L, [case == c0, json.dumps(L, sort_keys=True, default=str) == l0]


@T("D", 5, "가상 응답 적용 순서 독립", "응답 dict·가상 관측 목록 순서를 바꿔도 결과 동일")
def d5():
    L = core.verify(_t2d_base())
    r1 = core.reevaluate_conditions(L, {"fpg_ge_126": "F", "ogtt2h_ge_200": "T"})
    r2 = core.reevaluate_conditions(L, {"ogtt2h_ge_200": "T", "fpg_ge_126": "F"})
    h = [code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", "PRESENT"), lab("random glucose", "GLU", 250, "mg/dL")]
    v1 = core.verify(core.with_hypothetical(_t2d_base(), h))
    v2 = core.verify(core.with_hypothetical(_t2d_base(), list(reversed(h))))
    sig = lambda x: json.dumps([x["status_flags"], [(p["label"], p["state"], p["criteria_eval"]["sat_paths"]) for p in x["criteria"]]], sort_keys=True, default=str)  # noqa: E731
    return {"r": r1, "v1": v1}, [json.dumps(r1, sort_keys=True, default=str) == json.dumps(r2, sort_keys=True, default=str), sig(v1) == sig(v2)]


@T("D", 6, "실제 응답과 가상 응답 분리", "가상 관측은 origin HYPOTHETICAL · 원 장부에는 없음 · 재평가 장부 항목에 hypothetical 표시")
def d6():
    base = core.verify(_t2d_base())
    hv = core.verify(core.with_hypothetical(_t2d_base(), [lab("fasting glucose", "FPG", 130, "mg/dL")]))
    return {"base": base, "hyp": hv}, [not any(o.get("origin") == "HYPOTHETICAL" for o in base["E_trace"]["observations"]),
                                       any(o.get("origin") == "HYPOTHETICAL" for o in hv["E_trace"]["observations"]), pack(hv)["state"] == "MET", pack(base)["state"] == "UNDETERMINED"]


@T("D", 7, "응답 후 남은 최소 결손 재계산", "outcomes[x][v] 의 남은 경로 = 같은 응답의 재평가 결과 경로")
def d7():
    L = core.verify(_t2d_base())
    o = pack(L)["criteria_eval"]["outcomes"]["fpg_ge_126"]["F"]
    R = core.reevaluate_conditions(L, {"fpg_ge_126": "F"})
    s = lambda ps: {frozenset(p.items()) for p in ps}  # noqa: E731
    return {"base": L, "re": R}, [s(o["remaining_sat"]) == s(R[0]["criteria_eval"]["sat_paths"]), s(o["remaining_unsat"]) == s(R[0]["criteria_eval"]["unsat_paths"])]


@T("D", 8, "같은 입력 반복 실행 결과 일치", "verify 2회 JSON 동일")
def d8():
    a = core.verify(_t2d_base())
    b = core.verify(_t2d_base())
    return a, [json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)]


# ===================== F. 실제 기준 전체 흐름 =====================
@T("F", 1, "T2D 인용 근거 일치 + 기준 충족", "인용 HbA1c 7.0 % MATCH · 진단 기준 MET · 확정 단계 검토 CRITERIA_MET")
def f1():
    lg = record.lab_group_of("HbA1c")
    L = core.verify({"case_id": "f1", "judgment": dict(T2D, stage="CONFIRMED", reasons=[{"text": "a1c", "value": 7.0, "unit": "%", "lab_group": lg}]),
                     "observations": [lab("HbA1c", "HBA1C", 7.0, "%"), lab("fasting glucose", "FPG", 130, "mg/dL")]})
    return L, [fc(L)["status"] == "MATCH", pack(L)["state"] == "MET", any(i["type"] == "CRITERIA_MET" for i in L["judgment_stage_review"]["items"])]


@T("F", 2, "T2D 인용 근거 충돌", "인용 FPG 140 ↔ 기록 130 MISMATCH · CONFLICT_FOUND")
def f2():
    L = core.verify({"case_id": "f2", "judgment": dict(T2D, reasons=[{"text": "fg", "value": 140, "unit": "mg/dL", "b09_test": "FPG"}]),   # 입력 보정: 검사 코드
                     "observations": [lab("fasting glucose", "FPG", 130, "mg/dL")]})
    return L, [fc(L)["status"] == "MISMATCH", "CONFLICT_FOUND" in L["status_flags"]]


@T("F", 3, "T2D 정보 부족 → 최소 결손", "HbA1c 7.0 만 → UNDETERMINED · 충족 경로 FPG 또는 OGTT 1개(개수 최소 1) · 핵심 후보에 fpg·ogtt")
def f3():
    L = core.verify(_t2d_base())
    ce = pack(L)["criteria_eval"]
    keys = {c["leaf"] for c in ce["key_info_candidates"]}
    return L, [pack(L)["state"] == "UNDETERMINED", {frozenset(p.items()) for p in ce["sat_min_cardinality"]} >= {frozenset({("fpg_ge_126", "T")}), frozenset({("ogtt2h_ge_200", "T")})},
               {"fpg_ge_126", "ogtt2h_ge_200"} <= keys]


@T("F", 4, "T2D 기준 불충족", "모든 경로 관측으로 불충족 → NOT_MET(배제 아님 표기는 BASE-10B 그대로)")
def f4():
    obs = [lab("HbA1c", "HBA1C", 5.4, "%"), lab("fasting glucose", "FPG", 90, "mg/dL"), lab("ogtt", "OGTT2H", 120, "mg/dL"), lab("random glucose", "GLU", 110, "mg/dL")]
    L = core.verify({"case_id": "f4", "judgment": dict(T2D), "observations": obs})
    return L, [pack(L)["state"] == "NOT_MET", not (pack(L).get("base10b_consistency") or {}).get("differences")]


@T("F", 5, "하나의 응답으로 판정 결정", "C1 불충족 + 무작위 혈당 250 → 고혈당 증상 조건 하나가 충족·불충족을 정함(decides_alone)")
def f5():
    obs = [lab("HbA1c", "HBA1C", 5.4, "%"), lab("fasting glucose", "FPG", 90, "mg/dL"), lab("ogtt", "OGTT2H", 120, "mg/dL"), lab("random glucose", "GLU", 250, "mg/dL"),
           code("MM:HYPERGLYCEMIC_CRISIS", "ABSENT")]   # 입력 보정: OR 의 다른 조건(위기)을 음성으로 — 없으면 '단독 결정 아님'이 맞는 결과(1차 실행에서 확인)
    L = core.verify({"case_id": "f5", "judgment": dict(T2D), "observations": obs})
    oc = pack(L)["criteria_eval"]["outcomes"]
    o = oc.get("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", {})
    return L, [pack(L)["state"] == "UNDETERMINED", o.get("decides_alone") is True, o.get("T", {}).get("state") == "MET", o.get("F", {}).get("state") == "NOT_MET"]


@T("F", 6, "하나의 응답 이후에도 추가 확인 필요", "HbA1c 7.0: FPG 음성이면 OGTT 남음(결정 아님)")
def f6():
    L = core.verify(_t2d_base())
    o = pack(L)["criteria_eval"]["outcomes"]["fpg_ge_126"]
    return L, [o["decides_alone"] is False, o["T"]["state"] == "MET", o["F"]["state"] == "UNDETERMINED"]


@T("F", 7, "기록 상충으로 판정 보류", "같은 검체 HbA1c 6.0/7.0 상충 + FPG 130 → hba1c 조건 C · 상태 미확정 · 재확인 안내")
def f7():
    obs = [lab("HbA1c", "HBA1C", 6.0, "%", specimen_id="S9"), lab("HbA1c", "HBA1C", 7.0, "%", specimen_id="S9"), lab("fasting glucose", "FPG", 130, "mg/dL")]
    L = core.verify({"case_id": "f7", "judgment": dict(T2D), "observations": obs})
    lv = pack(L)["criteria_eval"]["leaves"]["hba1c_ge_6_5"]
    return L, [lv["status"] == "C", pack(L)["state"] == "UNDETERMINED", "재확인" in lv["how_to_check"]]


@T("F", 8, "같은 검사 다른 시점 반복 이상(ADA)", "HbA1c 7.0(1주 전)·7.1(오늘) → C1 충족 · BASE-10B 와 일치")
def f8():
    obs = [lab("HbA1c", "HBA1C", 7.0, "%", "2025-12-25T08:00:00+00:00", "2025-12-25T09:00:00+00:00"), lab("HbA1c", "HBA1C", 7.1, "%")]
    L = core.verify({"case_id": "f8", "judgment": dict(T2D), "observations": obs})
    return L, [pack(L)["state"] == "MET", not (pack(L).get("base10b_consistency") or {}).get("differences")]


@T("F", 9, "폐색전증 범주형 관찰 기준(ESC)", "CTPA 분절 결손 + 임상 확률 HIGH → C1 충족 · 확률 HIGH 만 → CTPA·V/Q 핵심 후보")
def f9():
    L1 = core.verify({"case_id": "f9a", "judgment": dict(PE), "observations": [code("OBS:CTPA_RESULT", "PRESENT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"),
                                                                             code("OBS:PE_CLINICAL_PROBABILITY", "PRESENT", "HIGH")]})
    L2 = core.verify({"case_id": "f9b", "judgment": dict(PE), "observations": [code("OBS:PE_CLINICAL_PROBABILITY", "PRESENT", "HIGH")]})
    keys = {c["leaf"] for c in pack(L2)["criteria_eval"]["key_info_candidates"]}
    return {"a": L1, "b": L2}, [pack(L1)["state"] == "MET", pack(L2)["state"] == "UNDETERMINED", {"ctpa_segmental_or_proximal_defect", "vq_high_probability"} <= keys]


@T("F", 10, "철결핍(WHO) 수치 + 염증 OR", "페리틴 50(참고범위 30–400) → C1 불충족, C2 는 염증 확인 필요(CRP 또는 기록) · CRP 12 가정 → 충족")
def f10():
    L = core.verify({"case_id": "f10", "judgment": dict(IDF), "observations": [lab("ferritin", "FERRITIN", 50, "ug/L", ref=[30, 400])]})
    R = core.reevaluate_conditions(L, {"crp_gt_5": "T"})
    return {"base": L, "re": R}, [pack(L)["state"] == "UNDETERMINED", R[0]["state"] == "MET"]


# ===================== P. 제품 요청·응답 계약 =====================
@T("P", 1, "제품 ReviewBody + 확장 verification(단계·이유) → view 응답", "단계·이유 반영 · 사실 대조 · 기준 상태·부족 조건·핵심 확인 정보·확인 방법 포함 · JSON 직렬화")
def p1():
    from vcore import product_adapter as PA
    body = {"patient_id": "SYN-P2", "as_of": J, "demographics": {"age": 58, "sex": "M"},
            "labs": [{"test": "HBA1C", "value": 7.0, "unit": "%", "collected_at": T0, "available_at": T1}],
            "observations": [{"code": "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", "status": "ABSENT", "at": T1}],
            "working_diagnoses": [{"id": "w1", "label": "제2형 당뇨병", "entered_at": J}],
            "verification": {"stage": "CONFIRMED", "reasons": [{"text": "a1c", "value": 7.0, "unit": "%", "b09_test": "HBA1C"}]}}
    L = PA.review_product_body(body)
    v = L["view"]
    c0 = (v["criteria"] or [{}])[0]
    json.dumps(v, ensure_ascii=False)
    return L, [v["stage"] == "CONFIRMED", v["fact_check"] and v["fact_check"][0]["status"] == "MATCH", c0.get("state") == "UNDETERMINED",
               any(k["leaf"] == "fpg_ge_126" for k in c0.get("key_info", [])), all(k.get("how_to_check") for k in c0.get("key_info", [])),
               any(i["type"] == "CONFIRMED_WITHOUT_CRITERIA_MET" for i in v["stage_review"])]


def main():
    out, fails = [], 0
    t0 = time.time()
    for r in RES:
        try:
            L, checks = r["fn"]()
            ok, err = all(bool(c) for c in checks), None
        except Exception:  # noqa: BLE001
            import traceback
            L, checks, ok, err = None, [], False, traceback.format_exc()[-2000:]
        fails += (not ok)
        Ls = L if isinstance(L, dict) and not L.get("version") else {"main": L}

        def summ(v):
            if isinstance(v, list):
                return [{"label": p.get("label"), "state": p.get("state")} for p in v]
            if not isinstance(v, dict) or not v.get("version"):
                return None
            return {"flags": v["status_flags"], "cited": [(f["rid"], f["status"], f["why"]) for f in v["B_cited_reason_check"]],
                    "criteria": [(p.get("label"), p.get("state"), (p.get("criteria_eval") or {}).get("sat_min_cardinality")) for p in v.get("criteria") or []],
                    "request": v["criteria_run"].get("request"), "withheld": (v["criteria_run"].get("info") or {}).get("withheld"),
                    "stage_review": [i["type"] for i in v["judgment_stage_review"]["items"]]}
        out.append({"sec": r["sec"], "no": r["no"], "title": r["title"], "expected": r["expected"], "pass": ok, "checks": [bool(c) for c in checks],
                    "actual": {k: summ(v) for k, v in (Ls or {}).items()}, "error": err, "ledger": L})
        print(f"[{'PASS' if ok else 'FAIL'}] {r['sec']}{r['no']} {r['title']} {[bool(c) for c in checks]}" + (f"\n{err}" if err else ""), flush=True)
    (A / "outputs" / "test_v02.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    md = [f"# v0.2 시험 결과 ({time.strftime('%F %T')}, {len(out)}건, 실패 {fails}, {time.time() - t0:.0f}초) — 합성 사례, 실제 BASE-10B 호출", "",
          "| 구분 | 유형 | 기대 | 결과 |", "|---|---|---|---|"]
    md += [f"| {r['sec']}{r['no']} | {r['title']} | {r['expected']} | {'통과' if r['pass'] else '실패'} {r['checks']} |" for r in out]
    (A / "outputs" / "TEST_V02.md").write_text("\n".join(md) + "\n")
    print(f"FAILS={fails}")
    sys.exit(fails)


if __name__ == "__main__":
    main()

"""검증 코어 필수 기능 시험 15유형(+제품 요청 형식 1). 합성 사례(실제 지식 DB 개념 사용, 환자 자료 아님).
실행: ~/ai_env/bin/python -I tests/run_cases.py  → outputs/test_results.json · outputs/TEST_RESULTS.md · 종료 코드 = 실패 수(0 이면 전부 통과)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A))
from vcore import core, product_adapter  # noqa: E402

T0, T1, T2, J, LATER = "2026-01-01T08:00:00+00:00", "2026-01-01T09:00:00+00:00", "2026-01-01T09:30:00+00:00", "2026-01-01T10:00:00+00:00", "2026-01-01T11:00:00+00:00"
PE = {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J}


def rec(text, t=T1, rid="N1"):
    return {"record_id": rid, "text": text, "observed_at": t, "available_at": t}


def fc(L, rid="R1"):
    return next(f for f in L["B_cited_reason_check"] if f["rid"] == rid)


def names(L, cat):
    return [e["name"] for e in L["C_independent_evidence"][cat]]


CASES = []


def case(no, title, expect):
    def deco(fn):
        CASES.append((no, title, expect, fn))
        return fn
    return deco


@case(1, "인용 근거 ↔ 기록 일치", "R1 MATCH(다의 표현 'shortness of breath' 도 기록 개념과 연결)")
def c1():
    L = core.verify({"case_id": "c1", "judgment": dict(PE, reasons=[{"text": "shortness of breath"}]), "records": [rec("Patient reports shortness of breath since yesterday.")]})
    return L, [fc(L)["status"] == "MATCH"]


@case(2, "인용 근거 ↔ 기록 불일치", "R1 MISMATCH · CONFLICT_FOUND · 판단 질환 유지(자동 배제 없음)")
def c2():
    L = core.verify({"case_id": "c2", "judgment": dict(PE, reasons=[{"text": "hemoptysis"}]), "records": [rec("Patient denies hemoptysis. Reports chest pain.")]})
    return L, [fc(L)["status"] == "MISMATCH", "CONFLICT_FOUND" in L["status_flags"], L["A_judgment"]["disease_cid"] == "CUI_REDACTED"]


@case(3, "검사 결과 대기", "R1 UNCONFIRMED_AT_TIME(검사 대기) · 대기 목록 · NEEDS_FURTHER_CHECK · 음성 처리 안 함")
def c3():
    L = core.verify({"case_id": "c3", "judgment": dict(PE, reasons=[{"text": "elevated D-dimer"}]), "records": [rec("Tachypnea noted.")],
                     "observations": [{"obs_type": "lab", "name": "D-dimer", "test_status": "PENDING", "observed_at": T2, "available_at": T2}]})   # v0.2 입력 보완: 확인 시각
    f = fc(L)
    return L, [f["status"] == "UNCONFIRMED_AT_TIME", "대기" in f["why"], len(L["D_information_gaps"]["pending_tests"]) == 1, "NEEDS_FURTHER_CHECK" in L["status_flags"],
               "MISMATCH" not in json.dumps([x["status"] for x in L["B_cited_reason_check"]])]


@case(4, "판단 이유 미기재", "reasons_status NOT_GIVEN · 인용 대조 0건(이유 생성 안 함) · 독립 근거는 계산")
def c4():
    L = core.verify({"case_id": "c4", "judgment": dict(PE), "records": [rec("Tachypnea and syncope.")]})
    return L, [L["A_judgment"]["reasons_status"] == "NOT_GIVEN", L["B_cited_reason_check"] == [], L["A_judgment"]["stated_reasons"] == [],
               L["counts"]["independent_direct"] >= 1]


@case(5, "같은 관측이 여러 지식 출처와 연결", "Syncope 1항목(관계 출처 DISMECH·HSDN 보존) · 두 기록 언급도 1항목 · 독립 직접 지지 1")
def c5():
    L = core.verify({"case_id": "c5", "judgment": dict(PE), "records": [rec("Episode of syncope at home.", rid="N1"), rec("Syncope reported by family.", rid="N2")]})
    e = [x for x in L["C_independent_evidence"]["DIRECT_SUPPORT"] if x["name"] == "Syncope"]
    return L, [len(e) == 1, e and set(e[0]["relation_origins"]) >= {"DISMECH", "HSDN"}, e and e[0]["n_mentions"] == 2, L["counts"]["independent_direct"] == 1]


@case(6, "지지 근거 없음 · 반대 근거도 없음", "PATIENT_EVIDENCE_INSUFFICIENT · SUPPORT_FOUND 아님(기존 SUPPORTED 기본값 결함 재발 없음)")
def c6():
    L = core.verify({"case_id": "c6", "judgment": dict(PE), "records": [rec("Fever since two days.")]})
    return L, ["PATIENT_EVIDENCE_INSUFFICIENT" in L["status_flags"], "SUPPORT_FOUND" not in L["status_flags"], "CONFLICT_FOUND" not in L["status_flags"],
               "Fever" in names(L, "RELATION_UNCONFIRMED")]


@case(7, "직접 지지 근거 존재", "SUPPORT_FOUND · Tachypnea DIRECT_SUPPORT(관계 유형·출처·원문 위치 보존)")
def c7():
    L = core.verify({"case_id": "c7", "judgment": dict(PE), "records": [rec("Tachypnea noted on exam.")]})
    e = [x for x in L["C_independent_evidence"]["DIRECT_SUPPORT"] if x["name"] == "Tachypnea"]
    return L, ["SUPPORT_FOUND" in L["status_flags"], bool(e), e and e[0]["relations_basis"][0]["kind"] in ("PHENO", "PHENO_FREQ", "UMLS_FINDING"),
               e and e[0]["sources"][0]["span"] is not None]


@case(8, "지지와 상충 동시", "SUPPORT_FOUND 와 CONFLICT_FOUND 둘 다 · 직접 지지 1 · 명시적 반대 1")
def c8():
    L = core.verify({"case_id": "c8", "judgment": {"disease_cid": "CUI_REDACTED", "stage": "SUSPECTED", "at": J},
                     "observations": [{"cid": "HP:0001498", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1},
                                      {"cid": "HP:0000365", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1}]})   # v0.2 입력 보완
    return L, ["SUPPORT_FOUND" in L["status_flags"], "CONFLICT_FOUND" in L["status_flags"], L["counts"]["independent_direct"] == 1, L["counts"]["explicit_oppose"] == 1]


@case(9, "의료 지식 부족", "KNOWLEDGE_MISSING · PATIENT_EVIDENCE_INSUFFICIENT 아님(지식 부족과 환자 근거 부족 구분)")
def c9():
    L = core.verify({"case_id": "c9", "judgment": {"disease_cid": "CUI_REDACTED", "stage": "SUSPECTED", "at": J}, "records": [rec("Tooth pain and fever.")]})
    return L, ["KNOWLEDGE_MISSING" in L["status_flags"], "PATIENT_EVIDENCE_INSUFFICIENT" not in L["status_flags"], "SUPPORT_FOUND" not in L["status_flags"]]


@case(10, "의료 개념 연결 실패(인용 근거·판단 질환)", "R1 CONCEPT_LINK_FAILED · 소견 개념으로 연결된 판단 → JUDGMENT_LINK_FAILED")
def c10():
    L = core.verify({"case_id": "c10a", "judgment": dict(PE, reasons=[{"text": "flibbertigibbet sign"}]), "records": [rec("Tachypnea.")]})
    L2 = core.verify({"case_id": "c10b", "judgment": {"disease_text": "urinary symptoms", "stage": "SUSPECTED", "at": J}, "records": [rec("Dysuria.")]})
    return {"a": L, "b": L2}, [fc(L)["status"] == "CONCEPT_LINK_FAILED", "JUDGMENT_LINK_FAILED" in L2["status_flags"], "KNOWLEDGE_MISSING" not in L2["status_flags"]]


@case(11, "판단 이후에 확인된 검사 결과", "R1 UNCONFIRMED_AT_TIME(MISMATCH 아님) · later_info 에 표시 · 근거 장부 after_judgment")
def c11():
    L = core.verify({"case_id": "c11", "judgment": dict(PE, reasons=[{"text": "elevated D-dimer"}]),
                     "observations": [{"obs_type": "lab", "name": "D-dimer", "value": 300, "unit": "ng/mL", "ref": [0, 500], "observed_at": LATER, "available_at": LATER}]})
    f = fc(L)
    return L, [f["status"] == "UNCONFIRMED_AT_TIME", len(f["later_info"]) == 1, len(L["C_kept_separately"]["after_judgment"]) == 1]


@case(12, "서로 다른 시점 기록(잘못 비교 위험)", "시점별 변화 = 상충 아님 · 시점 미지정 인용 → 최신 기준 MISMATCH(변화 표시) · 08:00 시점 인용 → MATCH")
def c12():
    obs = [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T0, "available_at": T0},
           {"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "ABSENT", "observed_at": T2, "available_at": T2}]   # v0.2 입력 보완
    L = core.verify({"case_id": "c12a", "judgment": dict(PE, reasons=[{"text": "tachycardia"}]), "observations": obs})
    L2 = core.verify({"case_id": "c12b", "judgment": dict(PE, reasons=[{"text": "tachycardia", "observed_at": T0}]), "observations": obs})
    e = [x for x in sum(L["C_independent_evidence"].values(), []) if x["concept"] == "CUI_REDACTED"]
    return {"a": L, "b": L2}, [fc(L)["status"] == "MISMATCH", "변화" in fc(L)["why"], fc(L2)["status"] == "MATCH", e and not e[0]["record_conflict"], e and e[0]["changed_over_time"]]


@case(13, "환자 기록끼리 실제 상충(같은 시각)", "R1 RECORD_CONFLICT · 근거 항목 record_conflict · CONFLICT_FOUND")
def c13():
    obs = [{"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "PRESENT", "observed_at": T1, "available_at": T1, "record_id": "nurse"},
           {"cid": "CUI_REDACTED", "obs_type": "symptom_finding", "polarity": "ABSENT", "observed_at": T1, "available_at": T1, "record_id": "physician"}]   # v0.2 입력 보완
    L = core.verify({"case_id": "c13", "judgment": dict(PE, reasons=[{"text": "chest pain"}]), "observations": obs})
    e = [x for x in sum(L["C_independent_evidence"].values(), []) if x["concept"] == "CUI_REDACTED"]
    return L, [fc(L)["status"] == "RECORD_CONFLICT", e and e[0]["record_conflict"], "CONFLICT_FOUND" in L["status_flags"]]


@case(14, "의사의 질환 언급만 존재", "언급은 judgment_mentions 로 분리(근거 0) · PATIENT_EVIDENCE_INSUFFICIENT · SUPPORT_FOUND 아님(기존 '언급만으로 SUPPORTED' 결함 재발 없음)")
def c14():
    L = core.verify({"case_id": "c14", "judgment": dict(PE), "records": [rec("Concern for pulmonary embolism. Pulmonary embolism suspected.")]})
    return L, [len(L["C_kept_separately"]["judgment_mentions"]) >= 1, L["counts"]["independent_direct"] == 0, "SUPPORT_FOUND" not in L["status_flags"],
               "PATIENT_EVIDENCE_INSUFFICIENT" in L["status_flags"]]


@case(15, "부정 표현·비임상 제목 포함", "부정형 개념은 excluded(삭제 아님, 사유 기록) · 'X: 값' 검사 줄은 제목으로 제외 안 함 · 비임상 후보는 표시만(지지로 안 셈) · 제목 아래 병력은 과거력")
def c15():
    L = core.verify({"case_id": "c15", "judgment": dict(PE), "records": [rec("Symptoms: syncope.\nNo evidence of malignant neoplasm.\nVital signs stable.\nMedical History: hypertension.\nHemoglobin: 10.0 g/dL (low).")]})
    ex = {x["name"]: x["reason"] for x in L["C_kept_separately"]["excluded"]}
    ev_names = [e["name"] for e in sum(L["C_independent_evidence"].values(), [])]
    htn = [o for o in L["E_trace"]["observations"] if o.get("name") == "Hypertensive disease"]
    sup = L["C_independent_evidence"]["DIRECT_SUPPORT"] + L["C_independent_evidence"]["INDIRECT_SUPPORT"]
    ncl = [e for e in sum(L["C_independent_evidence"].values(), []) if e.get("nonclinical_candidate")]
    return L, [any(r.startswith("NEGATED_CONCEPT") for r in ex.values()), "No evidence of malignant neoplasm" not in ev_names,
               all(n not in ev_names for n in ex),
               any(o.get("obs_type") == "lab" and not o.get("excluded") for o in L["E_trace"]["observations"]),   # 회귀: 'Hemoglobin: 10.0 g/dL' 를 제목으로 제외하지 않음
               bool(htn) and htn[0]["temporality"] == "PAST", all(not e.get("nonclinical_candidate") for e in sup),
               all(e["category"] in ("RELATION_UNCONFIRMED", "NOT_COMPARABLE") for e in ncl)]


@case(17, "시각 없는 서로 다른 기록의 값 차이(회귀 점검에서 발견)", "시각 없는 기록의 값 차이 → 다른 기록이든 같은 서술 기록 안이든 상충 아님(NOT_COMPARABLE, time_unknown_disagreement) · 상충은 명시 시각이 같을 때만(13번)")
def c17():
    L = core.verify({"case_id": "c17a", "judgment": dict(PE, at=None, reasons=[{"text": "chest pain"}]),
                     "records": [{"record_id": "d0", "text": "Chest pain on arrival."}, {"record_id": "d1", "text": "No chest pain today."}]})
    L2 = core.verify({"case_id": "c17b", "judgment": dict(PE, at=None), "records": [{"record_id": "d0", "text": "Chest pain on arrival. No chest pain."}]})
    e = [x for x in sum(L["C_independent_evidence"].values(), []) if x["name"] == "Chest Pain"]
    e2 = [x for x in sum(L2["C_independent_evidence"].values(), []) if x["name"] == "Chest Pain"]
    return {"a": L, "b": L2}, [e and not e[0]["record_conflict"] and e[0]["time_unknown_disagreement"], "CONFLICT_FOUND" not in L["status_flags"],
                               fc(L)["status"] == "NOT_COMPARABLE", e2 and not e2[0]["record_conflict"] and e2[0]["time_unknown_disagreement"]]


@case(16, "제품 요청 형식(ReviewBody) 최소 호출 경로", "제품 JSON → case 변환 → 근거 장부 · 판단 이유·단계 미기재 표시 · 관찰 코드·검사 약어 연결")
def c16():
    body = {"patient_id": "SYN-T16", "as_of": J, "demographics": {"age": 60, "sex": "F"},
            "labs": [{"test": "TNT", "value": 8, "unit": "ng/L", "collected_at": T1, "available_at": T2}],
            "observations": [{"code": "MM:CC_DYSPNEA", "status": "PRESENT", "at": T1}, {"code": "MM:CC_SYNCOPE", "status": "PRESENT", "at": T1},
                             {"code": "MM:CC_HEMOPTYSIS", "status": "ABSENT", "at": T1}, {"code": "OBS:CTPA_RESULT", "status": "PRESENT", "value": "NORMAL", "at": T1}],
            "working_diagnoses": [{"id": "w1", "label": "폐색전증", "entered_at": J}]}
    L = product_adapter.review_product_body(body)
    return L, [L["A_judgment"]["disease_cid"] == "CUI_REDACTED", L["A_judgment"]["reasons_status"] == "NOT_GIVEN", L["A_judgment"]["stage"] == "UNSPECIFIED",
               "Syncope" in names(L, "DIRECT_SUPPORT"),
               # v0.2 설계 변경(지시 2절): 범주형 OBS 코드는 제외하지 않고 BASE-10B 로 전달 — v0.1 기대('PRODUCT_CODE_UNMAPPED 제외')는 폐기, 사유 보고서 기록
               any(o["code"] == "OBS:CTPA_RESULT" for o in (L["criteria_run"]["request"] or {}).get("observations", [])),
               bool(L.get("product_contract_gaps"))]


def main():
    res, fails = [], 0
    t0 = time.time()
    for no, title, expect, fn in CASES:
        try:
            L, checks = fn()
            ok = all(bool(c) for c in checks)
            err = None
        except Exception as e:  # noqa: BLE001
            import traceback
            L, checks, ok, err = None, [], False, traceback.format_exc()[-1500:]
        fails += (not ok)
        Ls = L if isinstance(L, dict) and "a" in L else {"main": L}
        summ = {k: ({"flags": v["status_flags"], "why": v["status_why"], "cited": [(f["rid"], f["status"], f["why"]) for f in v["B_cited_reason_check"]],
                     "counts": v["counts"], "evidence": {c: [e["name"] for e in es] for c, es in v["C_independent_evidence"].items() if es},
                     "excluded": [(x["name"], x["reason"]) for x in v["C_kept_separately"]["excluded"]],
                     "mentions": [x["name"] for x in v["C_kept_separately"]["judgment_mentions"]],
                     "criteria": {"run": (v.get("criteria_run") or {}).get("status"), "not_run": ((v.get("criteria_run") or {}).get("info") or {}).get("not_run"),
                                  "packs": [(p.get("label"), p.get("state")) for p in v.get("criteria") or []]}} if v else None) for k, v in Ls.items()}
        res.append({"no": no, "title": title, "expected": expect, "pass": ok, "checks": [bool(c) for c in checks], "actual": summ, "error": err, "ledger": L})
        print(f"[{'PASS' if ok else 'FAIL'}] {no:2d} {title} checks={[bool(c) for c in checks]}" + (f"\n{err}" if err else ""), flush=True)
    (A / "outputs" / "test_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    md = [f"# 검증 코어 기능 시험 결과 ({time.strftime('%F %T')}, {len(CASES)}건, 실패 {fails}, {time.time() - t0:.0f}초)", "",
          "합성 사례(실제 지식 DB 개념 사용). 임상 검증 아님.", "", "| # | 유형 | 기대 | 실제(플래그 · 인용 대조) | 결과 |", "|---|---|---|---|---|"]
    for r in res:
        a = r["actual"]
        act = " / ".join(f"{k}: {v['flags']} · {[(c[0], c[1]) for c in v['cited']]}" for k, v in a.items() if v) if a else "오류"
        md.append(f"| {r['no']} | {r['title']} | {r['expected']} | {act} | {'통과' if r['pass'] else '실패'} {r['checks']} |")
    (A / "outputs" / "TEST_RESULTS.md").write_text("\n".join(md) + "\n")
    print(f"FAILS={fails}")
    sys.exit(fails)


if __name__ == "__main__":
    main()

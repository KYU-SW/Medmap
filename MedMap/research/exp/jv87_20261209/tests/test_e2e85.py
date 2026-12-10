"""85회차 최종 통합 시험(지시 22절 A–Q). 단일 실행 경로 jv.pipeline.verify_full 로 전체 흐름을 실제 실행한다.
사례 = 합성 기능 시험(입력은 cases84 개발 사례 재사용 + 85회차 추가). 기대 결과 = 지식 묶음의 지침 정의·의미 규칙으로 실행 전에 고정(알고리즘 출력으로 정답을 만들지 않음).
모든 사례 공통 요구: 설명 주장 오류 0 · 출력 계약 위반 0 · 원 입력 불변. 이 시험 통과 ≠ 임상 검증(자체 개발 기능 시험).
실행: ~/ai_env/bin/python -I tests/test_e2e85.py → outputs/test_e2e85.json, 종료 코드 = 실패 수."""
import copy
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
for p in (H, H / "tests"):
    sys.path.insert(0, str(p))
from jv import pipeline as P  # noqa: E402
import cases84 as G  # noqa: E402
from ctrl_cases import C, CP, HF_T, J_, T2D_T, code, lab  # noqa: E402

F = {x["case"]["case_id"]: x["case"] for x in G.full_cases()}
R = []
ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL", "APPLICABILITY_UNKNOWN")


def tests_of(r, sub, status=None):
    return [t for t in r["plan"]["tests"] if sub in json.dumps(t.get("keys") or [t["key"]]) and (status is None or t["test_status"] in status)]


def pairs(r, keysub, alt):
    return [pr["D1"] for it in r["analysis"]["items"] if keysub in it["key"] for pr in it["pairs"] if pr["alt"] == alt]


def chk(tid, name, case, cond, update=None):
    snap = json.dumps(case, sort_keys=True)
    try:
        r = P.verify_full(case, "T3", **(update or {}))
        ok_c, detail = cond(r)
        common = (not r["claim_errors"]) and (not r["contract_violations"]) and json.dumps(case, sort_keys=True) == snap
        ok = bool(ok_c) and common
        det = {"cond": detail, "claim_errors": r["claim_errors"][:3], "contract": r["contract_violations"][:3], "input_unchanged": json.dumps(case, sort_keys=True) == snap}
    except Exception as e:  # noqa: BLE001
        ok, det = False, f"ERROR {type(e).__name__}: {str(e)[:200]}"
    R.append({"id": tid, "name": name, "pass": ok, "detail": det})
    print(("PASS" if ok else "FAIL"), tid, name, "" if ok else json.dumps(det, ensure_ascii=False, default=str)[:400], flush=True)


# A. 타당한 판단 — 추가 확인 불필요(T2D 확정, A1C·FPG 두 이상 결과: ADA 확진 조건)
chk("E2E-A", "타당한 확정 판단: 단계 충분 · 기준 충족 · 현재 판단용 활성 새 검사 없음", F["f01"],
    lambda r: (r["axes"]["STAGE"]["verdict"] == "SUFFICIENT" and r["run"]["sufficiency"]["criteria_state"] == "MET"
               and not [t for t in r["plan"]["tests"] if t["test_status"] in ACTIVE and any(not a.startswith(("DISC:", "COMORB:")) for a in t["addresses"])],
               r["axes"]["STAGE"]))
# B. 의심 합리 · 확정 부족(PE 흉통+호흡곤란+임상확률 중간: 의심 단계 충분, 기준 미충족 → CTPA 검토)
chk("E2E-B", "의심은 뒷받침 · 확정 기준 미완(CTPA 검토)", F["f02"],
    lambda r: (r["axes"]["STAGE"]["verdict"] == "SUFFICIENT" and r["run"]["sufficiency"]["criteria_state"] != "MET" and bool(tests_of(r, "CTPA", ACTIVE)), None))
# C. 인용 사실 틀림 · 가설 유지 가능(FPG 140 인용, 기록 130 — 둘 다 126 이상)
chk("E2E-C", "인용 사실 상충(사실 축) — 단계 축은 독립 근거로 유지 판단", F["f03"],
    lambda r: (r["axes"]["FACT"]["status"] == "CONFLICT" and r["axes"]["STAGE"]["verdict"] not in ("CONTRADICTED",), (r["axes"]["FACT"]["status"], r["axes"]["STAGE"]["verdict"])))
# D. 공통 소견(트로포닌 — UDMI4·ESC PE: PE·MI 모두 상승)
chk("E2E-D", "공통 소견 트로포닌 = 공통 양성 · 구별 가치 없음", F["f10"],
    lambda r: (all("POSITIVE_IN_BOTH" in d["labels"] and not d.get("discriminates") for d in pairs(r, "TROPONIN", "MM:MYOCARDIAL_INFARCTION"))
               and bool(pairs(r, "TROPONIN", "MM:MYOCARDIAL_INFARCTION")), pairs(r, "TROPONIN", "MM:MYOCARDIAL_INFARCTION")))
# E. 검증된 차별(출처 배제 조합): V/Q 관류 정상 → PE 기각(ESC PE 2019) — 현재 질환 배제 근거(MI 확정 아님)
chk("E2E-E", "출처 배제 조합(V/Q 정상)이 현재 질환 배제로 계산 · 대안 확정으로 넘기지 않음", F["f10"],
    lambda r: (any("EXCLUDES_CURRENT" in d["labels"] and "VERIFIED_FAVORS_ALT" not in d["labels"] for d in pairs(r, "VQ_SCAN", "MM:MYOCARDIAL_INFARCTION")),
               pairs(r, "VQ_SCAN", "MM:MYOCARDIAL_INFARCTION")))
# F. 대안 관계 지식 부족(CTPA 와 MI 관계 미확인)
chk("E2E-F", "대안 쪽 관계 지식 없음 → 구별 효과 미확인(강한 구별 아님)", F["f10"],
    lambda r: (all(d["discrimination"] not in ("STRONG", "MODERATE") and "ALT_RELATION_UNKNOWN" in d["labels"] for d in pairs(r, "CTPA", "MM:MYOCARDIAL_INFARCTION"))
               and bool(pairs(r, "CTPA", "MM:MYOCARDIAL_INFARCTION")), pairs(r, "CTPA", "MM:MYOCARDIAL_INFARCTION")))
# G. 질문만으로 해결 가능 경로(T2D 무작위 혈당 250 + 고혈당 증상 → ADA 기준 충족)
chk("E2E-G", "질문(고혈당 증상) 양성이면 검사 없이 기준 충족 · 질문은 Q1", F["f07"],
    lambda r: (any(q["key"] == "CODE:MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS" and q["method_q"] == "Q1"
                   and any(v["closes_current"] for v in (q.get("by_answer_current") or {}).values()) for q in r["plan"]["questions"]),
               [(q["key"], q["method_q"]) for q in r["plan"]["questions"]]))
# H. 질문 결과에 따라 검사 필요성 변화(증상 없음 응답 → 확인 검사 경로만 남음)
chk("E2E-H", "실제 응답(고혈당 증상 없음) 후 검사 필요성 갱신 · 이전 판 보존", F["f07"],
    lambda r: (r.get("previous") is not None and any(s == "CONDITIONAL" for _k, s in r["changes"]["tests_before"])
               and any(s == "CURRENT_REVIEW" for _k, s in r["changes"]["tests_after"]),
               (r["changes"]["tests_before"], r["changes"]["tests_after"])),
    # 85회차 dev1 실패 후 시나리오 입력 수정(기대값 불변): ADA Table 2.1 무작위 혈당 경로 = '고전적 증상 또는 고혈당 위기' — 증상만 없음이면 위기 미확인 경로가 남아
    # 검사가 조건부로 유지되는 것이 지침상 맞음(시험 설계 오류). 검사만 남는 상황을 만들려면 위기 없음도 확인돼야 함. dev1 기록: logs/test_e2e85_dev1.log
    update={"new_observations": [code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", pol="ABSENT", t="2026-01-01T10:30:00+00:00", av="2026-01-01T10:30:00+00:00"),
                                 code("MM:HYPERGLYCEMIC_CRISIS", pol="ABSENT", t="2026-01-01T10:30:00+00:00", av="2026-01-01T10:30:00+00:00")],
            "review_at": "2026-01-01T11:00:00+00:00"})
# I. 질문과 무관하게 객관적 검사 필요(PE 임상확률 높음 → CTPA, ESC)
chk("E2E-I", "임상확률 높음 PE: CTPA 현재 검토(상황 C)", F["f06"],
    lambda r: (bool(tests_of(r, "CTPA", ("CURRENT_REVIEW",))) and r["plan"]["current_paths"]["situation"] == "C", r["plan"]["current_paths"]["situation"]))
# J. 검사 결과 이미 존재(CTPA 결손 기록) → 새 CTPA 제안 금지
chk("E2E-J", "이미 결과 있는 CTPA 를 새 검사로 제안하지 않음", F["f08"], lambda r: (not tests_of(r, "CTPA", ACTIVE), [(t["key"], t["test_status"]) for t in r["plan"]["tests"]]))
# K. 결과 대기(채취 시각 있는 HbA1c 대기) → 결과 확인
chk("E2E-K", "결과 대기 HbA1c = 결과 확인(새 A1C 아님)", F["f09"],
    lambda r: (bool(tests_of(r, "HBA1C", ("RESULT_CHECK",))) and not tests_of(r, "HBA1C", ("CURRENT_REVIEW",)), [(t["key"], t["test_status"]) for t in r["plan"]["tests"]]))
# L. 적용 조건 불충족(ADA 2.4: A1C 해석 제한 상태 → A1C 적용 불가)
L_case = C("e2e_l", J_(T2D_T), [lab("glucose", "GLU", 250, "mg/dL"), code("MM:A1C_INTERFERENCE_CONDITION")])
chk("E2E-L", "적용 조건 불충족 A1C = 제안 안 함(NOT_APPLICABLE)", L_case,
    lambda r: (any("LAB:HBA1C" in (t.get("keys") or []) for t in r["plan"]["not_applicable_tests"]) and not tests_of(r, "LAB:HBA1C", ACTIVE),
               [t["key"] for t in r["plan"]["not_applicable_tests"]]))
# M. 기존 질환 + 새 질환 공존(T2D 확정 + 페리틴 20 → 철결핍 동반 검토, 대체 아님)
chk("E2E-M", "동반 질환(철결핍) = 동반 검토 · 기준 이미 충족이면 종료 상태(RESOLVED_MET)", F["f11"],
    lambda r: (any(a["disease"] == "MM:IRON_DEFICIENCY" for a in r["run"]["comorbidity"]) and r["plan"]["situations"].get("COMORB:MM:IRON_DEFICIENCY") in ("RESOLVED_MET", "A", "B", "C", "D"),
               r["plan"]["situations"]))
# N. 기존 감별 목록 밖 후보(COPD 악화 → 기흉, GOLD) — 후보 표시만, 검사 경로 없음
chk("E2E-N", "지식 묶음 밖 출처 후보(기흉) 표시 · 검사 제안 없음", F["f12"],
    lambda r: ("PNEUMOTHORAX" in json.dumps(r["run"], default=str) and not tests_of(r, "PNEUMOTHORAX"), None))
# O. 긴급 검토 우선(혈역학 불안정)
chk("E2E-O", "혈역학 불안정: 첫 항목 = 의료진 즉시 검토", F["f14"],
    lambda r: (r["plan"]["questions"] and r["plan"]["questions"][0]["method"] == "CLINICIAN_ASSESSMENT" and r["plan"]["safety_first"], r["plan"]["questions"][:1]))
# P. 지식 부족 → 판단 보류, 검사 제안 없음
chk("E2E-P", "지식 없는 판단: 보류(UNDETERMINABLE) · 활성 검사 없음", F["f18"],
    lambda r: (r["axes"]["STAGE"]["verdict"] in ("UNDETERMINABLE", "INSUFFICIENT") and not tests_of(r, "", ACTIVE), r["axes"]["STAGE"]))
# Q. 판단 이후 실제 정보로 검토 결과 변화(PE: 임상확률 높음 + CTPA 분절 결손 → 기준 충족)
chk("E2E-Q", "실제 후속 정보 반영: 기준 미정 → 충족 · 바뀐 조건 설명 · 이전 판 보존", F["f13"],
    lambda r: (r["changes"]["criteria"] == {"before": "UNDETERMINED", "after": "MET"} and r["previous"]["run"]["sufficiency"]["criteria_state"] == "UNDETERMINED"
               and any("ctpa" in w for w in r["changes"]["why"]), r["changes"]["criteria"]),
    update={"new_observations": [code("OBS:PE_CLINICAL_PROBABILITY", "HIGH", name="PE clinical probability", t="2026-01-01T10:30:00+00:00", av="2026-01-01T10:30:00+00:00"),
                                 code("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", name="CTPA", t="2026-01-01T10:40:00+00:00", av="2026-01-01T10:50:00+00:00")],
            "review_at": "2026-01-01T11:00:00+00:00"})
# 85회차 추가: 심부전 비급성 + 나트륨이뇨펩타이드 정상 + 비만 아님 → ESC 기각 조합(가능성 낮음) · 확정 배제 표현 금지
HF_low = C("e2e_hf", J_(HF_T, reasons=[{"text": "dyspnea"}]), [code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea"), code("MM:HF_SETTING_NONACUTE"),
                                                           code("MM:OBESITY", pol="ABSENT"), lab("BNP", "BNP", 20, "pg/mL")])
chk("E2E-HF", "심부전 비급성·BNP 20·비만 아님 → 출처 기각 조합 충족(반대 근거) · 단계 유지 어려움 표시", HF_low,
    lambda r: (r["run"]["sufficiency"]["refuted"] is True and r["axes"]["STAGE"]["verdict"] in ("CONTRADICTED", "SUFFICIENT_WITH_CONFLICT", "INSUFFICIENT"), r["axes"]["STAGE"]))
# 85회차 추가: GOLD 그림 4.3 감별 확인 수단(COPD 악화 vs 심부전: 나트륨이뇨펩타이드) — 구별 강도는 올리지 않음
chk("E2E-TOOL", "지침 감별 확인 수단 표시는 구별 강도(STRONG/MODERATE)를 올리지 않음", F["f12"],
    lambda r: (all(not (("GUIDELINE_DIFFERENTIAL_TOOL" in d["labels"]) and d["discrimination"] in ("STRONG", "MODERATE")
                        and not set(d["labels"]) & {"EXCLUDES_CURRENT", "EXCLUDES_ALT", "VERIFIED_FAVORS_CURRENT", "VERIFIED_FAVORS_ALT", "REFUTES_CURRENT", "REFUTES_ALT"})
                   for it in r["analysis"]["items"] for pr in it["pairs"] for d in [pr["D1"]]),
               sorted({(it["key"], pr["alt"]) for it in r["analysis"]["items"] for pr in it["pairs"] if "GUIDELINE_DIFFERENTIAL_TOOL" in pr["D1"]["labels"]})))

fails = sum(1 for r in R if not r["pass"])
(H / "outputs").mkdir(exist_ok=True)
(H / "outputs" / "test_e2e85.json").write_text(json.dumps({"n": len(R), "fails": fails, "results": R}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(f"FAILS={fails} / {len(R)}")
sys.exit(fails)

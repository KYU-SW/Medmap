"""85회차 출력 계약 검사(jv/contract85.py)·설명 주장 검사(jv/explain85.check_claims) 자체 시험(지시 15절 — 평가 코드 검증).
위반을 일부러 넣은 작은 합성 출력 → 해당 규칙이 잡아야 함 / 정상 출력 → 위반 0. 기대 판정은 규칙 정의에서 사람이 고정.
실행: ~/ai_env/bin/python -I tests/test_contract85.py → 종료 코드 = 실패 수."""
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv import contract85 as CT, explain85 as X  # noqa: E402

R = []


def chk(cid, name, ok, detail=None):
    R.append(bool(ok))
    print(("PASS" if ok else "FAIL"), cid, name, "" if ok else str(detail)[:300], flush=True)


def eff(**k):
    e = {"support": None, "support_class": None, "refute": False, "exclude": False, "med_refute": False, "resolve": False, "transition": [], "relation_known": True}
    e.update(k)
    return e


def an_with(effects, d1):
    return {"current": "MM:A", "items": [{"key": "K", "effects": effects, "pairs": [{"alt": "MM:B", "role": "A_ALTERNATIVE", "D1": d1, "D3": d1}]}]}


ok_an = an_with({"MM:A": {"T": eff(support="CRITERIA", support_class="DIRECT_CRITERION")}, "MM:B": {"T": eff(relation_known=False)}},
                {"labels": ["ALT_RELATION_UNKNOWN", "CURRENT_INDEPENDENT_SUPPORT"], "discrimination": "UNVERIFIED", "discriminates": False})
chk("CT0", "정상 분석 출력 → 위반 0", CT.check_analysis(ok_an) == [], CT.check_analysis(ok_an))
bad_c = an_with({"MM:A": {"T": eff()}, "MM:B": {"T": eff(refute=True, transition=["CRITERIA_NOT_MET"])}},
                {"labels": ["CRITERIA_NOT_MET_ALT"], "discrimination": "NONE", "discriminates": False})
chk("CT1", "규칙 C: 기준 불충족만으로 refute=True → 위반", any(v[0] == "C" for v in CT.check_analysis(bad_c)), CT.check_analysis(bad_c))
bad_b = an_with({"MM:A": {"T": eff(support="GUIDELINE_TRIGGER", support_class="SUSPICION_TRIGGER")}, "MM:B": {"T": eff(relation_known=False)}},
                {"labels": ["ALT_RELATION_UNKNOWN"], "discrimination": "STRONG", "discriminates": True})
chk("CT2", "규칙 B: 출처 근거 없는 STRONG → 위반", any(v[0] == "B" for v in CT.check_analysis(bad_b)), CT.check_analysis(bad_b))
chk("CT3", "규칙 H: 개별 지지만으로 구별 가치 주장 → 위반", any(v[0] == "H" for v in CT.check_analysis(bad_b)), CT.check_analysis(bad_b))
bad_i = an_with({"MM:A": {"T": eff()}, "MM:B": {"T": eff(support="CRITERIA", support_class="DIRECT_CRITERION")}},
                {"labels": ["REFUTES_CURRENT", "ALT_INDEPENDENT_SUPPORT"], "discrimination": "MODERATE", "discriminates": True})
chk("CT4", "규칙 I: 대안 지지를 현재 반박으로 표시(의학적 반박 없음) → 위반", any(v[0] == "I" for v in CT.check_analysis(bad_i)), CT.check_analysis(bad_i))
pl_enum = {"tests": [{"key": "LAB:X", "keys": ["LAB:X"], "test_status": "MAYBE", "info_items": ["D:I1"], "addresses": []}], "current_paths": {}}
chk("CT5", "규칙 ENUM: 정의 밖 검사 상태 → 위반", any(v[0] == "ENUM" for v in CT.check_plan(pl_enum)), CT.check_plan(pl_enum))
pl_q = {"tests": [{"key": "LAB:X", "keys": ["LAB:X"], "test_status": "CURRENT_REVIEW", "info_items": [], "addresses": ["CURRENT"]}], "current_paths": {}}
chk("CT6", "규칙 Q: 출처 검사 항목 없는 활성 새 검사 → 위반", any(v[0] == "Q" for v in CT.check_plan(pl_q)), CT.check_plan(pl_q))
pl_p = {"tests": [], "current_paths": {"situation": "C", "paths": [{"class": "TEST_REQUIRED"}, {"class": "METHOD_UNKNOWN"}]}}
chk("CT7", "규칙 P: 방법 불명 경로가 있는데 상황 C → 위반", any(v[0] == "P" for v in CT.check_plan(pl_p)), CT.check_plan(pl_p))
led_none = {"V_validated": {"pending": [], "usable": []}}
pl_k = {"tests": [{"key": "LAB:HBA1C", "keys": ["LAB:HBA1C"], "test_status": "RESULT_CHECK", "info_items": ["T:I4"], "addresses": []}], "current_paths": {}}
chk("CT8", "규칙 K: 결과 대기 관측 없는 결과 확인 → 위반", any(v[0] == "K" for v in CT.check_plan(pl_k, ledger=led_none)), CT.check_plan(pl_k, ledger=led_none))
led_ordered = {"V_validated": {"pending": [{"b09_test": "HBA1C", "test_status": "PENDING", "origin": "RECORD_TEXT", "obs_type": "lab"}], "usable": []}}
chk("CT9", "규칙 L: 주문·시행 여부 미확인 검사를 결과 확인으로 → 위반", any(v[0] == "K" for v in CT.check_plan(pl_k, ledger=led_ordered)), CT.check_plan(pl_k, ledger=led_ordered))
led_await = {"V_validated": {"pending": [{"b09_test": "HBA1C", "test_status": "PENDING", "origin": "STRUCTURED", "observed_at": "2026-01-01T08:00:00+00:00", "obs_type": "lab"}], "usable": []}}
chk("CT10", "대조: 시행됨·결과 대기 관측이 있으면 결과 확인은 위반 아님", CT.check_plan(pl_k, ledger=led_await) == [], CT.check_plan(pl_k, ledger=led_await))
an_j = {"items": [{"key": "K", "effects": {}, "pairs": [{"alt": "MM:B", "D1": {"labels": ["COMMON_SUPPORT", "POSITIVE_IN_BOTH"]}, "D3": {"labels": ["COMMON_SUPPORT", "POSITIVE_IN_BOTH"]}}]}]}
pl_j = {"questions": [{"key": "K", "addresses": ["COMORB:MM:B"]}], "tests": [], "current_paths": {}}
chk("CT11", "규칙 J: 공통 소견만 있는 항목이 동반 질환 문제를 다룸 → 위반", any(v[0] == "J" for v in CT.check_plan(pl_j, an_j)), CT.check_plan(pl_j, an_j))

# 설명 주장 검사(check_claims)
o = {"_ledger": {"V_validated": {"usable": [{"oid": "o1", "obs_type": "lab", "b09_test": "GLU"}], "pending": []}, "E_trace": {"after_judgment": [{"oid": "f1"}]}},
     "judgment": {"stage": "SUSPECTED"}}
cl = [{"type": "MEDICAL_RELATION", "obs_ids": ["f1"], "relation": "GENERAL_SUPPORT", "conclusion": "GENERAL_SUPPORT", "text": "x"}]
chk("CL1", "미래 정보(판단 이후 관측)를 근거로 쓴 주장 → FUTURE_INFO_AS_EVIDENCE", any(e[0] == "FUTURE_INFO_AS_EVIDENCE" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
cl = [{"type": "MEDICAL_RELATION", "obs_ids": ["zz"], "relation": "GENERAL_SUPPORT", "conclusion": "GENERAL_SUPPORT", "text": "x"}]
chk("CL2", "기록에 없는 관측을 쓴 주장 → FACT_NOT_IN_RECORD", any(e[0] == "FACT_NOT_IN_RECORD" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
cl = [{"type": "TEST_NEED", "key": "LAB:GLUCOSE", "keys": ["LAB:GLUCOSE"], "test_status": "CURRENT_REVIEW", "kind": "NEW_TEST_REVIEW", "condition": [], "text": "x"}]
chk("CL3", "이미 결과 있는 검사를 새 검사로 → EXISTING_TEST_AS_NEW", any(e[0] == "EXISTING_TEST_AS_NEW" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
cl = [{"type": "TEST_NEED", "key": "LAB:GLUCOSE_2H_OGTT", "keys": ["LAB:GLUCOSE_2H_OGTT"], "test_status": "CONDITIONAL", "kind": "NEW_TEST_REVIEW", "condition": [], "text": "x"}]
chk("CL4", "대조: 다른 검사 개념(GLU 결과 · OGTT 제안)은 오류 아님(문자열 포함 오판 방지)", not X.check_claims(cl, o), X.check_claims(cl, o))
cl = [{"type": "TEST_NEED", "key": "LAB:X", "keys": ["LAB:X"], "test_status": "CURRENT_REVIEW", "kind": "NEW_TEST_REVIEW", "condition": [{"p": "F"}], "text": "x"}]
chk("CL5", "적용 조건 F 인데 활성 제안 → APPLICABILITY_IGNORED", any(e[0] == "APPLICABILITY_IGNORED" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
cl = [{"type": "QUESTION_NEED", "key": "LAB:X", "method": "TEST", "text": "x"}]
chk("CL6", "검사로만 확인되는 정보를 질문으로 해결한다고 함 → TEST_AS_QUESTION", any(e[0] == "TEST_AS_QUESTION" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
cl = [{"type": "DISCRIMINATION", "key": "K", "relation": ["ALT_RELATION_UNKNOWN"], "conclusion": "STRONG", "text": "x"}]
chk("CL7", "관계 미확인으로 강한 구별 주장 → KNOWLEDGE_GAP_AS_DISCRIMINATION", any(e[0] == "KNOWLEDGE_GAP_AS_DISCRIMINATION" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
cl = [{"type": "STAGE_SUFFICIENCY", "state": "UNDETERMINED", "conclusion": "SUFFICIENT", "text": "x"}]
o2 = dict(o, judgment={"stage": "CONFIRMED"})
chk("CL8", "확정 단계인데 기준 미충족 상태로 '충분' 주장 → CONFIRMED_WITHOUT_CRITERIA", any(e[0] == "CONFIRMED_WITHOUT_CRITERIA" for e in X.check_claims(cl, o2)), X.check_claims(cl, o2))
cl = [{"type": "DISCRIMINATION", "key": "K", "relation": ["CRITERIA_NOT_MET_ALT"], "conclusion": "NONE", "text": "K: B 배제"}]
chk("CL9", "기준 불충족을 '배제'로 설명한 문장 → TEXT_CLAIMS_EXCLUSION", any(e[0] == "TEXT_CLAIMS_EXCLUSION" for e in X.check_claims(cl, o)), X.check_claims(cl, o))
fails = R.count(False)
print(f"FAILS={fails} / {len(R)}")
sys.exit(fails)

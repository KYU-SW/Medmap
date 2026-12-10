"""전체 통합 시험(12-7) — 실제 공통 코어 호출만(모의 함수·고정 출력 없음). 자체 개발 시험.
흐름: 의료진 판단 → 인용 사실 검증 → 근거 가치 → 단계 충분성 → 부족 이유 → 대안 → 구별 질문 → 질문 응답(실제 응답 반영)
      → 필요한 검사 → 검사 결과 → 판단 갱신. + 검사 적용 조건 · 대안 변경 시 구별 항목 변화(변형 관계) · 원 입력 불변.
실행: ~/ai_env/bin/python -I tests/test_integration.py → outputs/test_integration.json, 종료 코드 = 실패 수."""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
from jv import differential as DF, pipeline as P  # noqa: E402
from vcore import core  # noqa: E402
from ctrl_cases import CP, DD, PROB, R_CP, J, LATER, T2, code  # noqa: E402

R = []


def chk(name, ok, detail=None):
    R.append({"name": name, "pass": bool(ok), "detail": detail})


CCDYS = lambda **k: code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea", **k)
case = {"case_id": "it1", "judgment": {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J, "reasons": [R_CP()]}, "observations": [CP(), CCDYS()]}
snap = json.dumps(case, sort_keys=True)
o1 = P.run2(case)
chk("1 인용 사실 검증 MATCH", [c["status"] for c in o1["cited_fact_checks"]] == ["MATCH"], o1["cited_fact_checks"])
chk("2 근거 가치: 흉통·호흡곤란 = 지침 비특이 의심 계기", {e["name"]: e["value_class"] for e in o1["evidence_value"]} == {"chest pain": "NONSPECIFIC_TRIGGER", "dyspnea": "NONSPECIFIC_TRIGGER"},
    [(e["name"], e["value_class"]) for e in o1["evidence_value"]])
chk("3 단계 충분성: 의심 뒷받침", "SUPPORTED" in o1["states"], o1["states"])
chk("4 부족 이유: D3(특이성)·D4(기준 미확인)", {"D3", "D4"} <= {r["code"] for r in o1["reasons"]}, [r["code"] for r in o1["reasons"]])
chk("5 대안: 급성 심근경색(지침 감별) A", any(a["disease"] == "MM:MYOCARDIAL_INFARCTION" and a["role"] == "A_ALTERNATIVE" for a in o1["alternatives"]))
chk("6 구별 질문·검사가 심근경색을 겨냥", any(q["alt"] == "MM:MYOCARDIAL_INFARCTION" for q in o1["distinguishing_questions"] + o1["distinguishing_tests"]))
chk("7 현재 검증 검사: 임상 확률 평가(I1) 제안, D-dimer(I2)는 적용 조건 미확인", "I1" in [t["id"] for t in o1["tests"]]
    and all(t["applicability"] != "충족" for t in o1["tests"] if t["id"] == "I2"), [(t["id"], t["applicability"]) for t in o1["tests"]])
# 질문 응답(실제) — 임상 확률 중간
u1 = P.update2(case, o1, [PROB("INTERMEDIATE") | {"observed_at": T2, "available_at": LATER}], "2026-01-01T11:30:00+00:00")
o2 = u1["updated"]
chk("8 응답 반영: 이전 결과 보존", u1["previous"]["states"] == o1["states"])
chk("9 응답 뒤 D-dimer(I2) 적용 조건 충족", any(t["id"] == "I2" and t["applicability"] == "충족" for t in o2["tests"]), [(t["id"], t["applicability"]) for t in o2["tests"]])
# 검사 결과(실제) — D-dimer 음성
u2 = P.update2(dict(case, observations=case["observations"] + [PROB("INTERMEDIATE") | {"observed_at": T2, "available_at": LATER}]), o2,
               [DD("NEGATIVE") | {"observed_at": "2026-01-01T11:40:00+00:00", "available_at": "2026-01-01T11:50:00+00:00"}], "2026-01-01T12:00:00+00:00")
o3 = u2["updated"]
chk("10 검사 결과 반영: 기각 조합 충족 → 의심 판단에 반대 근거", "CONTRARY_EVIDENCE" in o3["states"] and o3["sufficiency"]["refuted"], o3["states"])
chk("11 원 사례 입력 불변", json.dumps(case, sort_keys=True) == snap)
# 검사 적용 조건(임상 확률 높음 → D-dimer 제외)
c16 = {"case_id": "it2", "judgment": {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J, "reasons": [R_CP()]}, "observations": [CP(), PROB("HIGH")]}
o4 = P.run2(c16)
chk("12 임상 확률 높음 → D-dimer(I2) 제안 안 함(적용 조건 불충족), CTPA(I3) 제안", "I2" not in [t["id"] for t in o4["tests"]] and "I3" in [t["id"] for t in o4["tests"]],
    [t["id"] for t in o4["tests"]])
# 대안 변경 → 구별 항목 변화(같은 사례·같은 장부)
led = P._postprocess_cited(case, core.verify(case))
alts, _ = DF.compare(case, led, o1["states"], o1["evidence_value"], "B19")
mi = [a for a in alts if a["disease"] == "MM:MYOCARDIAL_INFARCTION"]
hf = [dict(a, role="A_ALTERNATIVE") for a in alts if a["disease"] == "MM:HEART_FAILURE"] or []
if not hf:
    _c, hl = DF._alt_ledger(case, led, "MM:HEART_FAILURE")
    hf = [{"disease": "MM:HEART_FAILURE", "label": "심부전", "role": "A_ALTERNATIVE", "cid": DF.pack_cid("MM:HEART_FAILURE"), "_alt_led": hl, "criteria_state": None, "shared": []}]
i_mi = {q["item"] for q in DF.distinguishing_items(case, led, o1["states"], mi)} | {t["name"] for t in DF.distinguishing_tests(led, mi)}
i_hf = {q["item"] for q in DF.distinguishing_items(case, led, o1["states"], hf)} | {t["name"] for t in DF.distinguishing_tests(led, hf)}
i_none = DF.distinguishing_items(case, led, o1["states"], []) + DF.distinguishing_tests(led, [])
chk("13 대안 변경(심근경색 → 심부전) 시 구별 항목이 달라짐", i_mi and i_hf and i_mi != i_hf, {"MI": sorted(i_mi), "HF": sorted(i_hf)})
chk("14 대안 입력이 없으면 구별 항목 없음(현재 가설 부족 정보 나열을 구별이라 부르지 않음)", not i_none)
# 대기 검사: 기록 확인(결과 대기)으로 표시, 사용 가능 근거·기준 조건에 쓰지 않음(M18 보강)
from ctrl_cases import pending, A1C, R_A1C  # noqa: E402
cp = {"case_id": "it3", "judgment": {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J, "reasons": [R_A1C()]}, "observations": [pending("HbA1c", "HBA1C")]}
o5 = P.run2(cp)
led5 = o5["_ledger"]
chk("15 대기 검사 = 결과 확인 항목(새 검사 아님), 검증 입력의 사용 가능 관측 아님", any(r.get("key") == "PENDING:HBA1C" for r in o5["record_checks"])
    and not led5["V_validated"]["usable"] and len(led5["V_validated"]["pending"]) == 1, [r.get("key") for r in o5["record_checks"]])
# 결과 확인 시각 < 채취 시각 관측: 사실 대조 일치로 쓰지 않음·근거 장부 제외(M13 보강)
bad = dict(A1C(7.0), observed_at="2026-01-01T09:00:00+00:00", available_at="2026-01-01T08:00:00+00:00")
ct = {"case_id": "it4", "judgment": {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J, "reasons": [R_A1C()]}, "observations": [bad]}
o6 = P.run2(ct)
chk("16 결과 시각 < 채취 시각 → 인용 일치 아님·근거 장부 제외·기준 조건 미사용", o6["cited_fact_checks"][0]["status"] != "MATCH"
    and any("TIME_ORDER_INVALID" in (x.get("reason") or "") for x in o6["_ledger"]["C_kept_separately"]["excluded"])
    and o6["sufficiency"]["leaf_states"].get("hba1c_ge_6_5") != "T", [o6["cited_fact_checks"], o6["sufficiency"]["leaf_states"]])
nf = sum(not r["pass"] for r in R)
# 근거 없는 대안 금지(M20 보강): 피로만 있는 COPD 의심 → 혼동·동반 후보(A/B) 없음(공통 소견만 후보는 개수만)
cn = {"case_id": "it5", "judgment": {"disease_text": "copd", "stage": "SUSPECTED", "at": J, "reasons": [{"text": "fatigue"}]},
      "observations": [code("MM:FATIGUE", cid="CUI_REDACTED", name="fatigue")]}
o7 = P.run2(cn)
ab = [a["disease"] for a in o7["alternatives"] + o7["comorbidity"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
R.append({"name": "17 비특이 소견 하나로 근거 없는 대안·동반 후보를 내지 않음", "pass": not ab and not o7["distinguishing_questions"], "detail": ab[:10]})
# 공유 관측으로만 충족된 후보 기준 조건은 '동반 검토' 근거 아님 · 지침 '공존 가능' 목록은 '혼동(A)' 근거 아님(M21 보강, 출력 사례 검토에서 발견)
roles1 = {a["disease"]: a["role"] for a in o1["alternatives"] + o1["comorbidity"]}
R.append({"name": "18 PE 의심(흉통·호흡곤란): COPD 동반 검토(B) 아님 · COPD 급성 악화(공존 목록) 혼동(A) 아님",
          "pass": roles1.get("MM:COPD") not in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW") and roles1.get("MM:COPD_EXACERBATION") != "A_ALTERNATIVE", "detail": roles1})
# 검사 이름이 카탈로그 이름과 달라도 제품·기준 검사 코드로 같은 검사 정규화(M19 보강): 무작위 혈당 250 mg/dL 인용 ↔ 기록 2500 mg/L
from ctrl_cases import lab as _lab  # noqa: E402
cg = {"case_id": "it6", "judgment": {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J,
                                      "reasons": [{"text": "glucose", "value": 250, "unit": "mg/dL", "b09_test": "GLU"}]},
      "observations": [_lab("random plasma glucose", "GLU", 2500, "mg/L")]}
o8 = P.run2(cg, light=True)
R.append({"name": "19 이름이 카탈로그와 달라도 검사 코드로 정규화: 250 mg/dL 인용 ↔ 2500 mg/L 기록 = 일치", "pass": o8["cited_fact_checks"][0]["status"] == "MATCH", "detail": o8["cited_fact_checks"]})
nf = sum(not r["pass"] for r in R)
(H / "outputs" / "test_integration.json").write_text(json.dumps({"fails": nf, "rows": R}, ensure_ascii=False, indent=1, default=str))
for r in R:
    print("PASS" if r["pass"] else "FAIL", r["name"], "" if r["pass"] else json.dumps(r["detail"], ensure_ascii=False, default=str)[:400])
sys.exit(nf)

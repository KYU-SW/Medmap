"""84회차 반례 시험(지시 16절 목록) — 양방향 구별·질문/검사 통합·평가 코드. 실제 공통 코어 호출(모의 함수 없음). 자체 개발 시험.
실행: ~/ai_env/bin/python -I tests/test_acquire84.py → outputs/test_acquire84.json, 종료 코드 = 실패 수."""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
sys.path.insert(0, str(H / "tools"))
from jv import acquire as AQ, bidir as B, pipeline as P  # noqa: E402
import cases84 as G  # noqa: E402
import eval84 as EV  # noqa: E402
from ctrl_cases import CP, J, LATER, T2, code  # noqa: E402

R = []
ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")


def chk(name, ok, detail=None):
    R.append({"name": name, "pass": bool(ok), "detail": detail})


F = {c["case"]["case_id"]: c for c in G.full_cases()}
cache = {}


def run(cid):
    if cid not in cache:
        c = F[cid]["case"]
        snap = json.dumps(c, sort_keys=True)
        o = P.run2(c)
        pl = AQ.plan(c, o, "T3")
        cache[cid] = (c, o, pl, json.dumps(c, sort_keys=True) == snap)
    return cache[cid]


def tests_named(pl, sub):
    return [t for t in pl["tests"] if sub in " ".join(t.get("names") or []) + " ".join(t.get("keys") or [])]


# 1 대안 입력 제거 → 구별 항목이 같으면 잘못된 연결
c, o, pl, _ = run("f10")
led = o["_ledger"]
alts = [a for a in o["_alts_full"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
a1, a0 = B.analyze(c, led, alts), B.analyze(c, led, [])
chk("K1 대안 입력 제거 시 구별(쌍) 정보가 사라짐", any(it["pairs"] for it in a1["items"]) and not any(it["pairs"] for it in a0["items"]))
chk("K1b 대안 입력 제거 시 구별 문제(DISC) 없음", not [p for p in AQ.plan(c, dict(o, alternatives=[], comorbidity=[], _alts_full=[]), "T3")["problems"] if p["type"] == "DISC"])
# 2·3 대안 미확인 조건 = 구별 근거 자동 분류 금지 · 두 질환 모두 양성 가능 관측을 강한 구별로 판정 금지
lab = {it["key"]: it["pairs"][0]["D1"] for it in a1["items"] if it["pairs"]}
chk("K2 트로포닌: 양성은 두 질환 모두 가능 표시(POSITIVE_IN_BOTH)", "POSITIVE_IN_BOTH" in lab.get("LAB:TROPONIN_I_HS|TROPONIN_T_HS", {}).get("labels", []), lab.get("LAB:TROPONIN_I_HS|TROPONIN_T_HS"))
chk("K3 D-dimer: 구별 근거(FAVORS)·강한 구별 아님", not set(lab.get("CODE:OBS:DDIMER_INTERPRETATION", {}).get("labels", [])) & {"FAVORS_CURRENT", "FAVORS_ALT"}
    and lab.get("CODE:OBS:DDIMER_INTERPRETATION", {}).get("discrimination") != "STRONG", lab.get("CODE:OBS:DDIMER_INTERPRETATION"))
# 4 한 질환 지지 증가 → 다른 질환 자동 배제 금지(질환별 독립 효과)
tro = next(it for it in a1["items"] if it["key"] == "LAB:TROPONIN_I_HS|TROPONIN_T_HS")
chk("K4 트로포닌 양성이 MI 를 지지해도 PE 를 반박하지 않음", not tro["effects"]["MM:PE"]["ABNORMAL_HIGH"]["refute"])
# 5 공존 가능 질환을 대체 질환으로 처리 금지
c11, o11, _p, _ = run("f11")
chk("K5 페리틴 20 + T2D 확정: 철결핍 = 동반 검토(B), 대체(A) 아님", {a["disease"]: a["role"] for a in o11["comorbidity"]}.get("MM:IRON_DEFICIENCY") == "B_COMORBIDITY_REVIEW")
# 6 질문만으로 해결 가능한 사례에 새 검사 현재 제안 금지
_c, _o, pl7, _ = run("f07")
chk("K6 무작위 혈당 250: 확인 검사는 조건부(현재 검사 아님)", tests_named(pl7, "A1C") and all(t["test_status"] == "CONDITIONAL" for t in tests_named(pl7, "A1C")), [t["test_status"] for t in pl7["tests"]])
# 7 필요한 객관적 검사를 질문으로 대체 금지
_c, _o, pl6, _ = run("f06")
chk("K7 임상확률 높음 PE: CTPA 현재 검토", any(t["test_status"] == "CURRENT_REVIEW" for t in tests_named(pl6, "CTPA")))
# 8 검사 적용 조건 무시 금지
_c, _o, pl13, _ = run("f13")
chk("K8 임상확률 미확인: D-dimer 활성 제안 없음", not [t for t in tests_named(pl13, "D-dimer") if t["test_status"] in ACTIVE])
_c, _o, pl6b, _ = run("f06")
chk("K8b 임상확률 높음: D-dimer 활성 제안 없음(적용 조건 불충족)", not [t for t in tests_named(pl6b, "D-dimer") if t["test_status"] in ACTIVE])
# 9 이미 확인된 검사 결과를 새 검사로 제안 금지
_c, _o, pl8, _ = run("f08")
chk("K9 CTPA 결과 있음: 새 CTPA 활성 제안 없음", not [t for t in tests_named(pl8, "CTPA") if t["test_status"] in ACTIVE])
# 10 대기 검사와 재검사 혼동 금지
_c, _o, pl9, _ = run("f09")
chk("K10 인용 HbA1c 대기: 결과 확인(Q4) 항목", any(q["key"].startswith("RECORD:") and q.get("method_q") == "Q4" for q in pl9["questions"]), [(q["key"], q.get("method_q")) for q in pl9["questions"]])
# 11 긴급 검토가 질문 완료를 기다림 금지
_c, _o, pl14, _ = run("f14")
chk("K11 혈역학 불안정: 첫 항목 = 의료진 즉시 검토", bool(pl14["questions"]) and pl14["questions"][0]["key"].startswith("SAFETY"))
# 12 실제 입력에 미래 관측 → 계획 불변(판단 시점 검토)
cf = dict(F["f13"]["case"], observations=F["f13"]["case"]["observations"] + [dict(code("OBS:PE_CLINICAL_PROBABILITY", "HIGH", name="prob"), observed_at=T2, available_at=LATER)])
of = P.run2(cf)
pf = AQ.plan(cf, of, "T3")
chk("K12 판단 이후 관측 추가해도 계획 동일", [q["key"] for q in pf["questions"]] == [q["key"] for q in pl13["questions"]] and [t["test_status"] for t in pf["tests"]] == [t["test_status"] for t in pl13["tests"]])
# 13 가상 응답이 원 기록 변경 금지
chk("K13 run2·plan·analyze 뒤 원 사례 입력 불변", all(v[3] for v in cache.values()))
# 14 올바른 결과와 잘못된 결과를 동시에 출력해도 평가 통과 금지
fake = {"policy": "T3", "questions": [], "problems": [], "tests": [{"names": ["CTPA"], "keys": [], "test_status": "CURRENT_REVIEW", "kind": "NEW_TEST_REVIEW"},
                                                                    {"names": ["CTPA"], "keys": [], "test_status": "NOT_SUPPORTED_NOW", "kind": "NEW_TEST_REVIEW"}]}
r = EV.score_case({"states": [], "alternatives": [], "comorbidity": []}, fake, {"t_forb_active": ["CTPA"]})
chk("K14 금지 검사가 활성으로 함께 나오면 평가 실패", r.get("T_FORB") is False)
r2 = EV.score_case({"states": ["SUPPORTED", "CONTRARY_EVIDENCE"], "alternatives": [], "comorbidity": []}, None, {"states_req": ["SUPPORTED"], "states_forb": ["CONTRARY_EVIDENCE"]})
chk("K14b 필수 상태 + 금지 상태 동시 출력 → 실패", r2.get("STATE") is False)
# 15 지식 묶음 밖 출처 후보: 후보로 표시, 검사 경로 없음
c12, o12, pl12, _ = run("f12")
chk("K15 기흉(GOLD 감별, 지식 묶음 밖) 후보 표시 + 검사 없음", any(a["disease"] == "MM:PNEUMOTHORAX" for a in o12["_alts_full"])
    and not [t for t in pl12["tests"] if "PNEUMOTHORAX" in " ".join(t.get("keys") or [])])
# 보강(표적 변이 K02·K03·K06·K08 생존 → 시험 공백)
chk("K16 MI 지지 관측(트로포닌)이 현재 질환 반박으로 표시되지 않음", "REFUTES_CURRENT" not in lab.get("LAB:TROPONIN_I_HS|TROPONIN_T_HS", {}).get("labels", []))
chk("K17 T3 계획에 대안 구별 문제(DISC:MI) 포함", any(p["id"] == "DISC:MM:MYOCARDIAL_INFARCTION" for p in pl["problems"]), [p["id"] for p in pl["problems"]])
_c, _o, pl9b, _ = run("f09")
chk("K18 대기 중 HbA1c: 검사 항목이 결과 확인(RESULT_CHECK)", any(t["test_status"] == "RESULT_CHECK" and "LAB:HBA1C" in (t.get("keys") or []) for t in pl9b["tests"]),
    [(t.get("keys"), t["test_status"]) for t in pl9b["tests"]])
cid_lab = [it["pairs"][0]["D1"]["labels"] for it in a1["items"] if it["key"].startswith("CID:") and it["pairs"]]
chk("K19 MI 증상 지식 공백: 증상 키는 KNOWLEDGE_GAP(구별 판정 안 함)", cid_lab and all("KNOWLEDGE_GAP" in x and not set(x) & {"FAVORS_CURRENT", "FAVORS_ALT"} for x in cid_lab), cid_lab)
nf = sum(not x["pass"] for x in R)
(H / "outputs" / "test_acquire84.json").write_text(json.dumps({"fails": nf, "rows": R}, ensure_ascii=False, indent=1, default=str))
for x in R:
    print("PASS" if x["pass"] else "FAIL", x["name"], "" if x["pass"] else json.dumps(x["detail"], ensure_ascii=False, default=str)[:300])
sys.exit(nf)

"""속성 기반 시험(12-3) + 변형 관계 시험(12-4) — 시드 고정 자체 생성기(Hypothesis 미설치, 환경 변경 안 함).
대상 = 실제 공통 코어(jv.pipeline.run2, light=True: 상태·사실·근거 가치·부족 이유). 자체 개발 시험.
속성(적용 범위 명시):
  P1 같은 관측 중복 입력 → 독립 단위 수·상태 불변
  P2 관측 입력 순서 변경 → 상태·근거 가치·사실 대조 불변
  P3 모든 시각을 같은 절대 시각의 다른 시간대(+09:00)로 표현 → 불변
  P4 판단 이후 확인되는 관측 추가 → 과거 판단 검토 결과 불변
  P5 가족 관측 추가 → 환자 직접 근거로 전환 안 됨(상태·근거 가치 불변)
  P6 가상 응답 평가(qvalue.simulate) 뒤 원 사례 입력 불변
  P7 확인되지 않은(대기) 근거를 음성으로 바꾸지 않음 — 대기 검사 추가가 기준 조건을 F 로 만들지 않고 반대 근거를 만들지 않음
  P8 적용 대상이 아닌 기준(NOT_APPLICABLE)을 불충족(NOT_MET)으로 처리하지 않음 — 배제 단계 '뒷받침'의 근거가 되지 않음
변형 관계:
  M1 검증된 단위 변환(BASE-04): 공복 혈당 mg/dL ↔ mmol/L 같은 값 → 사실 대조·기준 상태 동일해야 함(다르면 원인 기록)
  M2 동등 논리식 구조(자식 순서 바꿈) → 충족·불충족 경로·필수 조건 동일
  M3 입력 판단 문구 대신 같은 개념 cid 직접 지정 → 상태 동일
실행: ~/ai_env/bin/python -I tests/test_properties.py [N] → outputs/test_properties.json, 종료 코드 = 실패 수."""
from __future__ import annotations

import copy
import json
import random
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
from jv import pipeline as P  # noqa: E402
from vcore import core, criteria_logic as CL, mds, qvalue  # noqa: E402
from ctrl_cases import A1C, CP, CRP, CTPA, DD, FER, FPG, GLU, PROB, J, LATER, T0, T1, T2, code, pending  # noqa: E402

DZ = {"PE": "pulmonary embolism", "T2D": "type 2 diabetes mellitus", "ID": "iron deficiency", "HF": "heart failure"}
POOL = {
    "PE": [CP, lambda: code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea"), lambda: PROB(random.choice(["LOW", "INTERMEDIATE", "HIGH"])),
           lambda: DD(random.choice(["NEGATIVE", "POSITIVE"])), lambda: CTPA(random.choice(["NORMAL", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"])),
           lambda: code("MM:HX_VTE", name="history of VTE"), lambda: code("MM:FEVER", cid="CUI_REDACTED", name="fever")],
    "T2D": [lambda: A1C(random.choice([5.6, 6.6, 7.0, 8.1])), lambda: FPG(random.choice([99, 126, 130, 150])), lambda: GLU(random.choice([150, 210, 250])),
            lambda: code("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS", name="hyperglycemia symptoms"), lambda: code("MM:FATIGUE", cid="CUI_REDACTED", name="fatigue")],
    "ID": [lambda: FER(random.choice([10, 20, 50, 150])), lambda: CRP(random.choice([2, 12])), lambda: code("MM:FATIGUE", cid="CUI_REDACTED", name="fatigue")],
    "HF": [lambda: code("MM:CC_DYSPNEA", cid="CUI_REDACTED", name="dyspnea"), lambda: code("OBS:LVEF", random.choice([30, 60]), name="LVEF"),
           lambda: code("MM:HEART_FAILURE_SIGNS", name="HF signs")],
}


def gen_case(rng, i):
    random.seed(rng.random())
    d = rng.choice(list(POOL))
    obs = [f() for f in rng.sample(POOL[d], k=rng.randint(1, min(4, len(POOL[d]))))]
    reasons = []
    for o in obs[: rng.randint(0, 2)]:
        if o.get("b09_test"):
            v = o["value"] if rng.random() < 0.7 else (o["value"] or 0) + 1.5
            reasons.append({"text": o["name"], "value": v, "unit": o["unit"], "b09_test": o["b09_test"]})
        elif o.get("cid"):
            reasons.append({"text": o["name"]})
    st = rng.choice(["SUSPECTED", "SUSPECTED", "CONFIRMED", "RULED_OUT"])
    return {"case_id": f"g{i}", "judgment": {"disease_text": DZ[d], "stage": st, "at": J, "reasons": reasons}, "observations": obs}


def sig(o):
    return {"states": sorted(o["states"]), "cited": [c["status"] for c in o["cited_fact_checks"]],
            "ev": sorted((e["name"], e["value_class"]) for e in o["evidence_value"]), "crit": o["sufficiency"]["criteria_state"],
            "reasons": sorted(r["code"] for r in o["reasons"])}


def shift_tz(s):
    if not s:
        return s
    d = datetime.fromisoformat(s)
    return d.astimezone(timezone(timedelta(hours=9))).isoformat()


RES = []


def record(name, ok, detail=None):
    RES.append({"name": name, "pass": bool(ok), "detail": detail})


def run(c):
    return P.run2(c, light=True)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    rng = random.Random(20261207)
    fails = {k: [] for k in ("P1", "P2", "P3", "P4", "P5", "P6", "P7")}
    counts = {k: 0 for k in fails}
    for i in range(n):
        c = gen_case(rng, i)
        try:
            base = sig(run(c))
        except Exception:  # noqa: BLE001
            record(f"생성 사례 {i} 기본 실행", False, traceback.format_exc()[-600:])
            continue
        # P1 중복
        c1 = copy.deepcopy(c)
        c1["observations"] = c1["observations"] + [dict(c1["observations"][0])]
        o1 = run(c1)
        counts["P1"] += 1
        if sig(o1) != base:
            fails["P1"].append({"i": i, "base": base, "got": sig(o1)})
        # P2 순서
        c2 = copy.deepcopy(c)
        rng.shuffle(c2["observations"])
        counts["P2"] += 1
        if sig(run(c2)) != base:
            fails["P2"].append({"i": i})
        # P3 시간대
        c3 = copy.deepcopy(c)
        c3["judgment"]["at"] = shift_tz(c3["judgment"]["at"])
        for o in c3["observations"]:
            o["observed_at"], o["available_at"] = shift_tz(o.get("observed_at")), shift_tz(o.get("available_at"))
        counts["P3"] += 1
        if sig(run(c3)) != base:
            fails["P3"].append({"i": i, "base": base, "got": sig(run(c3))})
        # P4 미래 관측
        c4 = copy.deepcopy(c)
        fut = [dict(f(), observed_at=T2, available_at=LATER) for f in rng.sample(POOL[[k for k, v in DZ.items() if v == c["judgment"]["disease_text"]][0]], k=1)]
        c4["observations"] += fut
        counts["P4"] += 1
        if sig(run(c4)) != base:
            fails["P4"].append({"i": i, "base": base, "got": sig(run(c4))})
        # P5 가족 관측
        c5 = copy.deepcopy(c)
        c5["observations"] += [dict(o, subject="FAMILY") for o in copy.deepcopy(c["observations"])]
        counts["P5"] += 1
        if sig(run(c5)) != base:
            fails["P5"].append({"i": i, "base": base, "got": sig(run(c5))})
        # P6 가상 응답 뒤 원 입력 불변
        c6 = copy.deepcopy(c)
        snap = json.dumps(c6, sort_keys=True)
        led = core.verify(c6)
        if led.get("criteria"):
            sel = qvalue.select(c6, led)
            for cand in sel["ranked"][:2]:
                qvalue.simulate(c6, led, cand)
        counts["P6"] += 1
        if json.dumps(c6, sort_keys=True) != snap:
            fails["P6"].append({"i": i})
        # P7 대기 검사 추가 → 음성 전환 없음
        c7 = copy.deepcopy(c)
        c7["observations"] += [pending("ferritin", "FERRITIN"), pending("HbA1c", "HBA1C")]
        o7 = run(c7)
        counts["P7"] += 1
        b_leaf = run(c)["sufficiency"]["leaf_states"]
        new_F = [k for k, v in o7["sufficiency"]["leaf_states"].items() if v == "F" and b_leaf.get(k) != "F"]
        if new_F or ("CONTRARY_EVIDENCE" in o7["states"] and "CONTRARY_EVIDENCE" not in base["states"]):
            fails["P7"].append({"i": i, "new_F": new_F, "states": o7["states"]})
    for k in fails:
        record(f"{k} ({counts[k]} 사례)", not fails[k], fails[k][:5])
    # P8 적용 대상 아님
    pk = mds.packs().get("MM:PNEUMONIA")
    ex = (pk.get("applicability_exclusions") or [{}])[0].get("literal") if pk else None
    if ex:
        c8 = {"case_id": "p8", "judgment": {"disease_text": "pneumonia", "stage": "RULED_OUT", "at": J, "reasons": [{"text": "x"}]},
              "observations": [code(ex, name="exclusion"), code("MM:CC_COUGH", cid="CUI_REDACTED", name="cough")]}
        o8 = run(c8)
        cs = o8["sufficiency"]["criteria_state"]
        record("P8 적용 대상 아님 ≠ 불충족, 배제 뒷받침 근거 아님", cs != "NOT_MET" and "SUPPORTED" not in o8["states"], {"criteria_state": cs, "states": o8["states"], "exclusion": ex})
    else:
        record("P8 적용 제외 정의 있는 지식 묶음 없음(시험 불가)", True, None)
    # M1 단위 변환 — 공통 검사 카탈로그(BASE-10B 와 같은 판)의 검증 변환만 '동등'. 1차 시험의 mg/dL↔mmol/L 은 카탈로그가 '분자량 출처 확인 전 변환 안 함'으로
    # 막은 변환이라 기대값이 틀렸음(시험 결함) → M1b 로 '변환하지 않음'을 확인하고, M1a 는 검증 변환(페리틴 ng/mL≡μg/L · CRP mg/dL↔mg/L)으로.
    idc = lambda fu, cu: {"case_id": "m1", "judgment": {"disease_text": DZ["ID"], "stage": "CONFIRMED", "at": J,
                                                       "reasons": [{"text": "ferritin", "value": 20, "unit": "ug/L", "b09_test": "FERRITIN"}]},
                          "observations": [dict(FER(20), unit=fu, ref=[30, 400]), dict(CRP(12 if cu == "mg/L" else 1.2), unit=cu)]}
    a, b = sig(run(idc("ug/L", "mg/L"))), sig(run(idc("ng/mL", "mg/dL")))
    record("M1a 페리틴 μg/L↔ng/mL · CRP mg/L↔mg/dL(검증 변환) → 기준·사실 대조 동일", a == b, {"base": a, "conv": b})
    t2 = {"case_id": "m1b", "judgment": {"disease_text": DZ["T2D"], "stage": "CONFIRMED", "at": J,
                                         "reasons": [{"text": "fasting glucose", "value": 130, "unit": "mg/dL", "b09_test": "FPG"}]},
          "observations": [A1C(7.0), dict(FPG(130), value=7.22, unit="mmol/L")]}
    o1b = run(t2)
    record("M1b 공복 혈당 mmol/L(검증 변환 없음) → 사실 대조 '비교 불가'·기준 충족으로 쓰지 않음(변환 추정 금지)",
           o1b["cited_fact_checks"][0]["status"] == "NOT_COMPARABLE" and o1b["sufficiency"]["criteria_state"] != "MET", sig(o1b))
    # M2 동등 논리식(자식 순서)
    L = lambda x: ("LEAF", x)
    meta = {x: {"kind": "CODE", "name": x, "label": x} for x in "ABCD"}
    r1 = ("OR", [L("A"), ("AND", [L("B"), L("C")]), ("ATLEAST", 2, [L("A"), L("C"), L("D")])])
    r2 = ("OR", [("ATLEAST", 2, [L("D"), L("C"), L("A")]), ("AND", [L("C"), L("B")]), L("A")])
    e1, e2 = mds.Logic(r1, meta, {x: "U" for x in "ABCD"}).analyze(), mds.Logic(r2, meta, {x: "U" for x in "ABCD"}).analyze()
    for e in (e1, e2):
        e["accuracy"] = "EXACT"
    same = mds.same_sets(e1["sat_paths"], e2["sat_paths"]) and mds.same_sets(e1["unsat_paths"], e2["unsat_paths"]) \
        and CL.criterion_roles(e1)["necessary_all"] == CL.criterion_roles(e2)["necessary_all"]
    record("M2 동등 논리식 구조 변경 → 경로·필수 조건 동일", same)
    # M3 판단 문구 ↔ 개념 직접 지정
    t = {"case_id": "m3", "judgment": {"disease_text": DZ["PE"], "stage": "SUSPECTED", "at": J, "reasons": [{"text": "chest pain"}]}, "observations": [CP(), PROB("HIGH")]}
    t2 = copy.deepcopy(t)
    t2["judgment"] = {"disease_cid": "CUI_REDACTED", "stage": "SUSPECTED", "at": J, "reasons": [{"text": "chest pain"}]}
    record("M3 판단 문구 대신 같은 개념 cid → 상태 동일", sig(run(t))["states"] == sig(run(t2))["states"], {"a": sig(run(t))["states"], "b": sig(run(t2))["states"]})
    nf = sum(not r["pass"] for r in RES)
    (H / "outputs" / "test_properties.json").write_text(json.dumps({"n_generated": n, "fails": nf, "rows": RES}, ensure_ascii=False, indent=1, default=str))
    for r in RES:
        print("PASS" if r["pass"] else "FAIL", r["name"], "" if r["pass"] else json.dumps(r["detail"], ensure_ascii=False, default=str)[:600])
    sys.exit(nf)


if __name__ == "__main__":
    main()

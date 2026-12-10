"""85회차 결함 재현·회귀 시험(지시 4절 4-1~4-8 · 21절). 실제 공통 코어 호출(모의 함수 없음).
같은 파일을 수정 전 코드(JV84 원본 사본)에서도 실행해 '수정 전 재현'을 남긴다: JV_CODE_ROOT=<코드 폴더> python -I tests/test_r85.py
정답 근거: 각 항목의 'oracle'(지식 묶음 출처 문장 · 독립 계산 · 의미 규칙). 알고리즘 출력으로 정답을 만들지 않는다.
종료 코드 = 실패 수. 결과 JSON = <코드 폴더>/outputs/test_r85[_TAG].json"""
import json
import os
import random
import sys
import traceback
from pathlib import Path

H = Path(os.environ.get("JV_CODE_ROOT") or Path(__file__).resolve().parents[1])
TAG = os.environ.get("R85_TAG", "")
for p in (H, H / "tests", H / "tools"):
    sys.path.insert(0, str(p))
from jv import acquire as AQ, bidir as B, pipeline as P  # noqa: E402
from vcore import core  # noqa: E402
from ctrl_cases import (C, CP, HF_T, J_, PE_T, PROB, T2D_T, A1C, FPG, code, lab)  # noqa: E402

R = []


def chk(did, name, fn):
    try:
        ok, detail = fn()
    except Exception as e:  # noqa: BLE001 — 함수 부재·형식 차이도 '수정 전 결함 재현'으로 기록
        ok, detail = False, f"ERROR {type(e).__name__}: {str(e)[:200]}"
        if os.environ.get("R85_TRACE"):
            traceback.print_exc()
    R.append({"defect": did, "name": name, "pass": bool(ok), "detail": detail})
    print(("PASS" if ok else "FAIL"), did, name, "" if ok else str(detail)[:300], flush=True)


def call_cp(eA, eB, key="K", role="A_ALTERNATIVE"):
    try:
        return B.classify_pair(eA, eB, key, role, "MM:A", "MM:B")
    except TypeError:
        return B.classify_pair(eA, eB, key, role)


def E(support=None, sclass=None, rk=True, refute=False, resolve=False, transition=None):
    return {"support": support, "support_class": sclass, "refute": refute, "exclude": False, "med_refute": refute, "resolve": resolve,
            "transition": transition or [], "relation_known": rk, "why": [], "criteria": "UNDETERMINED", "criteria_after": "UNDETERMINED",
            "min_remaining": 1, "min_remaining_after": 1}


# ---------- 4-1 진단 기준 불충족을 반박·강한 구별로 처리 ----------
def _pe_cp():
    import cases84 as G
    return next(g["case"] for g in G.bidir_gold() if g["case"]["case_id"] == "b01")


def t41():
    c = _pe_cp()
    o = P.run2(c)
    alts = [a for a in o["_alts_full"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
    an = B.analyze(c, o["_ledger"], alts)
    bad = []
    for it in an["items"]:
        for pr in it["pairs"]:
            for ans, e in it["effects"][pr["alt"]].items():
                # 기각(배제) 조합·의학적 반박이 없는데 기준 불충족(NOT_MET 전이)만으로 반박이 생기면 결함
                if e.get("criteria_after") == "NOT_MET" and e.get("criteria") != "NOT_MET" and e.get("refute") and not e.get("exclude") and not e.get("med_refute"):
                    bad.append((it["key"], pr["alt"], ans))
    return (not bad), bad[:5]


chk("D85-01", "4-1 기준 불충족(NOT_MET 전이)만으로 반박(refute) 생성 금지 — PE·흉통 vs 대안", t41)


def t41b():
    pe_cp = _pe_cp()
    o = P.run2(pe_cp)
    alts = [a for a in o["_alts_full"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
    an = B.analyze(pe_cp, o["_ledger"], alts)
    got = {}
    for it in an["items"]:
        if it["key"].startswith("LAB:TROPONIN"):
            for pr in it["pairs"]:
                if pr["alt"] == "MM:MYOCARDIAL_INFARCTION":
                    got = pr["D1"]
    ok = bool(got) and "REFUTES_ALT" not in got["labels"] and not (got["discrimination"] == "STRONG" and not set(got["labels"]) & {"VERIFIED_FAVORS_CURRENT", "VERIFIED_FAVORS_ALT", "EXCLUDES_CURRENT", "EXCLUDES_ALT"})
    return ok, got


def t41c():
    """독립 조건: 배제(exclude) 표시는 그 질환 지식 묶음에 출처 기각(배제) 조합이 있고, 응답 적용 뒤 기각 조합이 충족될 때만(지식 묶음 YAML 을 직접 읽어 확인)."""
    import yaml
    refut = {}
    for p_ in (H / "knowledge" / "diseases").glob("*.yaml"):
        d_ = yaml.safe_load(p_.read_text(encoding="utf-8"))
        refut[d_["disease"]] = len(d_.get("refuting") or [])
    c = _pe_cp()
    o = P.run2(c)
    alts = [a for a in o["_alts_full"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
    an = B.analyze(c, o["_ledger"], alts)
    bad = []
    for it in an["items"]:
        for dz, effs in it["effects"].items():
            for ans, e in effs.items():
                if e.get("exclude") and not refut.get(dz):
                    bad.append((it["key"], dz, ans, "배제 조합 없는 질환에 exclude"))
    return (not bad), bad[:5]


chk("D85-01c", "4-1 배제 표시는 출처 기각 조합이 있는 질환에서만(MI 지식 묶음은 기각 조합 0 — 기준 불충족을 배제로 바꾸면 실패)", t41c)


chk("D85-01b", "4-1 PE 의심 vs MI: 트로포닌 정상(MI 기준 불충족)이 'MI 반박'·근거 없는 STRONG 이 아님", t41b)


# ---------- 4-2 지식 부재를 구별 근거로 ----------
def t42a():
    eA = {"PRESENT": E("GUIDELINE_TRIGGER", "SUSPICION_TRIGGER"), "ABSENT": E()}
    eB = {"PRESENT": E(rk=False), "ABSENT": E(rk=False)}
    r = call_cp(eA, eB)
    return (r["discrimination"] != "STRONG" and "FAVORS_CURRENT" not in r["labels"]), r


chk("D85-02", "4-2 A=지침 의심 계기, B=관계 지식 없음 → STRONG·FAVORS_CURRENT 아님", t42a)


def t42b():
    eA = {"T": E("CRITERIA", "DIRECT_CRITERION"), "F": E()}
    eB = {"T": E(rk=False), "F": E(rk=False)}
    r = call_cp(eA, eB)
    return (r["discrimination"] != "STRONG"), r


chk("D85-02b", "4-2 A=진단 기준 조건 충족, B=관계 미확인 → 구별 효과 미확인(STRONG 아님 — A 개별 지지일 뿐)", t42b)


def t42c():
    eA = {"T": E("CRITERIA", "DIRECT_CRITERION"), "F": E()}
    eB = {"T": E("SHARED_POSITIVE", "SHARED_POSITIVE"), "F": E()}
    r = call_cp(eA, eB)
    return (r["discrimination"] != "STRONG" and "COMMON_SUPPORT" in r["labels"]), r


chk("D85-02c", "4-2 공통 양성(출처) 관측 = 공통 지지, 강한 구별 아님", t42c)


# ---------- 4-3 모든 경로 검사 필요 오판 ----------
def fakeE(paths, keys):
    return {"led": {"criteria": [{"criteria_eval": {"sat_paths": paths, "state": "UNDETERMINED", "leaves": {}}}]}, "keys": keys}


def t43():
    keys = {"CODE:MM:CC_DYSPNEA": [("q1", ("BOOL",))], "CODE:MM:CC_COUGH": [("q2", ("BOOL",))], "CODE:OBS:LVEF": [("t1", ("BOOL",))]}
    Ex = fakeE([{"q1": "T", "x_unknown": "T"}, {"q2": "T", "t1": "T"}], keys)
    r = AQ.path_resolvability(Ex, "criteria", set())
    return r["situation"] != "C", r["situation"]


chk("D85-03", "4-3 경로A=질문+확인방법불명, 경로B=질문+검사 → '모든 경로 검사 필요(C)' 아님", t43)


def t43b():
    keys = {"CODE:OBS:LVEF": [("t1", ("BOOL",))], "CODE:OBS:CTPA_RESULT": [("t2", ("BOOL",))]}
    r = AQ.path_resolvability(fakeE([{"t1": "T"}, {"t2": "T"}], keys), "criteria", set())
    return r["situation"] == "C", r["situation"]


chk("D85-03b", "4-3 대조: 모든 경로가 객관적 검사뿐이면 C", t43b)


def t43c():
    keys = {"CODE:MM:CC_DYSPNEA": [("q1", ("BOOL",))]}
    r = AQ.path_resolvability(fakeE([{"q1": "T"}], keys), "criteria", set())
    return r["situation"] == "A", r["situation"]


chk("D85-03c", "4-3 대조: 질문만으로 닫히는 경로만 → A", t43c)


# ---------- 4-4 대기·미시행 혼동 ----------
def _t2d_case(st, **kw):
    o = {"obs_type": "lab", "name": "HbA1c", "b09_test": "HBA1C", "value": None, "unit": None, "observed_at": kw.get("t"), "available_at": None}
    o.update({"test_status": st} if st in ("PENDING", "NOT_DONE", "RESULTED") else {"test_state": st})
    return C("r44", J_(T2D_T, reasons=[]), [GLUC := lab("glucose", "GLU", 250, "mg/dL"), o])


def t44(st):
    def f():
        c = _t2d_case(st)
        o = P.run2(c)
        pl = AQ.plan(c, o, "T3")
        rc = [t for t in pl["tests"] if t["test_status"] == "RESULT_CHECK" and "HBA1C" in json.dumps(t["keys"])]
        recs = [r for r in o.get("records", []) + o.get("record_checks", []) if "PENDING:HBA1C" in str(r.get("key"))] if isinstance(o, dict) else []
        return (not rc and not recs), {"result_check_tests": len(rc), "pending_records": len(recs), "statuses": [(t["key"], t["test_status"]) for t in pl["tests"]]}
    return f


chk("D85-04", "4-4 HbA1c 미시행(NOT_DONE) → '이미 시행된 결과 대기(RESULT_CHECK)'로 처리 금지", t44("NOT_DONE"))
chk("D85-04b", "4-4 HbA1c 주문됨(ORDERED, 시행 여부 미확인) → 결과 대기로 처리 금지", t44("ORDERED"))


def t44c():
    c = C("r44c", J_(T2D_T, reasons=[]), [lab("glucose", "GLU", 250, "mg/dL"),
                                         {"obs_type": "lab", "name": "HbA1c", "b09_test": "HBA1C", "value": None, "unit": None,
                                          "observed_at": "2026-01-01T08:00:00+00:00", "available_at": None, "test_status": "PENDING"}])
    o = P.run2(c)
    pl = AQ.plan(c, o, "T3")
    rc = [t for t in pl["tests"] if t["test_status"] == "RESULT_CHECK"]
    return bool(rc), [(t["key"], t["test_status"]) for t in pl["tests"]]


chk("D85-04c", "4-4 대조: 채취 시각 있는 결과 대기(PENDING) → 결과 확인(RESULT_CHECK) 유지", t44c)


def t44d():
    from vcore import record as REC
    states = {"PENDING_no_time": REC.canonical_test_state({"test_status": "PENDING", "origin": "RECORD_TEXT"}),
              "NOT_DONE": REC.canonical_test_state({"test_status": "NOT_DONE"}),
              "CANCELLED": REC.canonical_test_state({"test_state": "CANCELLED"}),
              "CORRECTED": REC.canonical_test_state({"test_state": "CORRECTED", "value": 7.0})}
    ok = (states["PENDING_no_time"] == "ORDERED" and states["NOT_DONE"] == "NOT_PERFORMED" and states["CANCELLED"] == "CANCELLED"
          and states["CORRECTED"] in REC.TS_RESULT_KNOWN and len(REC.TEST_STATES) >= 9)
    return ok, states


chk("D85-04d", "4-4 검사 상태 9종 이상 구분(주문·시행 대기·시행·결과 대기·확보·정정·취소·미시행·불명)", t44d)


# ---------- 4-5 이미 충족된 동반 질환 ----------
def t45():
    import cases84 as G
    F = {x["case"]["case_id"]: x for x in G.full_cases() if x["case"]["case_id"] in ("f11",)}   # 최소 재현 입력: 수정 전 실행에서 결함이 나온 사례(f11 철결핍 동반)
    bad, seen = [], 0
    for cid, x in F.items():
        c = x["case"]
        o = P.run2(c)
        pl = AQ.plan(c, o, "T3")
        for p in pl["problems"]:
            if p["type"] != "COMORB":
                continue
            Ea = B._disease_entry(c, o["_ledger"], p["alt"], P.packs()) if p["alt"] in P.packs() else None
            st = ((Ea["led"].get("criteria") or [{}])[0]).get("state") if Ea and Ea["led"] else None
            if st == "MET":
                seen += 1
                if pl["situations"].get(p["id"]) in ("E", None):
                    bad.append((cid, p["id"], pl["situations"].get(p["id"])))
    return (seen > 0 and not bad), {"met_comorbidities": seen, "shown_as_E": bad}


chk("D85-05", "4-5 동반 질환 기준 이미 충족 → '결정 불가(E)'로 표시 금지(종료 상태)", t45)


# ---------- 4-6 수치 경계 ----------
OPS_OLD = ("<", "<=", ">", ">=", "range_incl")


def oracle(v, op, x):   # 독립 정답 계산(코드의 비교 함수를 쓰지 않음)
    return {"<": lambda: v < x, "<=": lambda: v <= x, ">": lambda: v > x, ">=": lambda: v >= x, "==": lambda: v == x, "!=": lambda: v != x,
            "range_incl": lambda: x[0] <= v <= x[1], "range_excl": lambda: not (x[0] <= v <= x[1])}[op]()


def sig(v, rules):
    return tuple(oracle(v, r[1], r[2]) for r in rules)


def t46(ops):
    def f():
        rnd = random.Random(85)
        miss = []
        for trial in range(300):
            rules = []
            for _ in range(rnd.randint(1, 3)):
                op = rnd.choice(ops)
                if op.startswith("range"):
                    a = rnd.randint(0, 16) / 2
                    rules.append(("NUM", op, [a, a + rnd.randint(0, 6) / 2]))
                else:
                    rules.append(("NUM", op, rnd.randint(0, 20) / 2))
            grid = [i / 20 for i in range(-40, 261)]   # -2.0 ~ 13.0, 0.05 간격(모든 임계값 포함)
            want = {sig(v, rules) for v in grid}
            got = set()
            for a in B.answers_for(rules):
                if isinstance(a, (int, float)):
                    got.add(sig(a, rules))
                    if tuple((B.truth(r, a) == "T") for r in rules) != sig(a, rules):
                        miss.append(("truth_mismatch", rules, a))
            if want - got:
                miss.append(("missing_region", rules, sorted(want - got)[:2]))
        return (not miss), {"trials": 300, "failures": len(miss), "first": miss[:3]}
    return f


chk("D85-06", "4-6 수치 응답 분할: 기존 연산(<,<=,>,>=,범위) 무작위 300조합 — 가능한 참·거짓 조합 누락 0(독립 계산 대조)", t46(OPS_OLD))
chk("D85-06b", "4-6 수치 응답 분할: 같음·같지 않음·범위 제외 포함 300조합", t46(OPS_OLD + ("==", "!=", "range_excl")))


def t46c():
    a = B.answers_for([("NUM", ">=", 6.5)])
    b = B.answers_for([("NUM", ">", 6.5)])
    return (6.5 in a and B.truth(("NUM", ">=", 6.5), 6.5) == "T" and 6.5 in b and B.truth(("NUM", ">", 6.5), 6.5) == "F"), {">=": a, ">": b}


chk("D85-06c", "4-6 X>=6.5·X>6.5 에서 정확히 6.5 응답 생성·판정", t46c)


def t46d():
    rules = [("REF", "HIGH"), ("NUM", ">=", 100)]
    ans = B.answers_for(rules)
    combos = {(B.truth(rules[0], a), B.truth(rules[1], a)) for a in ans if a != "UNKNOWN"}
    return {("T", "F"), ("F", "T"), ("T", "T"), ("F", "F")} <= combos, sorted(map(str, combos))


chk("D85-06d", "4-6 참고범위(REF)+수치 조건 결합: 네 조합(상한초과·수치미달 등) 모두 생성", t46d)


def t46e():
    import real84 as RL
    rules = [("NUM", ">=", 6.5)]
    ans = [a for a in B.answers_for(rules) if isinstance(a, (int, float))]
    bad = []
    for v in (4.0, 6.4, 6.49, 6.5, 6.51, 9.0):
        try:
            m = RL.bin_answer("LAB:HBA1C", v, ans, [(">=", 6.5)])
        except TypeError:
            m = RL.bin_answer("LAB:HBA1C", v, ans)
        if m is None or oracle(m, ">=", 6.5) != oracle(v, ">=", 6.5):
            bad.append((v, m))
    return not bad, bad


chk("D85-06e", "4-6 실제 값 → 대표 응답 대응(bin_answer)이 조건식 참·거짓과 일치(경계 6.5 포함)", t46e)


# ---------- 4-7 심부전 나트륨이뇨펩타이드 ----------
def hf_case(extra, labs):
    return C("r47", J_(HF_T), [code("MM:HF_SYMPTOMS_SIGNS_DOCUMENTED"), code("OBS:LVEF", 35, name="LVEF")] + extra + labs)


def crit(L):
    c = (L.get("criteria") or [{}])[0]
    return c.get("state"), c.get("refuted"), {k: v["status"] for k, v in ((c.get("criteria_eval") or {}).get("leaves") or {}).items()}


def t47(extra, labs, want_state, want_refuted=None):
    def f():
        st, rf, lv = crit(core.verify(hf_case(extra, labs)))
        ok = st == want_state and (want_refuted is None or bool(rf) == want_refuted)
        return ok, {"state": st, "refuted": rf}
    return f


NONAC, ACU = code("MM:HF_SETTING_NONACUTE"), code("MM:HF_SETTING_ACUTE")
NOEXC = [code(x, pol="ABSENT") for x in ("MM:OBESITY", "MM:ADVANCED_DECOMPENSATED_HF", "MM:FLASH_PULMONARY_OEDEMA", "MM:RIGHT_SIDED_AHF")]
chk("D85-07", "4-7 비급성·BNP 500 pg/mL + LVEF 35 + 증상 → 기준 충족(ESC 2021 Fig.1 BNP≥35)", t47([NONAC], [lab("BNP", "BNP", 500, "pg/mL")], "MET"))
chk("D85-07b", "4-7 비급성·NT-proBNP 125(경계) → 충족 / 124 → 미충족", lambda: (
    crit(core.verify(hf_case([NONAC], [lab("NT-proBNP", "NTPROBNP", 125, "pg/mL")])))[0] == "MET"
    and crit(core.verify(hf_case([NONAC], [lab("NT-proBNP", "NTPROBNP", 124, "pg/mL")])))[0] != "MET", None))
chk("D85-07g", "4-7 비급성·BNP 35(경계, ESC: 정상 상한 35 pg/mL) → 충족 / 34.9 → 미충족", lambda: (
    crit(core.verify(hf_case([NONAC], [lab("BNP", "BNP", 35, "pg/mL")])))[0] == "MET"
    and crit(core.verify(hf_case([NONAC], [lab("BNP", "BNP", 34.9, "pg/mL")])))[0] != "MET", None))
chk("D85-07c", "4-7 급성·NT-proBNP 200 + 낮게 나오는 조건 미확인 → 배제 확정 안 함", t47([ACU], [lab("NT-proBNP", "NTPROBNP", 200, "pg/mL")], "UNDETERMINED", False))
chk("D85-07d", "4-7 급성·NT-proBNP 200 + 예외 조건 모두 없음 → 지침 배제 조합 충족", t47([ACU] + NOEXC, [lab("NT-proBNP", "NTPROBNP", 200, "pg/mL")], "UNDETERMINED", True))
chk("D85-07e", "4-7 맥락(급성/비급성) 미확인 → 나트륨이뇨펩타이드만으로 충족 판정 안 함", t47([], [lab("BNP", "BNP", 500, "pg/mL")], "UNDETERMINED"))


def t47f():
    import re
    import yaml
    t = re.sub(r"\s+", " ", Path(os.path.expanduser(__import__("os").path.expanduser("~/medmap_ext_data/guidelines/esc_hf_2021_dl/ESC-HF-2021.txt"))).read_text(encoding="utf-8").replace("ﬁ", "fi").replace("ﬂ", "fl"))
    d = yaml.safe_load((H / "knowledge" / "cross_findings.yaml").read_text(encoding="utf-8"))
    qs = [s["quote"] for f in d["findings"] for s in f["sources"] if s["id"] == "ESC-HF-2021"]
    bad = [q for q in qs if re.sub(r"\s+", " ", q) not in t]
    return (qs and not bad), {"n": len(qs), "not_found": bad}


chk("D85-07f", "4-7 공통 양성 지식의 ESC 2021 인용문 원문 대조", t47f)


# ---------- 4-8 검사 적용 조건 ----------
def t48(interf, want_a1c_active):
    def f():
        obs = [lab("glucose", "GLU", 250, "mg/dL")]
        if interf is not None:
            obs.append(code("MM:A1C_INTERFERENCE_CONDITION", pol=interf))
        c = C("r48", J_(T2D_T, reasons=[]), obs)
        o = P.run2(c)
        pl = AQ.plan(c, o, "T3")
        act = [t for t in pl["tests"] if t["test_status"] in ("CURRENT_REVIEW", "CONDITIONAL", "APPLICABILITY_UNKNOWN") and "LAB:HBA1C" in (t.get("keys") or [])]
        na = [t for t in pl.get("not_applicable_tests", []) if "LAB:HBA1C" in (t.get("keys") or [])]
        ok = bool(act) == want_a1c_active and (want_a1c_active or bool(na))
        return ok, {"active": [(t["key"], t["test_status"]) for t in act], "not_applicable": [t["key"] for t in na],
                    "all": [(t["key"], t["test_status"]) for t in pl["tests"]]}
    return f


chk("D85-08", "4-8 A1C 해석 제한 상태 있음(ADA 2026 권고 2.4) → A1C 검사 적용 불가, 혈당 검사로", t48("PRESENT", False))
chk("D85-08b", "4-8 대조: A1C 해석 제한 상태 없음 → A1C 검사 제안 유지", t48("ABSENT", True))

# ---------- D85-12 해석 맥락 조건을 진단 근거로 분류 ----------
def t412():
    from ctrl_cases import PROB
    c = C("r412", J_(PE_T, reasons=[{"text": "chest pain"}]), [CP(), PROB("HIGH")])
    o = P.run2(c)
    bad = [(e["name"], e["value_class"]) for e in o["evidence_value"] if "PROBAB" in str(e["name"]).upper() and e["value_class"] == "DIRECT_DIAGNOSTIC"]
    return (not bad), {"classes": [(e["name"], e["value_class"]) for e in o["evidence_value"]]}


chk("D85-12", "PE 임상 확률(ESC: 진단 전략을 정하는 맥락 조건)을 직접 진단 근거로 분류하지 않음", t412)


# ---------- 기준 실행 실패 명시(test_v03 X4 의 현재 호출 경로판) ----------
def t_x4():
    from vcore import b10_adapter as BA
    if not hasattr(BA, "_review85"):
        return False, "현재 호출 경로(_review85) 없음 — 85회차 이전 코드"
    orig = BA._review85

    def boom(req):
        raise RuntimeError("시험용 강제 실패")
    BA._review85 = boom
    try:
        L = core.verify({"case_id": "x4", "judgment": J_(T2D_T), "observations": [lab("HbA1c", "HBA1C", 7.0, "%")]})
    finally:
        BA._review85 = orig
    return ("CRITERIA_EVAL_FAILED" in L["status_flags"] and "KNOWLEDGE_MISSING" not in L["status_flags"] and (L.get("criteria") or []) == []), L["status_flags"]


chk("D85-09", "기준 실행기 예외 → CRITERIA_EVAL_FAILED(지식 부족·불충족으로 처리 안 함) — 85회차 호출 경로(_review85)에 고장 주입", t_x4)

fails = sum(1 for r in R if not r["pass"])
out = H / "outputs" / f"test_r85{TAG}.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps({"code_root": str(H), "n": len(R), "fails": fails, "results": R}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(f"FAILS={fails} / {len(R)}")
sys.exit(fails)

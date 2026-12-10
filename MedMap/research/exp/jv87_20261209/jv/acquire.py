"""84회차 핵심 알고리즘 B — 질문·검사를 하나의 불확실성 해결 과정으로 선택(JV84).

입력: run2 출력(공통 근거 장부·상태·대안) + bidir.analyze(양방향 효과). 확률·비용 가중치 없음 — 출처 있는 규칙·논리 경로·지배 관계만.
검증 문제(problem): CITE(인용 사실 미확인·상충) · CURRENT(현재 판단 단계 근거 부족) · NEXT_STAGE(의심은 뒷받침, 확정 경로 미완 — 현재 필수 아님) ·
  CONFLICT(상충 관측) · DISC:<대안>(혼동 가능 질환 구별) · COMORB:<대안>(동반 질환 독립 검토) · SAFETY(안전·긴급) · KNOWLEDGE(지식 부족)
확인 방법: Q1 환자 질문 · Q2 기존 기록 · Q3 이미 시행한 검사 결과 · Q4 대기 중 결과 · Q5 새 검사 · Q6 추가 의료 지식 · Q7 의료진 직접 평가
해결 가능성(문제별, 지시 9절 A–F): 진단 기준(또는 배제 단계면 기각 조합)의 '충족 경로' 각각을 확인 방법으로 분류해
  A 질문·기록·의료진 평가만으로 닫히는 경로만 있음 · B 질문만으로 닫히는 경로와 검사가 필요한 경로가 둘 다 있음(응답에 따라 검사 필요성 달라짐) ·
  C 모든 경로에 검사 필요 · D 필요한 조건이 대기 중 결과 · E 지식·적용 조건 부족으로 결정 불가 · F 안전 조건 — 질문보다 의료진 검토 우선
정책(비교용): T0 기존 run2 질문·검사 동시 출력 · T1 질문·기록 먼저(긴급 예외), 검사는 질문 뒤 · T2 경로 기반(현재 판단 문제만) · T3 T2 + 양방향 구별(대안·동반 문제)
검사 상태: CURRENT_REVIEW(현재 추가 검사 검토 필요) · CONDITIONAL(질문 응답에 따라) · RESULT_CHECK(기존·대기 결과 확인) · NOT_SUPPORTED_NOW(현재 검사 필요 근거 부족) ·
  APPLICABILITY_UNKNOWN(적용 조건 미확인) · NOT_APPLICABLE(적용 조건 불충족 — 제안 안 함) · UNJUDGEABLE(지식으로 판단 불가). 시행 결정은 의료진.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from vcore import core, mds

from . import bidir as B

H = Path(__file__).resolve().parents[1]
NON_TEST = ("PATIENT_QUESTION", "RECORD_REVIEW", "CLINICIAN_ASSESSMENT")
QCODE = {"PATIENT_QUESTION": "Q1", "RECORD_REVIEW": "Q2", "EXISTING_RESULT": "Q3", "RESULT_CHECK": "Q4", "TEST": "Q5", "KNOWLEDGE": "Q6", "CLINICIAN_ASSESSMENT": "Q7"}


@lru_cache(maxsize=1)
def methods():
    return yaml.safe_load((H / "knowledge" / "acquisition_methods.yaml").read_text(encoding="utf-8"))


def method_of(key):
    M = methods()
    if key.startswith("CODE:"):
        m = (M.get("codes") or {}).get(key[5:])
        if m:
            return m
        return {"method": "UNKNOWN_METHOD"}
    for pre, m in (M.get("defaults") or {}).items():
        if key.startswith(pre):
            return m
    return {"method": "UNKNOWN_METHOD"}


def _leaf_to_key(E):
    return {leaf: key for key, lst in E["keys"].items() for leaf, _r in lst}


def _paths(L, which):
    c = (L.get("criteria") or [{}])[0]
    ev = c.get(f"{which}_eval") or {}
    return ev.get("sat_paths") or [], ev.get("state"), ev.get("leaves") or {}


PATH_CLASSES = ("ALREADY_MET", "QUESTION_OR_RECORD", "RESULT_CHECK", "ORDER_CHECK", "TEST_REQUIRED", "METHOD_UNKNOWN", "IMPOSSIBLE")


def classify_path(methods):
    """85회차(4-3): 충족 경로 1개의 확인 방법 목록 → 경로 분류(우선순위: 불가 → 검사 필수 → 방법 불명 → 결과 확인 → 주문 확인 → 질문·기록).
    TEST_REQUIRED = 경로의 어떤 조건이 객관적 검사로만 확인됨(증명된 경우). METHOD_UNKNOWN 은 검사 필수로 취급하지 않는다(규칙 P)."""
    if not methods:
        return "ALREADY_MET"
    if "IMPOSSIBLE" in methods:
        return "IMPOSSIBLE"
    if "TEST" in methods:
        return "TEST_REQUIRED"
    if "UNKNOWN_METHOD" in methods:
        return "METHOD_UNKNOWN"
    if "RESULT_CHECK" in methods:
        return "RESULT_CHECK"
    if "ORDER_CHECK" in methods:
        return "ORDER_CHECK"
    return "QUESTION_OR_RECORD"


def path_resolvability(E, which, pending_keys, ordered_keys=frozenset()):
    """충족 경로(criteria) 또는 기각 경로(refuting)별 확인 방법 → 상황 A·B·C·D·E(+ 경로 분류 집계).
    85회차 수정(4-3): '모든 경로에 검사 필요'(C)는 모든 유효 경로가 TEST_REQUIRED 로 증명될 때만. 방법 불명 경로가 있으면 불확실성 유지(E 계열).
    상황: RESOLVED 이미 충족 · A 질문·기록만으로 닫히는 경로만 · B 질문 경로와 검사 경로 공존 · B_UNKNOWN 질문 경로와 방법 불명 경로 공존(검사 필요 미증명) ·
          C 모든 경로 검사 필수 · C_UNKNOWN 검사 경로와 방법 불명 경로(검사 필수 미증명) · D 결과 대기 확인 먼저 · D_ORDER 주문 검사 시행 여부 확인 먼저 · E 결정 불가."""
    if not E or not E["led"]:
        return {"situation": "E", "why": "출처 있는 진단 기준 지식 없음", "paths": [], "path_classes": {}}
    sat, state, leaves = _paths(E["led"], which)
    if state == "MET":
        return {"situation": "RESOLVED", "why": f"{which} 이미 충족(기준 충족 ≠ 임상 확정 — 의료진 검토)", "paths": [], "path_classes": {"ALREADY_MET": 1}}
    if not sat:
        return {"situation": "E", "why": f"{which} 충족 가능한 경로 없음(불충족 확정 또는 정의 없음)", "paths": [], "path_classes": {"IMPOSSIBLE": 1}}
    l2k = _leaf_to_key(E)
    rows = []
    for p in sat:
        need = [lf for lf, v in p.items()]
        meths = []
        for lf in need:
            k = l2k.get(lf)
            if k is None:
                meths.append("UNKNOWN_METHOD")
            elif k in pending_keys:
                meths.append("RESULT_CHECK")
            elif k in ordered_keys:
                meths.append("ORDER_CHECK")
            else:
                meths.append(method_of(k).get("method", "UNKNOWN_METHOD"))
        cls = classify_path(meths)
        rows.append({"path": p, "keys": [l2k.get(lf) for lf in need], "methods": meths, "class": cls,
                     "question_only": cls == "QUESTION_OR_RECORD", "needs_test": cls == "TEST_REQUIRED",
                     "pending": cls == "RESULT_CHECK", "unknown": cls == "METHOD_UNKNOWN"})
    C = {}
    for r in rows:
        C[r["class"]] = C.get(r["class"], 0) + 1
    q, t, u, pnd, odr = (C.get(x, 0) for x in ("QUESTION_OR_RECORD", "TEST_REQUIRED", "METHOD_UNKNOWN", "RESULT_CHECK", "ORDER_CHECK"))
    if pnd:
        sit, why = "D", "필요 조건 중 이미 시행된 검사의 결과 대기 — 결과 확인 먼저"
    elif odr:
        sit, why = "D_ORDER", "필요 조건 중 주문된 검사(시행 여부 미확인) — 시행 여부·결과 확인 먼저(새 검사 아님)"
    elif q and not t and not u:
        sit, why = "A", "질문·기록·의료진 평가만으로 닫히는 경로만 있음"
    elif q and t:
        sit, why = "B", "질문만으로 닫히는 경로와 검사가 필요한 경로가 모두 있음 — 응답에 따라 검사 필요성 달라짐"
    elif q and u:
        sit, why = "B_UNKNOWN", "질문으로 닫히는 경로와 확인 방법 불명 경로 — 검사 필요 미증명"
    elif t and not u:
        sit, why = "C", "모든 유효 충족 경로에 객관적 검사 조건이 있음(증명됨) — 질문 응답과 무관하게 검사 필요"
    elif t and u:
        sit, why = "C_UNKNOWN", "검사 경로와 확인 방법 불명 경로 — 모든 경로 검사 필수는 미증명(불확실성 유지)"
    else:
        sit, why = "E", "경로 조건의 확인 방법 미정의"
    return {"situation": sit, "why": why, "paths": rows, "path_classes": C}


def problems_of(o, A):
    """run2 출력 → 검증 문제 목록."""
    S = set(o["states"])
    st = o["judgment"]["stage"]
    probs = []
    led = o["_ledger"]
    for i, c in enumerate(o["cited_fact_checks"]):
        if c["status"] != "MATCH":
            lc = led["B_cited_reason_check"][i] if i < len(led["B_cited_reason_check"]) else {}
            pend = any(x.get("test_status") in ("PENDING", "NOT_DONE") for x in (lc.get("time_unknown") or []) + (lc.get("matched_observations") or []))
            probs.append({"id": f"CITE:{c['raw']}", "type": "CITE", "pending": pend,
                          "why": f"인용 사실 {c['status']} — " + ("인용 검사 결과 대기(음성 아님)" if pend else c["why"])})
    if "SUPPORTED" not in S and not ({"HOLD", "KNOWLEDGE_MISSING"} & S and not o["sufficiency"]["criteria_state"]):
        probs.append({"id": "CURRENT", "type": "CURRENT", "why": f"현재 판단 단계({st}) 근거 부족: {sorted(S)}"})
    elif "SUPPORTED" in S and st in ("SUSPECTED", "WORKING", "UNSPECIFIED") and o["sufficiency"]["criteria_state"] == "UNDETERMINED":
        probs.append({"id": "NEXT_STAGE", "type": "NEXT_STAGE", "why": "의심은 뒷받침됨 — 확정 경로 미완(현재 단계에 필수 아님)"})
    if "CONTRARY_EVIDENCE" in S:
        probs.append({"id": "CONFLICT", "type": "CONFLICT", "why": "판단과 상충하는 관측·기각 조합"})
    if o.get("urgent"):
        probs.append({"id": "SAFETY", "type": "SAFETY", "why": "; ".join(u["label"] for u in o["urgent"])})
    if {"KNOWLEDGE_MISSING"} & S or (("HOLD" in S) and not o["sufficiency"]["criteria_state"]):
        probs.append({"id": "KNOWLEDGE", "type": "KNOWLEDGE", "why": "적용 가능한 의료 지식 부족 — 판단 보류"})
    for a in o["alternatives"] + o["comorbidity"]:
        if a["role"] == "A_ALTERNATIVE":
            probs.append({"id": f"DISC:{a['disease']}", "type": "DISC", "alt": a["disease"], "why": f"혼동 가능: {a.get('label')} 공유 {a.get('shared')}"})
        elif a["role"] == "B_COMORBIDITY_REVIEW":
            probs.append({"id": f"COMORB:{a['disease']}", "type": "COMORB", "alt": a["disease"], "why": f"동반 검토: {a.get('label')} 특이 근거 {a.get('candidate_specific_evidence')}"})
    return probs


def _info_items(case, o, an, A):
    """bidir 키 + 대기 검사 + 인용 기록 확인 → 확인 정보 목록(문제 연결 전)."""
    items = []
    for it in an.get("items") or []:
        m = method_of(it["key"])
        meth = "RESULT_CHECK" if it["status"] == "PENDING" else ("ORDER_CHECK" if it["status"] == "ORDERED_UNVERIFIED" else m.get("method", "UNKNOWN_METHOD"))
        items.append({"key": it["key"], "method": meth, "alt_method": m.get("alt_method"), "test_kind": m.get("test_kind"),
                      "urgent_if_present": bool(m.get("urgent_if_present")), "answers": it["answers"], "pairs": it["pairs"],
                      "effects": it["effects"], "resolves_current": it["resolves_current"], "from": it["from"], "status": it["status"]})
    return items


def plan(case, o, policy="T3", an=None):
    """한 사례의 확인 계획. 반환: problems · questions(확인 항목: Q1·Q2·Q4·Q7) · tests(Q3·Q4·Q5 상태 포함) · resolvability."""
    from .pipeline import packs
    led = o["_ledger"]
    if policy == "T0":
        return {"policy": "T0", "questions": [dict(q, method_q=QCODE.get("PATIENT_QUESTION")) for q in o["questions"]] + o.get("distinguishing_questions", []),
                "tests": [dict(t, test_status="CURRENT_REVIEW") for t in o["tests"]] + [dict(t, test_status="CURRENT_REVIEW") for t in o.get("distinguishing_tests", [])],
                "problems": []}
    alts = [a for a in o["alternatives"] + o["comorbidity"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
    if an is None:
        alts_full = [a for a in o.get("_alts_full") or [] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
        an = B.analyze(case, led, alts_full if policy != "T2" else []) if ((led.get("criteria") or [{}])[0]).get("disease") else {"items": []}
    probs = problems_of(o, None)
    if policy == "T2":
        probs = [p for p in probs if p["type"] not in ("DISC", "COMORB")]
    P = packs()
    cur_dz = ((led.get("criteria") or [{}])[0]).get("disease")
    E_cur = B._disease_entry(case, led, cur_dz, P) if cur_dz in P else None
    pending_keys = {it["key"] for it in an.get("items") or [] if it["status"] == "PENDING"}
    ordered_keys = {it["key"] for it in an.get("items") or [] if it["status"] == "ORDERED_UNVERIFIED"}
    stage = o["judgment"]["stage"]
    which = "refuting" if stage in ("RULED_OUT", "WITHDRAWN") else "criteria"
    res_cur = path_resolvability(E_cur, which, pending_keys, ordered_keys) if E_cur else {"situation": "E", "why": "현재 판단 질환의 출처 기준 없음", "paths": []}
    pids = {p["id"] for p in probs}
    safety = "SAFETY" in pids
    items = _info_items(case, o, an, None)
    cur_keys = set(E_cur["keys"]) if E_cur else set()
    sit_by_problem = {}
    for p in probs:
        if p["type"] in ("CURRENT", "NEXT_STAGE"):
            sit_by_problem[p["id"]] = res_cur["situation"]
        elif p["type"] == "SAFETY":
            sit_by_problem[p["id"]] = "F"
        elif p["type"] == "KNOWLEDGE":
            sit_by_problem[p["id"]] = "E"
        elif p["type"] in ("CITE", "CONFLICT"):
            sit_by_problem[p["id"]] = "A"
    # 문제 ↔ 확인 정보 연결
    for it in items:
        addr = []
        if it["key"] in cur_keys:
            for p in probs:
                if p["type"] in ("CURRENT", "NEXT_STAGE") and (it["resolves_current"] or any(it["key"] in r["keys"] for r in res_cur["paths"])):
                    addr.append(p["id"])
                if p["type"] == "CONFLICT" and it["resolves_current"]:
                    addr.append(p["id"])
        for pr in it["pairs"]:
            pid_d, pid_c = f"DISC:{pr['alt']}", f"COMORB:{pr['alt']}"
            d = pr["D3"] if policy == "T3" else pr["D1"]
            if pid_d in pids and (d.get("discriminates") or "GUIDELINE_DIFFERENTIAL_TOOL" in d["labels"]):   # 85회차: 실제 구별 가치(출처 구별·배제·반박)만 — 개별 지지·관계 미확인은 구별 문제를 다루지 않음
                addr.append(pid_d)
            if pid_c in pids and set(d["labels"]) & {"ALT_INDEPENDENT_SUPPORT", "VERIFIED_FAVORS_ALT", "EXCLUDES_ALT", "COEXISTENCE_REVIEW"}:
                addr.append(pid_c)   # 동반 질환: 그 질환의 독립 근거(공통 소견 제외, 규칙 J)
        it["addresses"] = sorted(set(addr))
    # 구별 문제의 해결 가능성(구별 항목 중 질문으로 되는 것이 있는가)
    # 구별 문제: '해결'(한쪽 기준 경로 소멸·기각·충족)을 만드는 확인 정보의 방법으로 판정 — 지지만 바꾸는 질문은 구별을 '해결'하지 못함
    def decisive(it, alt):
        for pr in it["pairs"]:
            if pr["alt"] == alt and set(pr["D1"]["labels"]) & {"EXCLUDES_CURRENT", "EXCLUDES_ALT", "VERIFIED_FAVORS_CURRENT", "VERIFIED_FAVORS_ALT"}:
                return True
        e = (it["effects"].get(alt) or {})
        return any(v.get("criteria_after") == "MET" and v.get("criteria") != "MET" for v in e.values())
    alt_state = {}
    for a in alts:
        if a["disease"] in P:
            Ea = B._disease_entry(case, led, a["disease"], P)
            alt_state[a["disease"]] = ((Ea["led"].get("criteria") or [{}])[0]).get("state") if Ea["led"] else None
    for p in probs:
        if p["type"] == "COMORB" and alt_state.get(p["alt"]) == "MET":
            # 85회차(4-5): 동반 질환 기준이 이미 충족 — 미확인으로 다시 계산하지 않고 종료 상태(기준 충족 ≠ 임상 확정 — 의료진 검토)
            sit_by_problem[p["id"]] = "RESOLVED_MET"
            continue
        if p["type"] in ("DISC", "COMORB"):
            dec = [it["method"] for it in items if p["id"] in it["addresses"] and decisive(it, p["alt"])]
            ms = [it["method"] for it in items if p["id"] in it["addresses"]]
            if not ms:
                sit_by_problem[p["id"]] = "E"
            elif "RESULT_CHECK" in dec:
                sit_by_problem[p["id"]] = "D"
            elif dec and all(m in NON_TEST for m in dec):
                sit_by_problem[p["id"]] = "A"
            elif dec and any(m in NON_TEST for m in dec):
                sit_by_problem[p["id"]] = "B"
            elif dec:
                sit_by_problem[p["id"]] = "C"
            else:
                sit_by_problem[p["id"]] = "E"   # 어느 확인 정보도 구별을 결정하지 못함(지지 변화만) — 현재 지식으로 구별 방법 결정 불가
    # 응답별 영향(현재 판단): 질문 응답 하나로 현재 문제의 '검사 없이' 해결 여부
    def answer_closes(it):
        out = {}
        for a, e in (it["effects"].get(cur_dz) or {}).items():
            if a == "UNKNOWN":
                continue
            closes = (which == "criteria" and e.get("criteria_after") == "MET") or (which == "refuting" and e.get("refute"))
            out[a] = {"closes_current": bool(closes), "criteria_after": e.get("criteria_after"), "min_remaining_after": e.get("min_remaining_after"), "why": e.get("why")}
        return out
    questions, tests = [], []
    # 인용 사실 문제 → 기존 기록 확인(Q2, 대기면 Q4) · 안전 문제 → 의료진 즉시 평가(Q7) · 지식 부족 → 추가 지식 확인(Q6)
    for p in probs:
        if p["type"] == "CITE":
            pend = bool(p.get("pending"))
            questions.append({"key": "RECORD:" + p["id"][5:], "method": "RESULT_CHECK" if pend else "RECORD_REVIEW", "method_q": "Q4" if pend else "Q2", "alt_method": None,
                              "addresses": [p["id"]], "by_answer_current": {}, "pairs": [], "urgent_if_present": False, "cannot_resolve": [x for x in sorted(pids) if x != p["id"]],
                              "why": p["why"]})
        elif p["type"] == "SAFETY":
            questions.append({"key": "SAFETY:CLINICIAN_REVIEW", "method": "CLINICIAN_ASSESSMENT", "method_q": "Q7", "alt_method": None, "addresses": [p["id"]],
                              "by_answer_current": {}, "pairs": [], "urgent_if_present": True, "cannot_resolve": [], "why": "안전 조건 — 질문 순서를 기다리지 않음: " + p["why"]})
        elif p["type"] == "KNOWLEDGE":
            questions.append({"key": "KNOWLEDGE:" + str(o["judgment"].get("disease_text")), "method": "KNOWLEDGE", "method_q": "Q6", "alt_method": None, "addresses": [p["id"]],
                              "by_answer_current": {}, "pairs": [], "urgent_if_present": False, "cannot_resolve": [], "why": p["why"]})
    for it in items:
        if not it["addresses"]:
            continue
        if it["method"] in NON_TEST:
            q = {"key": it["key"], "method": it["method"], "method_q": QCODE.get(it["method"]), "alt_method": it["alt_method"], "addresses": it["addresses"],
                 "by_answer_current": answer_closes(it), "pairs": [{"alt": pr["alt"], "labels": (pr["D3"] if policy == "T3" else pr["D1"])["labels"],
                                                                  "discrimination": (pr["D3"] if policy == "T3" else pr["D1"])["discrimination"], "stat": pr["D2"]} for pr in it["pairs"]],
                 "urgent_if_present": it["urgent_if_present"]}
            q["cannot_resolve"] = [p for p in sorted(pids) if p not in it["addresses"]]
            questions.append(q)
        else:
            tests.append(it)
    # 검사 상태
    info_by_key = {}
    for dz in [cur_dz] + [a["disease"] for a in alts]:
        pk = P.get(dz)
        if not pk:
            continue
        Edz = E_cur if dz == cur_dz else B._disease_entry(case, led, dz, P)
        l2k = _leaf_to_key(Edz)
        ls = {k: v["status"] for k, v in (((Edz["led"].get("criteria") or [{}])[0].get("criteria_eval") or {}).get("leaves") or {}).items()} if Edz["led"] else {}
        code_st = {}   # 85회차(4-8): 관찰 코드 상태(적용 제한 조건 requires_absent 판정용) — 판단 시점 근거 장부의 기준 요청 관찰
        for ob in (((Edz["led"] or led).get("criteria_run") or {}).get("request") or {}).get("observations", []):
            code_st.setdefault(ob["code"], set()).add(ob["status"])
        F = pk.get("findings") or {}

        def expand(n, seen=()):
            f = F.get(n) or {}
            if f.get("kind") in ("ANY", "COUNT_DISTINCT") and n not in seen:
                return [y for x in f.get("of") or [] for y in expand(x, seen + (n,))]
            return [n]
        for ii in pk.get("info_items") or []:
            for lf in [y for x in ii.get("resolves") or [] for y in expand(x)]:
                k = l2k.get(lf)
                if k:
                    req = {x: ls.get(x, "U") for x in ii.get("requires_true") or []}
                    for x in ii.get("requires_absent") or []:   # 있으면 F(적용 불가) · 없음 확인이면 T · 미확인이면 U(적용 조건 미확인 — 불충족 아님)
                        stx = code_st.get(x, set())
                        req[f"-{x}"] = "C" if len(stx) > 1 else ("F" if "PRESENT" in stx else ("T" if "ABSENT" in stx else "U"))
                    info_by_key.setdefault(k, []).append({"disease": dz, "id": ii["id"], "name": ii.get("item_ko"), "requires": req, "source": ii.get("source")})
    out_tests, unproposed = [], []
    grouped = {}
    for it in tests:
        infos = info_by_key.get(it["key"], [])
        if not infos and it["method"] not in ("RESULT_CHECK", "ORDER_CHECK"):
            unproposed.append({"key": it["key"], "addresses": it["addresses"], "test_status": "NO_SOURCED_TEST_ITEM",
                               "why": "진단 기준 조건이지만 지식 묶음에 검사 항목(info_items) 정의 없음 — 새 검사로 제안하지 않음(지식 범위 표시)"})
            continue
        # 84회차 수정(시험 K18): 대기 중 결과(기존 검사 결과 확인)는 같은 지침 검사 항목이라도 새 검사와 묶지 않음 — 묶으면 첫 조건 상태로 덮여 '결과 확인'이 사라짐
        gk = (tuple(sorted({(x["disease"], x["id"]) for x in infos})) or (("RESULT", it["key"]),)) + (("PENDING",) if it["method"] == "RESULT_CHECK" else (("ORDERED",) if it["method"] == "ORDER_CHECK" else ()))
        g = grouped.setdefault(gk, dict(it, keys=[], addresses=set(), pairs=[], by_key={}))
        g["keys"].append(it["key"])
        g["by_key"][it["key"]] = answer_closes(it)   # 조건(검사 결과 키)별 응답 → 현재 판단 기준 상태 예측
        g["addresses"] |= set(it["addresses"])
        g["pairs"] += it["pairs"]
        g["resolves_current"] = g.get("resolves_current") or it["resolves_current"]
        g["_infos"] = infos
    for gk, it in grouped.items():
        it["addresses"] = sorted(it["addresses"])
        infos = it["_infos"]
        req_states = [v for x in infos for v in x["requires"].values()]
        sits = [sit_by_problem.get(p) for p in it["addresses"]]
        if it["method"] == "RESULT_CHECK":
            st, why = "RESULT_CHECK", "이미 시행한 검사의 결과 대기 — 새 검사 아님"
        elif it["method"] == "ORDER_CHECK":
            st, why = "ORDER_STATUS_CHECK", "주문된 검사 — 실제 시행 여부 미확인(결과 대기로 단정하지 않음 · 새 검사 아님)"
        elif any(v == "F" for v in req_states):
            st, why = "NOT_APPLICABLE", "검사 적용 조건 불충족(지식 묶음 requires_true)"
        elif safety and policy in ("T2", "T3") and it["urgent_if_present"]:
            st, why = "CURRENT_REVIEW", "안전 조건"
        elif "C" in sits:
            st, why = "CURRENT_REVIEW", "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐"
        elif "B" in sits:
            st, why = "CONDITIONAL", "질문 응답에 따라 필요성 달라짐 — 질문으로 닫히는 경로가 있음"
        elif "D" in sits or "D_ORDER" in sits:
            st, why = "CONDITIONAL", "대기 결과·주문 검사 확인 뒤 재평가"
        elif "C_UNKNOWN" in sits or "B_UNKNOWN" in sits:
            st, why = "UNJUDGEABLE", "확인 방법 불명 경로가 있어 검사 필요 여부 미증명(불확실성 유지)"
        elif sits and all(s == "A" for s in sits):
            st, why = "NOT_SUPPORTED_NOW", "질문·기록만으로 해결 가능한 문제 — 현재 새 검사 필요 근거 부족"
        else:
            st, why = "UNJUDGEABLE", "확인 방법·지식 부족"
        if st not in ("NOT_APPLICABLE",) and any(v == "U" for v in req_states):
            st, why = ("APPLICABILITY_UNKNOWN" if st == "CURRENT_REVIEW" else st), why + " · 적용 조건 미확인"
        if policy == "T1":
            st, why = (st if it["method"] in ("RESULT_CHECK", "ORDER_CHECK") else "AFTER_QUESTIONS"), "T1: 질문·기록 확인 뒤 검토"
        if policy == "T2" and not [p for p in it["addresses"] if not p.startswith(("DISC:", "COMORB:"))]:
            continue
        lims = []
        for pr in it["pairs"]:
            if "POSITIVE_IN_BOTH" in pr["D1"]["labels"]:
                lims.append(f"양성은 {pr['alt']} 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨")
        out_tests.append({"key": it["key"], "keys": it["keys"], "info_items": [f"{x['disease']}:{x['id']}" for x in infos],
                          "names": list(dict.fromkeys(x["name"] for x in infos)) or [it["key"]], "test_kind": it["test_kind"],
                          "kind": {"RESULT_CHECK": "EXISTING_RESULT_CHECK", "ORDER_CHECK": "ORDER_STATUS_CHECK"}.get(it["method"], "NEW_TEST_REVIEW"), "test_status": st, "why": why,
                          "addresses": it["addresses"], "situations": dict(zip(it["addresses"], sits)),
                          "applicability": [x["requires"] for x in infos], "by_answer_current": answer_closes(it), "by_answer_by_key": it.get("by_key") or {},
                          "distinguish": [{"alt": pr["alt"], "labels": pr["D1"]["labels"], "discrimination": pr["D1"]["discrimination"]} for pr in it["pairs"]],
                          "limits": lims, "sources": [x["source"] for x in infos], "final_decision": "의료진"})
    # 지배 관계 정렬(가중치 없음): 안전 → 다룬 문제 수(서로 다른 문제, 집합 피복) → 강한 구별 → 현재 판단 해결 → 통계 차이(T3 마지막)
    def qkey(q):
        strong = any(p["discrimination"] == "STRONG" for p in q["pairs"])
        stat = any(str(p["stat"].get("status", "")).startswith("FAVORS") for p in q["pairs"]) if policy == "T3" else False
        return (not q["urgent_if_present"], -len(q["addresses"]), not strong, not any(a["closes_current"] for a in q["by_answer_current"].values()), not stat, q["key"])
    questions.sort(key=qkey)
    order = {"RESULT_CHECK": 0, "ORDER_STATUS_CHECK": 0, "CURRENT_REVIEW": 1, "APPLICABILITY_UNKNOWN": 2, "CONDITIONAL": 3, "AFTER_QUESTIONS": 4, "NOT_SUPPORTED_NOW": 5, "UNJUDGEABLE": 6, "NOT_APPLICABLE": 7}
    out_tests.sort(key=lambda t: (order.get(t["test_status"], 9), -len(t["addresses"]), t["key"]))
    if policy == "T1":
        questions = [q for q in questions if not [p for p in q["addresses"] if p.startswith(("DISC:", "COMORB:"))] or True]
    return {"policy": policy, "problems": probs, "situations": sit_by_problem, "current_paths": res_cur, "questions": questions,
            "tests": [t for t in out_tests if t["test_status"] != "NOT_APPLICABLE"], "not_applicable_tests": [t for t in out_tests if t["test_status"] == "NOT_APPLICABLE"],
            "unproposed_test_conditions": unproposed,
            "safety_first": safety, "n_items": len(questions) + len([t for t in out_tests if t["test_status"] in ("CURRENT_REVIEW", "CONDITIONAL", "RESULT_CHECK", "ORDER_STATUS_CHECK")])}

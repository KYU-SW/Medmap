"""가상 응답 기반 질문(확인 정보) 가치 계산 · 최우선 확인 정보 선택 · 실제 응답 갱신 (v0.3 신규).

목적: 전체 질환 후보 불확실성이 아니라 '현재 의료진 판단의 검증 문제'(인용 근거 미확인·진단 기준 미확정·기록 상충·검사 대기)를 무엇으로 해결할 수 있는지 계산.
확률을 만들지 않는다 — 응답별 결과를 같은 검증 코어로 다시 계산해 '어느 응답에서 무엇이 해결되는가'를 비교(A 방식). 확률이 있는 경우의 B 방식은 별도(stats).

후보(Candidate) 출처
  VERIFY_CITED  의료진 인용 근거 중 사실 대조 미확정(UNCONFIRMED·NOT_COMPARABLE·TIME_UNVERIFIED·RECORD_CONFLICT)
  CRITERION     진단 기준의 미확인 조건(경로 OR·AND·ATLEAST 안)
  REFUTING      지침 기각 조합의 미확인 조건
  SAFETY        기준 정의(YAML severity)에 출처와 함께 적힌 안전·중증도 조건
  RECHECK       기록 상충 조건(C) — 새 질문이 아니라 기록 재확인
  ALTERNATIVE   기준 정의의 감별 질환 항목(목록만 — 이번 판에서 가치 계산 안 함)
응답: T(있음·양성·기준 충족 쪽) · F(없음·음성) · U(모름·대기 — 현재 상태 유지, 음성으로 세지 않음)
재평가: 관찰 코드 조건(CODE·OBS_CATEGORY)과 인용 근거(증상 개념)는 가상 관측(with_hypothetical)으로 core.verify 전 단계 재실행,
        수치 검사 조건·상충 조건은 값을 만들 수 없으므로 조건 수준 재평가(core.reevaluate_conditions — 같은 평가기).
"""
from __future__ import annotations

import copy
import random

from . import core, mds

BURDEN = {"PATIENT_QUESTION": 1, "RECORD_CHECK": 2, "RESULT_CHECK": 2, "TEST_ORDER": 3, "NOT_ASKABLE": 9}


def _method(leaf_meta, flags, status):
    k, n = leaf_meta.get("kind"), str(leaf_meta.get("name"))
    if status == "C":
        return "RECORD_CHECK", "기록 재확인(상충 해소)"
    if "검사 대기" in (flags or []):
        return "RESULT_CHECK", "대기 중 검사 결과 확인"
    if k in ("LAB_THRESHOLD", "LAB_REF", "LAB_REF_ANY", "SERIAL_CHANGE_ASSERTED"):
        return "TEST_ORDER", f"검사 시행·결과 확인({leaf_meta.get('concept')})"
    if k in ("OBS_CATEGORY", "OBS_THRESHOLD"):
        return "RECORD_CHECK", f"판정·측정 기록 확인({leaf_meta.get('code')})"
    if k == "STATE":
        return "NOT_ASKABLE", "다른 질환 기준 판정 결과(직접 확인 항목 아님)"
    if n.startswith("MM:HX_"):
        return "PATIENT_QUESTION", "병력 질문(또는 기록 확인)"
    if n.startswith("MM:"):
        return "PATIENT_QUESTION", "증상·징후 질문·진찰"
    return "NOT_ASKABLE", "확인 방법 정의 없음"


def candidates(case, led):
    out = []
    for f in led["B_cited_reason_check"]:
        if f["status"] in ("UNCONFIRMED_AT_TIME", "NOT_COMPARABLE", "TIME_UNVERIFIED", "RECORD_CONFLICT"):
            cids = [c["cid"] for c in f.get("reason_concepts") or []]
            out.append({"cid_key": f"CITED:{f['rid']}", "source": "VERIFY_CITED", "rid": f["rid"], "concepts": cids, "raw": f.get("raw"),
                        "method": "RECORD_CHECK" if f["status"] in ("RECORD_CONFLICT", "TIME_UNVERIFIED") else ("PATIENT_QUESTION" if cids and not f.get("reason_lab_group") else "RESULT_CHECK"),
                        "how": "인용 근거 사실 확인(" + f["status"] + ")", "why": f["why"], "answers": ["T", "F", "U"]})
    for p in led.get("criteria") or []:
        pack = mds.pack_by_label(p["label"])
        for role, ev_key in (("CRITERION", "criteria_eval"), ("REFUTING", "refuting_eval")):
            ce = p.get(ev_key) or {}
            for n, lv in (ce.get("leaves") or {}).items():
                if lv["status"] not in ("U", "C"):
                    continue
                meta = {"name": n, "kind": lv["kind"], "concept": (pack.get("findings") or {}).get(n, {}).get("concept"),
                        "code": (pack.get("findings") or {}).get(n, {}).get("code") or (n if n.startswith(("MM:", "OBS:")) else None)}
                mth, how = _method(meta, lv.get("flags"), lv["status"])
                src = "RECHECK" if lv["status"] == "C" else role
                key = f"{p['label']}:{n}"
                if any(c["cid_key"] == key for c in out):
                    for c in out:
                        if c["cid_key"] == key:
                            c.setdefault("roles", []).append(role)
                    continue
                out.append({"cid_key": key, "source": src, "roles": [role], "pack": p["label"], "leaf": n, "label": lv["label"], "kind": lv["kind"],
                            "status": lv["status"], "method": mth, "how": how, "answers": ["T", "F", "U"], "evidence_oids": lv.get("evidence_oids"),
                            "source_ref": lv.get("source"), "why": None})
        # 같은 검사 다른 시점 재검(COUNT_DISTINCT 정의 — 예: ADA '같은 검사 다른 두 시점'): 이미 충족된 검사 조건의 재검을 후보로
        ce = p.get("criteria_eval") or {}
        for fk, f in (pack.get("findings") or {}).items():
            if f.get("kind") != "COUNT_DISTINCT" or ce.get("state") != "UNDETERMINED":
                continue
            for lf in f.get("of") or []:
                lv = (ce.get("leaves") or {}).get(lf)
                if lv and lv["status"] == "T" and (pack["findings"].get(lf) or {}).get("kind") == "LAB_THRESHOLD":
                    out.append({"cid_key": f"{p['label']}:REPEAT:{lf}", "source": "CRITERION", "roles": ["CRITERION"], "pack": p["label"], "leaf": lf,
                                "label": f"{lv['label']} — 다른 시점 재검", "kind": "REPEAT", "status": "T", "method": "TEST_ORDER",
                                "how": f"같은 검사 다른 시점 재검({(pack['findings'].get(lf) or {}).get('concept')}) — 기준 정의 {fk} 가 허용", "answers": ["T", "F", "U"],
                                "source_ref": f.get("source"), "why": None, "repeat_of": lf})
        _group_by_observation(out, p["label"], pack)
        for sv in pack.get("severity") or []:   # 출처 있는 안전·중증도 조건(YAML severity) — 조건 상태는 같은 함수로
            for lit in sv.get("all_of") or []:
                if lit.startswith("state:"):
                    continue
                from .criteria_logic import leaf_status
                st, fl = leaf_status({"kind": "CODE" if lit.startswith(("MM:", "OBS:")) else "FINDING", "name": lit, "code": lit}, led["criteria_run"])
                if st in ("U", "C"):
                    out.append({"cid_key": f"SAFETY:{p['label']}:{lit}", "source": "SAFETY", "pack": p["label"], "leaf": lit, "label": sv.get("label_ko"),
                                "kind": "CODE", "status": st, "method": "PATIENT_QUESTION" if lit.startswith("MM:") else "RECORD_CHECK",
                                "how": "안전·중증도 조건 확인(기준 정의 severity)", "answers": ["T", "F", "U"], "source_ref": sv.get("source"), "why": None})
        for d in pack.get("differential") or []:
            out.append({"cid_key": f"ALT:{p['label']}:{d.get('candidate')}", "source": "ALTERNATIVE", "pack": p["label"], "leaf": None, "label": d.get("why_ko"),
                        "method": "NOT_ASKABLE", "how": "감별 질환 검토(이번 판: 목록만, 가치 미계산)", "answers": [], "source_ref": d.get("source"), "why": None})
    return out


def _obs_key(c, pack):
    f = (pack.get("findings") or {}).get(c.get("leaf"), {})
    if c.get("kind") in ("OBS_CATEGORY", "OBS_THRESHOLD"):
        return ("OBS", f.get("code"))
    if c.get("kind") in ("LAB_THRESHOLD", "LAB_REF", "LAB_REF_ANY"):
        return ("LAB", f.get("concept"))
    return ("LEAF", c.get("leaf"))


def _group_by_observation(out, label, pack):
    """같은 관측(같은 범주형 관찰 코드·같은 검사)에 걸린 조건 후보를 질문 1개로 묶는다(한 관측을 여러 조건이 쓰는 경우 — 중복 질문·임의 값 배정 방지).
    응답: 범주형 = YAML 에 정의된 결과값 각각 · 수치·검사 = 묶인 조건들의 일관된 참/거짓 조합(기준 경계 구간 — 값 생성 안 함) · 그 밖 = T/F."""
    mine = [c for c in out if c.get("pack") == label and c["source"] in ("CRITERION", "REFUTING", "RECHECK") and not c.get("grouped") and c.get("kind") != "REPEAT"]
    groups = {}
    for c in mine:
        groups.setdefault(_obs_key(c, pack), []).append(c)
    for key, cs in groups.items():
        if key[0] == "LEAF" or len(cs) == 1 and key[0] == "LAB" and cs[0]["kind"] == "LAB_THRESHOLD" and False:
            continue
        for c in cs:
            out.remove(c)
        leaves = [c["leaf"] for c in cs]
        g = {"cid_key": f"{label}:{key[0]}:{key[1]}", "source": "RECHECK" if any(c["source"] == "RECHECK" for c in cs) else cs[0]["source"],
             "roles": sorted({r for c in cs for r in c.get("roles", [])}), "pack": label, "leaf": leaves[0] if len(leaves) == 1 else None, "leaves": leaves,
             "label": " / ".join(c["label"] for c in cs), "kind": "GROUP_" + key[0], "status": "C" if any(c["status"] == "C" for c in cs) else "U",
             "method": cs[0]["method"], "how": cs[0]["how"], "evidence_oids": [o for c in cs for o in (c.get("evidence_oids") or [])],
             "source_ref": cs[0].get("source_ref"), "why": None, "grouped": True, "obs_key": list(key)}
        if key[0] == "OBS":
            known = []
            for lf in leaves:
                f = (pack.get("findings") or {}).get(lf, {})
                for v in (f.get("known") or []) + (f.get("match") or []):
                    if v not in known:
                        known.append(v)
            g["answers"] = [f"VAL:{v}" for v in known] + ["U"]
            g["code"] = key[1]
        else:
            g["answers"] = ["COMBO"] + ["U"]
        out.append(g)


def _summ(led, pack_label=None):
    p = next((x for x in led.get("criteria") or [] if pack_label is None or x["label"] == pack_label), None)
    ce = (p or {}).get("criteria_eval") or {}
    re_ = (p or {}).get("refuting_eval") or {}

    def rem(ev):
        if not ev:
            return None
        if ev.get("state") in ("MET", "NOT_MET"):
            return 0
        c = [len(x) for x in (ev.get("sat_paths") or []) + (ev.get("unsat_paths") or [])]
        return min(c) if c else None
    return {"criteria_state": (p or {}).get("state"), "refuted": (p or {}).get("refuted"), "refuting_state": re_.get("state"),
            "remaining_min": rem(ce), "refuting_remaining_min": rem(re_), "unknown": len(ce.get("unknown_leaves") or []),
            "sat_min": ce.get("sat_min_cardinality"), "unsat_paths": ce.get("unsat_paths"), "sat_paths": ce.get("sat_paths"), "accuracy": ce.get("accuracy"),
            "path_mass": (sum(len(x) for x in ce.get("sat_paths") or []) + sum(len(x) for x in ce.get("unsat_paths") or [])) if ce and ce.get("state") == "UNDETERMINED" else 0,
            "cited": {f["rid"]: f["status"] for f in led["B_cited_reason_check"]}, "flags": list(led["status_flags"])}


def _hyp_obs(cand, ans, at, pack):
    """조건·인용 근거 → 가상 관측(값을 만들지 않음: 관찰 코드 PRESENT/ABSENT, 범주형은 YAML match/known 값만). 만들 수 없으면 None."""
    if cand["source"] == "VERIFY_CITED":
        cids = [c for c in cand.get("concepts") or [] if c]
        if not cids or cand["method"] == "RESULT_CHECK":
            return None
        return {"cid": cids[0], "obs_type": "symptom_finding", "polarity": "PRESENT" if ans == "T" else "ABSENT", "observed_at": at, "available_at": at}
    leaf, kind = cand.get("leaf"), cand.get("kind")
    if kind == "CODE" and str(leaf).startswith("MM:"):
        return {"b09_code": leaf, "name": leaf, "obs_type": "symptom_finding", "polarity": "PRESENT" if ans == "T" else "ABSENT", "observed_at": at, "available_at": at}
    if kind == "OBS_CATEGORY":
        f = (pack.get("findings") or {}).get(leaf, {})
        match, known, unc = list(f.get("match") or []), list(f.get("known") or []), set(f.get("uncertain") or [])
        val = match[0] if ans == "T" and match else next((k for k in known if k not in match and k not in unc), None) if ans == "F" else None
        if val is None:
            return None
        return {"b09_code": f.get("code"), "name": f.get("code"), "obs_type": "symptom_finding", "polarity": "PRESENT", "value": val, "observed_at": at, "available_at": at}
    return None


def simulate(case, led, cand):
    """후보 1개의 응답별 재평가. 각 응답은 원 case·장부의 사본에서 독립 실행(다른 후보·응답이 남지 않음)."""
    base = _summ(led, cand.get("pack"))
    at = led["A_judgment"].get("review_at") or led["A_judgment"].get("at")
    pack = mds.pack_by_label(cand["pack"]) if cand.get("pack") else {}
    res = {"U": dict(base, mode="CURRENT(모름·대기 = 현재 상태 유지)")}
    if cand.get("grouped"):
        if cand["kind"] == "GROUP_OBS":   # 범주형 관찰: YAML 결과값마다 가상 관측 → 전 단계 재실행
            for ans in cand["answers"]:
                if not ans.startswith("VAL:"):
                    continue
                ho = {"b09_code": cand["code"], "name": cand["code"], "obs_type": "symptom_finding", "polarity": "PRESENT", "value": ans[4:], "observed_at": at, "available_at": at}
                L2 = core.verify(core.with_hypothetical(copy.deepcopy(case), [ho]))
                res[ans] = dict(_summ(L2, cand["pack"]), mode="FULL_PIPELINE(가상 범주 결과 — YAML 정의값)")
        else:   # 같은 검사의 수치 조건 묶음: 일관된 참/거짓 조합(구간)마다 조건 수준 재평가
            p0 = next(x for x in led["criteria"] if x["label"] == cand["pack"])
            root, leaves = mds.build_tree(pack, "criteria")
            lg = mds.Logic(root, leaves, {n: v["status"] for n, v in (p0["criteria_eval"]["leaves"]).items()})
            ls = cand["leaves"]
            for combo in __import__("itertools").product("TF", repeat=len(ls)):
                a_ = dict(zip(ls, combo))
                if not lg.consistent(a_):
                    continue
                R = core.reevaluate_conditions(led, a_)
                res["RANGE:" + ",".join(f"{k}={v}" for k, v in a_.items())] = dict(_summ(dict(led, criteria=R), cand["pack"]), mode="CONDITION_LEVEL(기준 경계 구간 — 값 생성 안 함)")
        return {"base": base, "by_answer": res}
    if cand.get("kind") == "REPEAT":   # 재검: 이상(T) = 다른 시점 이상 결과 1개 추가 가정 · 정상(F) = 추가 없음(조건 수준, 값 생성 없음)
        for ans in ("T", "F"):
            R = core.reevaluate_conditions(led, {}, {cand["repeat_of"]: 1 if ans == "T" else 0})
            res[ans] = dict(_summ(dict(led, criteria=R), cand["pack"]), mode="CONDITION_LEVEL(재검 결과 이상/정상 — 값 생성 안 함)")
        return {"base": base, "by_answer": res}
    for ans in ("T", "F"):
        if ans not in cand["answers"]:
            continue
        ho = _hyp_obs(cand, ans, at, pack) if at else None
        if ho is not None:
            L2 = core.verify(core.with_hypothetical(copy.deepcopy(case), [ho]))
            r = dict(_summ(L2, cand.get("pack")), mode="FULL_PIPELINE(가상 관측)")
        elif cand.get("leaf") and cand.get("pack"):
            R = core.reevaluate_conditions(led, {cand["leaf"]: ans})
            fake = dict(led, criteria=R)
            r = dict(_summ(fake, cand["pack"]), mode="CONDITION_LEVEL(수치·상충 — 값 생성 안 함)")
        elif cand["source"] == "VERIFY_CITED":
            r = dict(base, cited={**base["cited"], cand["rid"]: "MATCH" if ans == "T" else "MISMATCH"}, mode="CITED_BY_DEFINITION(결과 확인 시 일치·불일치 결정)")
        else:
            r = dict(base, mode="NOT_SIMULATED")
        res[ans] = r
    return {"base": base, "by_answer": res}


def _pset(ps):
    return {frozenset((p or {}).items()) for p in (ps or [])}


def value(cand, sim):
    b, R = sim["base"], sim["by_answer"]
    defin = [a for a in R if a != "U"]
    undet = b["criteria_state"] == "UNDETERMINED"
    dec = {a: R[a]["criteria_state"] in ("MET", "NOT_MET") for a in defin}
    ref_dec = {a: (R[a].get("refuting_state") in ("MET", "NOT_MET")) and b.get("refuting_state") == "UNDETERMINED" for a in defin}
    cited_res = {a: sum(1 for k, v in R[a]["cited"].items() if v in ("MATCH", "MISMATCH") and b["cited"].get(k) not in ("MATCH", "MISMATCH")) for a in defin}
    rem = {a: R[a]["remaining_min"] for a in defin}
    v = {"decides_any": undet and any(dec.values()), "decides_all": undet and bool(defin) and all(dec.values()),
         "decided_by": [a for a in defin if dec[a] and undet], "refuting_decides_any": any(ref_dec.values()),
         "cited_resolved_min": min(cited_res.values()) if cited_res else 0, "cited_resolved_max": max(cited_res.values()) if cited_res else 0,
         "remaining_by_answer": rem, "worst_remaining": max([x for x in rem.values() if x is not None], default=None),
         "best_remaining": min([x for x in rem.values() if x is not None], default=None), "remaining_if_unknown": b["remaining_min"],
         "resolves_conflict": cand["source"] == "RECHECK", "safety": cand["source"] == "SAFETY",
         "no_change": all(R[a]["criteria_state"] == b["criteria_state"] and R[a]["remaining_min"] == b["remaining_min"] and R[a]["cited"] == b["cited"]
                          and R[a].get("refuting_state") == b.get("refuting_state") and _pset(R[a].get("sat_paths")) == _pset(b.get("sat_paths"))
                          and _pset(R[a].get("unsat_paths")) == _pset(b.get("unsat_paths")) for a in defin) if defin else True,
         "worst_path_mass": max([R[a].get("path_mass") or 0 for a in defin], default=None),   # 응답 뒤 남는 최소 경로 크기 합(작을수록 남은 확인이 적음, 확률 없음)
         "burden": BURDEN.get(cand["method"], 9), "probability_used": False}
    return v


def _yaml_pos(c):
    """동점 정렬 보조: 기준 정의(YAML) 안 조건의 첫 등장 위치(출처 순서 — 가치가 아님)."""
    if not c.get("pack"):
        return (99, 99)
    p = mds.pack_by_label(c["pack"]) or {}
    names = c.get("leaves") or [c.get("leaf")]
    F = p.get("findings") or {}
    seq = []
    for i, cr in enumerate((p.get("criteria") or []) + (p.get("refuting") or [])):
        for j, lit in enumerate(cr["all_of"]):
            seq.append(((i, j, 0), lit))
            for k, sub in enumerate((F.get(lit) or {}).get("of") or []):
                seq.append(((i, j, k + 1), sub))
    pos = [q for q, lit in seq if lit in names]
    return min(pos) if pos else (99, 99)


def value_key(c):
    v = c["value"]
    big = 99
    return (0 if (v["resolves_conflict"] or v["safety"]) else 1,
            0 if v["decides_all"] else (1 if (v["decides_any"] or v["cited_resolved_min"] > 0) else (2 if (v["refuting_decides_any"] or v["cited_resolved_max"] > 0) else 3)),
            -v["cited_resolved_min"],
            v["worst_remaining"] if v["worst_remaining"] is not None else big,
            v["best_remaining"] if v["best_remaining"] is not None else big,
            v["worst_path_mass"] if v["worst_path_mass"] is not None else big,
            v["burden"])


def rank_key(c):
    return value_key(c) + (_yaml_pos(c), c["cid_key"])


def select(case, led=None, top_k=3):
    """전체 흐름: 장부(없으면 계산) → 후보 → 응답별 재평가 → 가치 → 순위. 반환: ranked(가치 계산된 후보), excluded(질문 불가·변화 없음), base."""
    case0 = copy.deepcopy(case)
    led = led or core.verify(case)
    cands = candidates(case, led)
    ranked, excluded = [], []
    for c in cands:
        if c["method"] == "NOT_ASKABLE" or not c["answers"]:
            excluded.append({**c, "excluded_reason": "질문·확인으로 해결 불가(지식·다른 기준 의존) 또는 목록 전용"})
            continue
        sim = simulate(case, led, c)
        c = {**c, "simulation": sim, "value": value(c, sim)}
        if c["value"]["no_change"] and not c["value"]["resolves_conflict"] and not c["value"]["safety"]:   # 안전·중증도 조건은 진단 기준 변화와 무관하게 유지(지시 7-2 우선순위 1)
            excluded.append({**c, "excluded_reason": "어느 응답에서도 검증 상태 변화 없음"})
            continue
        ranked.append(c)
    ranked.sort(key=rank_key)
    for i, c in enumerate(ranked):
        c["rank"] = i + 1
        c["tied_with"] = [d["cid_key"] for d in ranked if d is not c and value_key(d) == value_key(c)]   # 같은 가치(동점) — 순서는 YAML 위치 기준
        c["reason_ko"] = explain(c)
    assert case == case0, "원 case 변경 감지"
    kn = "KNOWLEDGE_MISSING" in led["status_flags"]
    return {"ranked": ranked, "top": ranked[:top_k], "excluded": excluded, "base": _summ(led),
            "note": "확률 미사용(A 방식) — 응답별 해결 범위 비교" + (" · 판단 질환 지식 부족: 질문으로 해결 불가" if kn else "")}


def explain(c):
    v, parts = c["value"], []
    if v["resolves_conflict"]:
        parts.append("기록 상충 해소")
    if v["safety"]:
        parts.append("기준 정의의 안전·중증도 조건")
    if v["decides_all"]:
        parts.append("양성·음성 어느 쪽이든 진단 기준 판정 결정")
    elif v["decides_any"]:
        parts.append(f"응답 {','.join(v['decided_by'])}일 때 진단 기준 판정 결정(다른 응답이면 추가 확인 남음: {v['remaining_by_answer']})")
    if v["cited_resolved_min"]:
        parts.append(f"의료진 인용 근거 {v['cited_resolved_min']}개 사실 확정")
    if v["refuting_decides_any"]:
        parts.append("지침 기각 조합 판정 결정 가능")
    if not parts:
        parts.append(f"남은 최소 확인 수 변화 {v['remaining_if_unknown']}→{v['remaining_by_answer']}")
    return " · ".join(parts)


# ---------------- 비교군(같은 후보 집합 — 순위 전체) ----------------
def _lv(c):
    return [x for x in (c.get("leaves") or [c.get("leaf")]) if x]


def baseline_rank(name, sel, seed=0):
    """비교군 순위(같은 후보 집합 sel['ranked']). RANDOM(시드) · YAML_ORDER(기준 정의 순서) · MDS_ONLY(최소 개수 충족 경로 소속 우선, 시뮬레이션 없음)
    · MOST_CONNECTED(최소 경로 등장 수) · NEW(가상 응답 가치 순위). 반환: 후보 목록(전체 순서)."""
    C = [c for c in sel["ranked"] if c["source"] in ("CRITERION", "REFUTING", "RECHECK", "SAFETY", "VERIFY_CITED")]
    if name == "NEW":
        return list(sel["ranked"])
    if name == "RANDOM":
        pool = sorted(C, key=lambda c: c["cid_key"])
        random.Random(seed).shuffle(pool)
        return pool
    if name == "YAML_ORDER":
        return sorted(C, key=lambda c: (c["source"] not in ("CRITERION", "RECHECK"), _yaml_pos(c), c["cid_key"]))
    sm = sel["base"].get("sat_min") or []
    paths = sm + (sel["base"].get("unsat_paths") or [])
    if name == "MDS_ONLY":
        return sorted(C, key=lambda c: (c["source"] not in ("CRITERION", "RECHECK"), not any(set(_lv(c)) & set(p) for p in sm), _yaml_pos(c), c["cid_key"]))
    if name == "MOST_CONNECTED":
        return sorted(C, key=lambda c: (c["source"] not in ("CRITERION", "RECHECK"), -sum(1 for p in paths if set(_lv(c)) & set(p)), _yaml_pos(c), c["cid_key"]))
    raise ValueError(name)


def baseline_pick(name, sel, seed=0):
    r = baseline_rank(name, sel, seed)
    return r[0] if r else None


# ---------------- 실제 응답 갱신 ----------------
def apply_actual(case, led, observations, review_at):
    """실제 응답(관측)을 review_at 시점에 반영해 새 검토를 만든다. 원 판단 시점 장부(led)는 그대로 두고 비교 기록만 반환."""
    c2 = copy.deepcopy(case)
    c2["observations"] = list(c2.get("observations") or []) + [dict(o, origin=o.get("origin", "REAL_FOLLOWUP")) for o in observations]
    c2["review_at"] = review_at
    new = core.verify(c2)
    a, b = _summ(led), _summ(new)
    leaf_changes = {}
    for p_old, p_new in zip(led.get("criteria") or [], new.get("criteria") or []):
        lo, ln = (p_old.get("criteria_eval") or {}).get("leaves", {}), (p_new.get("criteria_eval") or {}).get("leaves", {})
        for n in ln:
            if lo.get(n, {}).get("status") != ln[n]["status"]:
                leaf_changes[n] = {"before": lo.get(n, {}).get("status"), "after": ln[n]["status"], "evidence_oids": ln[n].get("evidence_oids")}
    return {"case": c2, "ledger": new, "before": a, "after": b, "leaf_changes": leaf_changes,
            "changed": {k: (a[k], b[k]) for k in ("criteria_state", "refuting_state", "remaining_min", "flags", "cited") if a[k] != b[k]},
            "original_review_preserved": True}

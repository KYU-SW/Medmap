"""BASE-10B 실행 결과 + 근거 장부 → 조건 상태 → 논리 평가·최소 결손(mds) · BASE-10B 와 대조(v0.2 신규).

조건 상태 출처(같은 정보를 두 기준으로 해석하지 않도록 한 곳에서만 정함)
- 관찰 코드 조건(MM:·OBS:) : 변환기가 실제로 보낸 관찰(PRESENT/ABSENT) — 근거 장부에서 선택된 관측 그대로. 상충으로 보류된 코드는 C.
- 소견 조건(LAB_THRESHOLD·LAB_REF·OBS_CATEGORY·OBS_THRESHOLD·SERIAL_CHANGE_ASSERTED …): BASE-10B 소견 해석(finding_literals). 없으면 U.
  상충 보류된 검사·관찰에 걸린 조건은 C, 대기 검사에 걸린 조건은 U(대기 표시).
- 복합 조건(ANY·COUNT_DISTINCT) : 계산층이 하위 조건으로 다시 계산 → BASE-10B 의 같은 키 상태와 대조.
- state:… (다른 질환 기준 충족) : U(직접 확인 항목 아님).
기준 종류 구분: criteria = 진단 기준(충족 ≠ 확정 진단) · refuting = 지침상 기각 조합(자동 배제 아님) · severity·info_items 는 평가하지 않음(위험도·검사 권고와 섞지 않음).
"""
from __future__ import annotations

from . import mds

FL_MAP = {"PRESENT": "T", "ABSENT": "F", "CONFLICT": "C", "UNCERTAIN": "U", "UNKNOWN": "U"}
B10_PATH = {"MET": "T", "NOT_MET_OBSERVED": "F", "UNKNOWN": "U", "CONFLICT": "U"}
B10_LIT = {"PRESENT": "T", "ABSENT": "F", "UNKNOWN": "U", "UNCERTAIN": "U", "CONFLICT": "C"}


def leaf_status(meta, run):
    req = run.get("request") or {}
    info = run.get("info") or {}
    fl = run.get("finding_literals") or {}
    conflict_codes = set(info.get("conflict_codes") or [])
    conflict_concepts = set().union(*[mds.concept_of_short(s) for s in info.get("conflict_labs") or []]) if info.get("conflict_labs") else set()
    pending_concepts = set().union(*[mds.concept_of_short(s) for s in info.get("pending_labs") or []]) if info.get("pending_labs") else set()
    k, n = meta["kind"], meta["name"]
    flags = []
    if k == "STATE":
        return "U", ["다른 질환 기준 판정에 의존"]
    if k == "CODE":
        if n in conflict_codes:
            return "C", ["같은 관측 기록 상충"]
        sts = {o["status"] for o in req.get("observations", []) if o["code"] == n}
        if len(sts) > 1:
            return "C", ["보낸 관찰에 PRESENT·ABSENT 동시"]
        return ({"PRESENT": "T", "ABSENT": "F"}.get(next(iter(sts)), "U") if sts else "U"), flags
    if meta.get("code") and meta["code"] in conflict_codes or meta.get("concept") and meta["concept"] in conflict_concepts:
        return "C", ["관련 관측 기록 상충"]
    if meta.get("concept") and meta["concept"] in pending_concepts:
        flags.append("검사 대기")
    v = fl.get(n)
    if v is None:
        return "U", flags
    return FL_MAP.get(str(v[0]), "U"), flags + [f"BASE-10B: {v[1]}"]


def _repeat_count(meta, run):
    """LAB_THRESHOLD 조건을 만족하는 전달된 검사 측정 수(시점별). 기준 단위와 같은 단위만 비교(변환 안 함), 다른 단위는 세지 않음."""
    from .record import norm_unit
    if meta.get("kind") != "LAB_THRESHOLD" or not meta.get("concept"):
        return 0
    shorts = [s_ for s_ in mds.lab_short_to_loinc() if meta["concept"] in mds.concept_of_short(s_)]
    times = set()   # v0.3: COUNT_DISTINCT 정의(BASE-10B: 같은 검사는 '다른 채취 시각'만 따로 셈) — 행 수·검체 수가 아니라 서로 다른 채취 시각 수
    for lab in (run.get("request") or {}).get("labs", []):
        if lab["test"] not in shorts or not isinstance(lab.get("value"), (int, float)) or norm_unit(lab.get("unit")) != norm_unit(meta.get("unit")):
            continue
        if not lab.get("collected_at"):
            continue   # 채취 시각 없는 결과는 다른 시점 반복으로 세지 않음(변환기도 보내지 않음)
        v, op, th = lab["value"], meta["op"], meta["value"]
        if {"<": v < th, "<=": v <= th, ">": v > th, ">=": v >= th}.get(op):
            times.add(lab["collected_at"])
    return len(times)


def expand_repeats(node, leaves, status, run, extra_repeat=None):
    """n개 이상(ATLEAST) 안의 검사 조건이 시점별로 여러 번 충족되면 그 횟수만큼 센다(ADA '같은 검사 다른 시점' 인정 — YAML 라벨·인용 근거)."""
    t = node[0]
    if t == "LEAF":
        return node
    if t == "NOT":
        return ("NOT", expand_repeats(node[1], leaves, status, run, extra_repeat))
    if t == "ATLEAST":
        kids = []
        for k in node[2]:
            kids.append(expand_repeats(k, leaves, status, run, extra_repeat))
            if k[0] == "LEAF" and status.get(k[1]) == "T":
                r = _repeat_count(leaves.get(k[1], {}), run) + int((extra_repeat or {}).get(k[1], 0))   # 가상 '같은 검사 다른 시점 재검 이상'(조건 수준)
                kids.extend([k] * max(0, r - 1))
        return ("ATLEAST", node[1], kids)
    return (t, [expand_repeats(k, leaves, status, run, extra_repeat) for k in node[1]])


def how_to_check(meta, st, flags):
    k, n = meta["kind"], meta["name"]
    if st == "C":
        return "기록 재확인(같은 관측의 상충 해소) — 새 질문 아님"
    if "검사 대기" in flags:
        return f"대기 중 검사 결과 확인({meta.get('concept')}) — 같은 검사 재요청·환자 재질문 아님"
    if k in ("LAB_THRESHOLD", "LAB_REF", "LAB_REF_ANY"):
        return f"검사 시행·결과 확인({meta.get('concept')})"
    if k in ("OBS_CATEGORY", "OBS_THRESHOLD"):
        return f"판정·측정 기록 확인({meta.get('code')})"
    if k == "SERIAL_CHANGE_ASSERTED":
        return f"연속 측정 변화 확인(시간 창 {meta.get('window_hours')}시간)"
    if k == "STATE":
        return "직접 확인 항목 아님(다른 질환 기준 판정 결과)"
    if str(n).startswith("MM:HX_"):
        return "병력 확인(질문·기록)"
    if str(n).startswith("MM:"):
        return "증상·징후 확인(문진·진찰)"
    return "확인 방법 미정의"


def evaluate_pack(label, run, extra_status=None, extra_repeat=None):
    """한 묶음 → 진단 기준·기각 규칙 평가 결과. extra_status = {조건: T/F/U} 가상 응답(조건 수준, 수치 범위 포함) — 원 상태를 바꾸지 않고 덮어씀."""
    pack = mds.pack_by_label(label)
    if not pack:
        return {"label": label, "state": "NO_CRITERIA_KNOWLEDGE"}
    out = {"label": label, "disease": pack["disease"], "file": pack["_file"], "definition": (pack.get("definition") or {}).get("text_ko"),
           "definition_source": (pack.get("definition") or {}).get("source"), "applicability": pack.get("applicability") or [],
           "not_implemented": pack.get("not_implemented") or [], "criteria_kind": "DIAGNOSTIC_CRITERIA(충족 ≠ 확정 진단)"}
    res = {}
    for which in ("criteria", "refuting"):
        root, leaves = mds.build_tree(pack, which)
        if not root[1]:
            res[which] = None
            continue
        status, flags = {}, {}
        for n, m in leaves.items():
            status[n], flags[n] = leaf_status(m, run)
        if extra_status:
            for n, v in extra_status.items():
                if n in leaves:
                    status[n] = v
                    flags[n] = flags.get(n, []) + ["가상 응답(임시)"]
        root = expand_repeats(root, leaves, status, run, extra_repeat)
        lg = mds.Logic(root, leaves, status)
        a = lg.analyze()
        a["_root"] = root
        bf_t = mds.brute_force(lg, "T")
        bf_f = mds.brute_force(lg, "F")
        a["exhaustive_check"] = None if bf_t is None else {"sat_equal": mds.same_sets(a["sat_paths"], bf_t), "unsat_equal": mds.same_sets(a["unsat_paths"], bf_f),
                                                           "n_unknown": len(a["unknown_leaves"])}
        ex = a["exhaustive_check"]
        if not a.get("complete", True):
            acc = "PARTIAL(경로 상한 초과 — 일부 경로만)"
        elif not a.get("semantic_exact", True):
            acc = "APPROXIMATE(미확인 조건 수 초과 — 3값 평가 근사)"
        elif ex is not None and not (ex["sat_equal"] and ex["unsat_equal"]):
            acc = "MISMATCH_WITH_EXHAUSTIVE(완전 탐색과 불일치 — 결과 신뢰 불가)"
        else:
            acc = "EXACT" + ("(완전 탐색 확인)" if ex is not None else "(완전 탐색 범위 밖 — 의미론 검사 정확)")
        a["accuracy"] = acc
        a["leaves"] = {n: {"status": status[n], "label": leaves[n]["label"], "kind": leaves[n]["kind"], "flags": flags[n],
                           "how_to_check": how_to_check(leaves[n], status[n], flags[n]), "source": leaves[n].get("source"),
                           "evidence_oids": (run.get("info") or {}).get("code_sources", {}).get(n, [])} for n in leaves}
        a["paths_def"] = [{"id": c["id"], "label": c.get("label_ko"), "all_of": c["all_of"], "source": c.get("source")} for c in pack.get(which) or []]
        if which == "criteria":   # 핵심 확인 후보: 최소 개수 충족·불충족 경로에 나오는 미확인 조건, 혼자 판정을 정하는지 표시(확률·점수 없음)
            cand = []
            for x in a["unknown_leaves"]:
                o = a["outcomes"].get(x, {})
                cand.append({"leaf": x, "label": leaves[x]["label"], "status": status[x], "decides_alone": o.get("decides_alone"),
                             "in_min_sat": o.get("in_min_sat"), "in_any_unsat": any(x in p for p in a["unsat_paths"]),
                             "askable": leaves[x]["kind"] != "STATE", "how_to_check": a["leaves"][x]["how_to_check"],
                             "why": ("이 조건 하나로 기준 충족·불충족이 정해짐" if o.get("decides_alone") else
                                     "충족 경로에 필요(답에 따라 다른 조건 추가 확인)" if o.get("in_min_sat") else "불충족 확정 경로에 필요")})
            cand.sort(key=lambda c: (not c["askable"], not c["decides_alone"], not c["in_min_sat"], c["leaf"]))
            a["key_info_candidates"] = cand
        res[which] = a
    out["criteria_eval"] = res.get("criteria")
    out["refuting_eval"] = res.get("refuting")
    st = (res.get("criteria") or {}).get("state", "NO_CRITERIA")
    ref = (res.get("refuting") or {}).get("state")
    out["state"] = st
    out["refuted"] = ref == "MET"
    excl = [x for x in pack.get("applicability_exclusions") or []]
    if excl:
        ex_st = {x["literal"]: leaf_status({"kind": "CODE", "name": x["literal"]}, run)[0] for x in excl}
        out["applicability_exclusion_status"] = ex_st
        if any(v == "T" for v in ex_st.values()):
            out["state"] = "NOT_APPLICABLE"
    # BASE-10B 대조
    out["base10b_consistency"] = consistency(pack, run, res.get("criteria"))
    for r_ in res.values():
        if r_:
            r_.pop("_root", None)
    return out


def consistency(pack, run, crit):
    rv = next((r for r in run.get("reviews") or [] if r.get("label") and mds.pack_by_label(r["label"]) is pack), None)
    if not rv or not crit:
        return {"compared": False}
    _r0, leaves = mds.build_tree(pack, "criteria")
    root = crit.get("_root") or _r0   # 반복 측정 확장을 반영한 같은 트리로 대조
    status = {n: v["status"] for n, v in crit["leaves"].items()}
    lg = mds.Logic(root, leaves, status)
    diffs = []
    for i, p in enumerate(rv.get("criteria_paths") or []):
        mine = lg.eval(root[1][i]) if i < len(root[1]) else None
        theirs = B10_PATH.get(p.get("status"), "U")
        if mine != theirs:
            diffs.append({"path": p.get("id"), "base10b": p.get("status"), "layer": mine})
        for lit, s in (p.get("literals") or {}).items():
            node = next((k for k in root[1][i][1] if (k[0] == "LEAF" and k[1] == lit)), None) if i < len(root[1]) else None
            if node is None:   # 복합 조건은 하위 트리로 평가
                node = next((k for k in root[1][i][1]), None) if len(root[1][i][1]) == 1 else None
                if node is None:
                    sub_root, _ = mds.build_tree({"findings": pack.get("findings"), "criteria": [{"all_of": [lit]}]}, "criteria")
                    node = expand_repeats(sub_root[1][0], leaves, status, run)
            m = lg.eval(node)
            t = B10_LIT.get(str(s), "U")
            if (m if m != "C" else "U") != (t if t != "C" else "U"):
                diffs.append({"path": p.get("id"), "literal": lit, "base10b": s, "layer": m})
    return {"compared": True, "n_paths": len(rv.get("criteria_paths") or []), "differences": diffs, "existence": rv.get("existence")}

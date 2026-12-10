"""84회차 핵심 알고리즘 A — 질환 간 양방향 구별(JV84, JV v0.2 사본 위 직접 개발).

원리: 같은 가상 관측(확인 정보의 가능한 결과 하나)을 현재 판단 질환과 각 대안 질환의 근거 장부에 '동시에' 적용해
     지지·반박·진단 기준 상태·남은 최소 확인(최소 결손)·기각 조합 변화를 질환마다 따로 계산하고, 그 차이로 구별 가치를 판정한다.
     가상 관측은 조건 수준 재평가(core.reevaluate_conditions — 같은 기준 평가기, 원 장부·원 기록 불변)만 쓴다.
방식(비교용, 같은 입력):
  D0  기존 differential.distinguishing_items(대안 질환의 미확인 기준 조건 나열)
  D1  양방향 논리: 기준 논리·기각 조합·지침 의심 계기·출처 있는 '두 질환 모두 양성 가능' 지식(knowledge/cross_findings.yaml)·B19 표현형 관계
  D2  통계적 구별력만: 실제 기록(B19 sc_lik, MIMIC 퇴원 기록 HPI·ROS '명시적 있음/없음') 질환 쌍 비율과 Katz 95% 구간 — 증상 관측만.
      검사·영상은 통계 없음(시행 선택 편향 — LabLik 는 '검사 시행 조건부'라 쓰지 않음). 퇴원 기록 통계를 현재 시점 환자별 임상 우도비로 쓰지 않음.
  D3  D1 먼저(제약), D1 이 구별 못 하는 증상에만 D2 를 '통계상 차이'로 덧붙이고 우선순위의 마지막 기준으로만 사용. D1·D2 가 반대 방향이면 둘 다 표시.
구별 유형(관측 × 질환 쌍, 여러 개 가능): COMMON_SUPPORT · FAVORS_CURRENT · FAVORS_ALT · REFUTES_CURRENT · REFUTES_ALT ·
  BOTH_RESOLVE_LIMITED · COEXISTENCE_REVIEW · UNKNOWN_EFFECT (+ POSITIVE_IN_BOTH 제한 표시)
주의: 한 질환 지지 증가를 다른 질환 감소로 가정하지 않는다(질환마다 독립 계산). 대안 질환의 미확인 기준 조건이라는 사실만으로 구별 관측이라 하지 않는다.
"""
from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path

import yaml

from vcore import core, kbx, mds

from . import validity as V

H = Path(__file__).resolve().parents[1]
STRONG_SUPPORT = ("CRITERIA", "MET", "B19_EXACT", "GUIDELINE_TRIGGER")


@lru_cache(maxsize=1)
def cross():
    d = yaml.safe_load((H / "knowledge" / "cross_findings.yaml").read_text(encoding="utf-8"))
    out = {}
    for f in d.get("findings") or []:
        for k in f.get("match_keys") or [f["key"]]:
            out[k] = f
    return out, d.get("differentials_outside_packs") or []


@lru_cache(maxsize=1)
def leaf_key_table():
    p = H / "knowledge" / "leaf_keys.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {} if p.exists() else {}


def leaf_rule(dz, name, meta):
    """기준 조건 → (확인 정보 키, 응답→참거짓 규칙). 키를 만들 수 없으면(None, None)."""
    k = meta.get("kind")
    lk = (leaf_key_table().get(dz) or {}).get(name)
    if lk:
        return lk["key"], ("REF", "HIGH")
    if k == "CODE":
        return (f"CODE:{name}", ("BOOL",)) if str(name).startswith(("MM:", "OBS:")) else (None, None)
    if k == "OBS_CATEGORY":
        return f"CODE:{meta['code']}", ("CAT", tuple(meta.get("match") or ()), tuple(meta.get("uncertain") or ()), tuple(meta.get("known") or ()))
    if k == "OBS_THRESHOLD":
        return f"CODE:{meta['code']}", ("NUM", meta["op"], meta["value"])
    if k == "LAB_THRESHOLD":
        return f"LAB:{meta['concept']}", ("NUM", meta["op"], meta["value"])
    if k == "LAB_REF":
        return f"LAB:{meta['concept']}", ("REF", meta.get("direction", "HIGH"))
    if k == "LAB_REF_ANY":
        cs = sorted(meta.get("concepts") or ([meta["concept"]] if meta.get("concept") else []))
        return ("LAB:" + "|".join(cs), ("REF", meta.get("direction", "HIGH"))) if cs else (None, None)
    if k == "SERIAL_CHANGE_ASSERTED":
        return (f"CODE:{meta['assert_code']}", ("BOOL",)) if meta.get("assert_code") else (None, None)
    return None, None


def _num_truth(op, th, v):
    if op == "range_incl":
        return "T" if th[0] <= v <= th[1] else "F"
    return "T" if {"<": v < th, "<=": v <= th, ">": v > th, ">=": v >= th}[op] else "F"


def truth(rule, ans):
    if ans == "UNKNOWN":
        return None
    t = rule[0]
    if t == "BOOL":
        return {"PRESENT": "T", "ABSENT": "F"}.get(ans)
    if t == "CAT":
        return "T" if ans in rule[1] else ("U" if ans in rule[2] else "F")
    if t == "NUM":
        return _num_truth(rule[1], rule[2], ans) if isinstance(ans, (int, float)) else None
    if t == "REF":
        if ans == "NORMAL":
            return "F"
        return "T" if (ans == "ABNORMAL_HIGH" and rule[1] == "HIGH") or (ans == "ABNORMAL_LOW" and rule[1] == "LOW") else ("F" if ans.startswith("ABNORMAL") else None)
    return None


def answers_for(rules):
    """같은 키에 걸린 규칙들 → 가능한 응답 집합(수치 = 경계 사이 대표값, 임의 확률 없음)."""
    kinds = {r[0] for r in rules}
    out = []
    if "BOOL" in kinds:
        out += ["PRESENT", "ABSENT"]
    if "CAT" in kinds:
        vals = []
        for r in rules:
            if r[0] == "CAT":
                vals += list(r[3] or ()) + list(r[1]) + list(r[2])
        out += list(dict.fromkeys(vals))
    if "REF" in kinds:
        out += ["ABNORMAL_HIGH", "NORMAL"] + (["ABNORMAL_LOW"] if any(r[0] == "REF" and r[1] == "LOW" for r in rules) else [])
    if "NUM" in kinds and "REF" not in kinds:
        th = sorted({x for r in rules if r[0] == "NUM" for x in (r[2] if isinstance(r[2], (list, tuple)) else [r[2]])})
        reps = [th[0] - 1] + [(a + b) / 2 for a, b in zip(th, th[1:])] + [th[-1] + 1] if th else []
        out += [round(x, 3) for x in reps]
    return list(dict.fromkeys(out)) + ["UNKNOWN"]


def positive_answer(key, ans):
    f = cross()[0].get(key)
    if not f:
        return False
    if f.get("positive_answers"):
        return ans in f["positive_answers"]
    return ans in ("ABNORMAL_HIGH", "PRESENT")


# ---------------- 질환별 장부·효과 ----------------
def _disease_entry(case, led, dz, packs):
    """현재 판단 또는 대안 질환 1개 → {dz, cid, pack, led, leaves{name: meta}, keys{key: [(leaf, rule)]}}."""
    from . import differential as DF
    is_pack = dz in packs
    if is_pack:
        L = led if ((led.get("criteria") or [{}])[0].get("disease") == dz) else DF._alt_ledger(case, led, dz)[1]
        pk = packs[dz]
        leaves = {}
        for which in ("criteria", "refuting"):
            if pk.get(which):
                leaves.update(mds.build_tree(pk, which)[1])
        keys = {}
        for n, m in leaves.items():
            m = dict((pk.get("findings") or {}).get(n) or {}, **{kk: vv for kk, vv in m.items() if vv is not None})   # build_tree 메타에 없는 필드(concepts 등)는 원 정의에서
            k, r = leaf_rule(dz, n, m)
            if k:
                keys.setdefault(k, []).append((n, r))
        cid = DF.pack_cid(dz)
    else:
        L, pk, leaves, keys, cid = None, None, {}, {}, dz
    return {"dz": dz, "cid": cid, "pack": pk, "led": L, "leaves": leaves, "keys": keys}


def _crit(L):
    c = (L.get("criteria") or [{}])[0] if L else {}
    ce = c.get("criteria_eval") or {}
    sat = ce.get("sat_min_cardinality") or []
    return {"state": c.get("state"), "refuted": bool(c.get("refuted")), "min_remaining": (min(len(p) for p in sat) if sat else (0 if c.get("state") == "MET" else None)),
            "leaf_T": {k for k, v in (ce.get("leaves") or {}).items() if v.get("status") == "T"}}


def _eval_after(E, overrides):
    if not E["led"] or not overrides:
        return _crit(E["led"]) if E["led"] else None
    res = core.reevaluate_conditions(E["led"], overrides)
    c = res[0] if res else {}
    ce = c.get("criteria_eval") or {}
    sat = ce.get("sat_min_cardinality") or []
    return {"state": c.get("state"), "refuted": bool(c.get("refuted")), "min_remaining": (min(len(p) for p in sat) if sat else (0 if c.get("state") == "MET" else None)),
            "leaf_T": {k for k, v in (ce.get("leaves") or {}).items() if v.get("status") == "T"}}


def effect(E, key, ans, crit_names_ctx):
    """관측 키 = 응답 ans 를 질환 E 에 적용한 효과(질환마다 독립)."""
    before = _crit(E["led"]) if E["led"] else None
    ov = {}
    for leaf, rule in E["keys"].get(key, []):
        t = truth(rule, ans)
        if t is not None:
            ov[leaf] = t
    after = _eval_after(E, ov) if ov else before
    sup, ref, res, why = None, False, False, []
    crit_names, ctx = crit_names_ctx.get(E["dz"], (set(), set()))
    if before and after:
        newT = {k for k, v in ov.items() if v == "T" and k in crit_names and k not in ctx}
        if after["state"] == "MET" and before["state"] != "MET":
            sup = "MET"
            why.append("진단 기준 충족으로 바뀜")
        elif newT:
            sup = "CRITERIA"
            why.append(f"기준 조건 충족: {sorted(newT)}")
        if after["refuted"] and not before["refuted"]:
            ref = True
            why.append("지침 기각 조합 충족")
        if after["state"] == "NOT_MET" and before["state"] not in ("NOT_MET",):
            ref = True
            why.append("진단 기준 불충족 확정(배제 근거 아님 — 기준 경로 소멸)")
        if after["state"] in ("MET", "NOT_MET") and before["state"] == "UNDETERMINED" or (
                before["min_remaining"] is not None and after["min_remaining"] is not None and after["min_remaining"] < before["min_remaining"]):
            res = True
    # 지침 의심 계기(compatible) — 비특이 지지
    if E["pack"] and key.startswith("CODE:") and ans == "PRESENT":
        code = key[5:]
        if any(x.get("literal") == code for x in E["pack"].get("compatible") or []):
            sup = sup or "GUIDELINE_TRIGGER"
            why.append("지침 의심 계기(비특이)")
    # B19 표현형 관계(증상 cid 키)
    if key.startswith("CID:") and E["cid"] and curated_symptoms(E["cid"]) == 0:
        why.append("이 질환의 B19 증상 지식이 문헌 공출현뿐(선별 표현형 관계 0) — 관계 없음을 '없음'으로 해석 불가")
        return {"support": None, "refute": False, "resolve": False, "why": why, "knowledge_gap": True,
                "criteria": (before or {}).get("state"), "criteria_after": (after or {}).get("state"),
                "min_remaining": (before or {}).get("min_remaining"), "min_remaining_after": (after or {}).get("min_remaining"), "overrides": ov}
    if key.startswith("CID:") and E["cid"]:
        f = key[4:]
        rels = kbx.relations(E["cid"], f)
        ph = [r for r in rels if r["kind"] in kbx.PHENO_KINDS]
        ng = [r for r in rels if r["kind"] in kbx.NEG_KINDS and r["match"] == "EXACT"]
        if ans == "PRESENT":
            if ng and not [r for r in ph if r["match"] == "EXACT"]:
                ref = True
                why.append("B19 '없음' 관계")
            elif [r for r in ph if r["match"] == "EXACT"]:
                sup = sup or "B19_EXACT"
                why.append("B19 표현형 관계(직접)")
            elif ph:
                sup = sup or "B19_HIER"
                why.append("B19 표현형 관계(상·하위)")
    # 출처 있는 '양성 가능' 지식 — 기준 조건이 아니어도 그 질환에서 양성일 수 있음(비특이 지지, 구별력 제한 표시용)
    cf = cross()[0].get(key)
    if cf and positive_answer(key, ans) and E["dz"] in (cf.get("positive_in") or []):
        if sup is None:
            sup = "SHARED_POSITIVE"
        why.append(f"출처상 이 질환에서도 양성 가능({cf['sources'][0]['id']})")
    return {"support": sup, "refute": ref, "resolve": res, "why": why,
            "criteria": (before or {}).get("state"), "criteria_after": (after or {}).get("state"),
            "min_remaining": (before or {}).get("min_remaining"), "min_remaining_after": (after or {}).get("min_remaining"),
            "overrides": ov}


@lru_cache(maxsize=4096)
def curated_symptoms(dcid):
    """질환의 B19 선별 표현형 관계(문헌 공출현 제외) 중 증상·징후(T184) 수 — 0 이면 증상 관계 '없음'을 해석할 근거가 없음."""
    from . import differential as DF
    prof = DF._K().disease_profile(dcid)
    return sum(1 for f, rels in prof.items() if any(r["kind"] in kbx.PHENO_KINDS for r in rels) and "T184" in kbx.tuis(f))


def classify_pair(eff_A, eff_B, key, alt_role):
    """같은 키의 응답별 효과(현재 A, 대안 B) → 구별 유형 집합·구별 강도·현재 판단 해결 여부."""
    labels, strong, limited = set(), False, False
    any_eff = False
    if any(e.get("knowledge_gap") for e in list(eff_A.values()) + list(eff_B.values())):
        return {"labels": ["UNKNOWN_EFFECT", "KNOWLEDGE_GAP"], "discrimination": "NONE",
                "resolves_current": False}
    for ans, (a, b) in ((k, (eff_A[k], eff_B[k])) for k in eff_A if k != "UNKNOWN"):
        sa, sb = a["support"], b["support"]
        ra, rb = a["refute"], b["refute"]
        any_eff |= bool(sa or sb or ra or rb or a["resolve"] or b["resolve"])
        sA, sB = sa in STRONG_SUPPORT, sb in STRONG_SUPPORT
        if sA and not sB:
            labels.add("FAVORS_CURRENT")
            (limited := True) if sb else (strong := True)
        if sB and not sA:
            labels.add("FAVORS_ALT")
            if sa:   # 현재 질환도 이 결과에서 (비특이·출처상) 양성 가능
                limited = True
                labels.add("POSITIVE_IN_BOTH")
            else:
                strong = True
        if sa and sb and not (sA ^ sB):
            labels.add("COMMON_SUPPORT")
            if sa == "SHARED_POSITIVE" or sb == "SHARED_POSITIVE":
                labels.add("POSITIVE_IN_BOTH")
        if ra and not rb:
            labels.add("REFUTES_CURRENT")
            strong = True
        if rb and not ra:
            labels.add("REFUTES_ALT")
            strong = True
        if (sa and not sb and not sA) or (sb and not sa and not sB):
            labels.add("NONSPECIFIC_ONE_SIDE")   # 비특이·출처상 양성 가능만 한쪽 — 구별 근거 아님(다른 쪽 '양성 불가'의 출처 없음)
            limited = True
        if a["resolve"] and b["resolve"] and not (sA ^ sB) and not (ra ^ rb):
            labels.add("BOTH_RESOLVE_LIMITED")
            limited = True
    if alt_role == "B_COMORBIDITY_REVIEW" and labels & {"FAVORS_ALT", "REFUTES_ALT"} and not labels & {"FAVORS_CURRENT", "REFUTES_CURRENT"}:
        labels.add("COEXISTENCE_REVIEW")
    if not any_eff:
        labels.add("UNKNOWN_EFFECT")
    resolves_current = any(eff_A[k]["resolve"] or eff_A[k]["support"] in ("MET",) or eff_A[k]["refute"] for k in eff_A if k != "UNKNOWN")
    disc = "STRONG" if strong else ("LIMITED" if (limited or labels & {"COMMON_SUPPORT", "BOTH_RESOLVE_LIMITED"}) else "NONE")
    return {"labels": sorted(labels), "discrimination": disc, "resolves_current": resolves_current}


def d2_stat(cur_cid, alt_cid, key):
    """D2: 증상 키에서만 질환 쌍 실제 기록 비율(P(있음|현재)/P(있음|대안)) — 구간이 1을 포함하면 차이 없음."""
    if not key.startswith("CID:") or not cur_cid or not alt_cid:
        return {"status": "NO_STATISTICS", "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음" if not key.startswith("CID:") else "질환 개념 없음"}
    pr = V.pair_lr(cur_cid, alt_cid, key[4:])
    if not pr:
        return {"status": "NO_STATISTICS", "why": "표본 부족 또는 기록 없음"}
    lo, hi = pr["ci"]
    lab = "FAVORS_CURRENT" if lo > 1 else ("FAVORS_ALT" if hi < 1 else "NO_DIFFERENCE")
    return {"status": lab, "ratio_current_over_alt": pr["ratio"], "ci": pr["ci"], "n": pr["n"],
            "caveat": "퇴원 기록 HPI·ROS 의 명시적 있음/없음 비율 — 현재 진료 시점 환자별 우도비 아님"}


def candidate_keys(case, led, entries, max_cid=4):
    """구별 후보 확인 정보 키: 현재·대안 지식 묶음의 미확인 기준·기각 조건 + 출처 공통 소견 키 + B19 지식 차이 증상(문진 가능 T184)."""
    from . import differential as DF
    known_codes = {o["code"] for o in ((led.get("criteria_run") or {}).get("request") or {}).get("observations", [])}
    known_labs = set()
    for lab in ((led.get("criteria_run") or {}).get("request") or {}).get("labs", []):
        known_labs |= set(mds.concept_of_short(lab["test"]))
    known_cids = {o.get("cid") for o in led["E_trace"]["observations"] if o.get("cid")}
    pending_tests = {o.get("b09_test") for o in led["V_validated"]["pending"] if o.get("b09_test")}
    pending_concepts = set().union(*[mds.concept_of_short(s) for s in pending_tests]) if pending_tests else set()

    def status(key):
        if key.startswith("CODE:") and key[5:] in known_codes:
            return "KNOWN"
        if key.startswith("LAB:"):
            cs = set(key[4:].split("|"))
            if cs & known_labs:
                return "KNOWN"
            if cs & pending_concepts:
                return "PENDING"
        if key.startswith("CID:") and key[4:] in known_cids:
            return "KNOWN"
        return "UNOBSERVED"
    keys = {}
    for E in entries:
        if not E["led"]:
            continue
        st = {k: v["status"] for k, v in (((E["led"].get("criteria") or [{}])[0].get("criteria_eval") or {}).get("leaves") or {}).items()}
        st.update({k: v["status"] for k, v in (((E["led"].get("criteria") or [{}])[0].get("refuting_eval") or {}).get("leaves") or {}).items()})
        for key, lst in E["keys"].items():
            if any(st.get(leaf, "U") in ("U", "C") for leaf, _r in lst):
                keys.setdefault(key, set()).add(E["dz"])
    for k, f in cross()[0].items():
        if set(f.get("positive_in") or []) & {E["dz"] for E in entries}:
            if any(k in E["keys"] for E in entries):
                keys.setdefault(k, set()).add("CROSS")
    cur = entries[0]
    if cur["cid"]:
        K = DF._K()
        prof_c = K.disease_profile(cur["cid"])
        for E in entries[1:]:
            if not E["cid"]:
                continue
            prof_a = K.disease_profile(E["cid"])
            got = 0
            for f in sorted(set(prof_a) | set(prof_c), key=lambda x: kbx.name(x) or x):
                if got >= max_cid:
                    break
                if f in known_cids or not DF._askable_finding(f):
                    continue
                pa = [r for r in prof_a.get(f, ()) if r["kind"] in kbx.PHENO_KINDS]
                pc = [r for r in prof_c.get(f, ()) if r["kind"] in kbx.PHENO_KINDS]
                if bool(pa) != bool(pc):
                    keys.setdefault(f"CID:{f}", set()).add(E["dz"])
                    got += 1
    return {k: {"sources": sorted(v), "status": status(k)} for k, v in keys.items() if status(k) != "KNOWN"}


def analyze(case, led, alts, max_alts=6):
    """현재 판단(led) + 대안 목록(differential.compare 출력) → 확인 정보 키별·대안별 양방향 효과·구별 유형(D1·D2·D3)."""
    from .pipeline import packs
    P = packs()
    cur_dz = ((led.get("criteria") or [{}])[0]).get("disease")
    if not cur_dz:
        return {"status": "NO_CURRENT_PACK", "items": [], "pairs": []}
    alts = [a for a in alts if a.get("role") in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")][:max_alts]
    entries = [_disease_entry(case, led, cur_dz, P)] + [_disease_entry(case, led, a["disease"], P) for a in alts]
    role = {a["disease"]: a["role"] for a in alts}
    ctxmap = {}
    for E in entries:
        if E["pack"]:
            cn = set(mds.leaf_names(mds.build_tree(E["pack"], "criteria")[0]))
            ctxmap[E["dz"]] = (cn, V.leaf_roles().get(E["dz"], set()))
    keys = candidate_keys(case, led, entries)
    items = []
    for key, meta in sorted(keys.items()):
        rules = [r for E in entries for _l, r in E["keys"].get(key, [])] or [("BOOL",)]
        ans = answers_for(rules)
        eff = {E["dz"]: {a: effect(E, key, a, ctxmap) for a in ans} for E in entries}
        pairs = []
        for E in entries[1:]:
            c = classify_pair(eff[cur_dz], eff[E["dz"]], key, role.get(E["dz"]))
            d2 = d2_stat(entries[0]["cid"], E["cid"], key)
            d3 = dict(c)
            if d2["status"] in ("FAVORS_CURRENT", "FAVORS_ALT"):
                if set(c["labels"]) <= {"COMMON_SUPPORT", "UNKNOWN_EFFECT", "POSITIVE_IN_BOTH"}:
                    d3 = dict(c, labels=sorted(set(c["labels"]) | {"STAT_" + d2["status"]}), discrimination="STAT_ONLY")
                elif ("FAVORS_CURRENT" in c["labels"] and d2["status"] == "FAVORS_ALT") or ("FAVORS_ALT" in c["labels"] and d2["status"] == "FAVORS_CURRENT"):
                    d3 = dict(c, labels=sorted(set(c["labels"]) | {"LOGIC_STAT_CONFLICT"}))
            pairs.append({"alt": E["dz"], "role": role.get(E["dz"]), "D1": c, "D2": d2, "D3": d3})
        items.append({"key": key, "status": meta["status"], "from": meta["sources"], "answers": ans,
                      "effects": {dz: {str(a): {k: v for k, v in e.items() if k != "overrides"} for a, e in d.items()} for dz, d in eff.items()},
                      "pairs": pairs, "resolves_current": any(p["D1"]["resolves_current"] for p in pairs) if pairs else
                      any(e["resolve"] or e["refute"] or e["support"] == "MET" for a, e in eff[cur_dz].items() if a != "UNKNOWN")})
    return {"status": "OK", "current": cur_dz, "alternatives": [E["dz"] for E in entries[1:]], "items": items}


def d0_items(case, led, states, alts):
    """D0: 기존 방식 출력(대안 질환 미확인 기준 조건) — 비교용."""
    from . import differential as DF
    return DF.distinguishing_items(case, led, states, alts)

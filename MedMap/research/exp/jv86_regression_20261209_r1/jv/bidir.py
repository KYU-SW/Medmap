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
        return f"CODE:{meta['code']}", ("NUM", meta["op"], meta["value"], tuple(meta["valid"]) if meta.get("valid") else None)
    if k == "LAB_THRESHOLD":
        return f"LAB:{meta['concept']}", ("NUM", meta["op"], meta["value"], tuple(meta["valid"]) if meta.get("valid") else (0.0, None))
    if k == "LAB_REF":
        return f"LAB:{meta['concept']}", ("REF", meta.get("direction", "HIGH"))
    if k == "LAB_REF_ANY":
        cs = sorted(meta.get("concepts") or ([meta["concept"]] if meta.get("concept") else []))
        return ("LAB:" + "|".join(cs), ("REF", meta.get("direction", "HIGH"))) if cs else (None, None)
    if k == "SERIAL_CHANGE_ASSERTED":
        return (f"CODE:{meta['assert_code']}", ("BOOL",)) if meta.get("assert_code") else (None, None)
    return None, None


def _num_truth(op, th, v):
    return "T" if mds.num_cmp(v, op, th) else "F"   # 85회차: 공통 수치 조건 함수(진단 기준 평가기와 같은 의미)


def _ans_num(ans):
    if isinstance(ans, tuple) and ans and ans[0] == "NUMREF":
        return ans[1]
    return ans if isinstance(ans, (int, float)) and not isinstance(ans, bool) else None


def _ans_flag(ans):
    if isinstance(ans, tuple) and ans and ans[0] == "NUMREF":
        return ans[2]
    return ans if isinstance(ans, str) else None


def truth(rule, ans):
    """응답 → 조건 참(T)·거짓(F)·불확실(U)·미정(None). 85회차: 수치+참고범위 결합 응답('NUMREF', 값, 판정)을 각 규칙에 맞게 해석."""
    if ans == "UNKNOWN":
        return None
    t = rule[0]
    if t == "BOOL":
        return {"PRESENT": "T", "ABSENT": "F"}.get(ans) if isinstance(ans, str) else None
    if t == "CAT":
        if not isinstance(ans, str):
            return None
        return "T" if ans in rule[1] else ("U" if ans in rule[2] else "F")
    if t == "NUM":
        v = _ans_num(ans)
        return _num_truth(rule[1], rule[2], v) if v is not None else None
    if t == "REF":
        f = _ans_flag(ans)
        if f is None:
            return None
        if f == "NORMAL":
            return "F"
        return "T" if (f == "ABNORMAL_HIGH" and rule[1] == "HIGH") or (f == "ABNORMAL_LOW" and rule[1] == "LOW") else ("F" if f.startswith("ABNORMAL") else None)
    return None


def num_valid(rules):
    """수치 규칙들의 가능 값 범위(교집합). 지식 묶음 valid 가 없으면 검사 수치는 0 이상만(음수 검사값 생성 금지), 그 밖은 제한 없음."""
    lo, hi = None, None
    for r in rules:
        if r[0] == "NUM" and len(r) > 3 and r[3]:
            a, b = r[3]
            lo = a if lo is None or (a is not None and a > lo) else lo
            hi = b if hi is None or (b is not None and b < hi) else hi
    return (lo, hi) if (lo is not None or hi is not None) else None


def answers_for(rules, valid=None):
    """같은 키에 걸린 규칙들 → 가능한 응답 집합(임의 확률 없음).
    85회차(4-6): 수치 = 모든 임계값의 경계점 + 경계 사이·양 끝 구간 대표값(공통 num_partition, valid 범위 밖 생성 금지).
    수치 조건과 참고범위(REF) 조건이 같은 키에 함께 있으면 ('NUMREF', 값, 판정) 결합 응답으로 모든 조합을 만든다
    (참고범위는 검사실마다 달라 값만으로 판정을 정할 수 없음 — 조합을 지우지 않음)."""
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
    flags = []
    if "REF" in kinds:
        flags = ["ABNORMAL_HIGH", "NORMAL"] + (["ABNORMAL_LOW"] if any(r[0] == "REF" and r[1] == "LOW" for r in rules) else [])
    nums = []
    if "NUM" in kinds:
        nums = [x["value"] for x in mds.num_partition([(r[1], r[2]) for r in rules if r[0] == "NUM"], valid)]
    if nums and flags:
        out += [("NUMREF", v, f) for v in nums for f in flags]
    else:
        out += flags + nums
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


def relation_known(E, key):
    """85회차(4-2·규칙 B): 이 질환의 지식이 이 관측 키를 다루는가(기준·기각 조건 · 지침 의심 계기 · 출처 공통 양성 · B19 선별 관계 · 출처 구별 지식).
    False = '관계 미확인'(관련 없음이 아님 — 반대 근거로 쓰지 않는다)."""
    if key in E["keys"]:
        return True
    if E["pack"] and key.startswith("CODE:") and any(x.get("literal") == key[5:] for x in E["pack"].get("compatible") or []):
        return True
    cf = cross()[0].get(key)
    if cf and E["dz"] in (cf.get("positive_in") or []):
        return True
    if any(E["dz"] in (d["target"], d["comparator"]) for d in discriminators().get(key, [])):
        return True
    if key.startswith("CID:") and E["cid"]:
        return any(r["kind"] in kbx.PHENO_KINDS or r["kind"] in kbx.NEG_KINDS for r in kbx.relations(E["cid"], key[4:]))
    return False


def effect(E, key, ans, crit_names_ctx):
    """관측 키 = 응답 ans 를 질환 E 에 적용한 효과(질환마다 독립).
    85회차(4-1): 의미가 다른 상태를 서로 다른 필드로 분리한다 —
      support/support_class  : 지지(DIRECT_CRITERION 진단 기준 조건 충족 · SUSPICION_TRIGGER 지침 의심 계기 · GENERAL_ASSOCIATION B19 표현형 관계 · SHARED_POSITIVE 출처상 양성 가능)
      transition             : 진단 기준 전이(CONDITION_NOT_MET 특정 조건 불충족 · PATH_ELIMINATED 진단 경로 소멸 · CRITERIA_NOT_MET 전체 기준 불충족) — 반박·배제 아님
      exclude                : 출처가 확인된 기각(배제) 조합 충족(지식 묶음 refuting)
      med_refute             : 질환을 약화하는 의학적 반박 근거(B19 선별 '없음' 관계 — 출처 관계)
      refute                 : exclude 또는 med_refute(하위 호환 — 기준 불충족만으로는 절대 True 가 아님)
      relation_known         : 이 질환 지식이 이 관측을 다루는가(False = 관계 미확인)"""
    before = _crit(E["led"]) if E["led"] else None
    ov = {}
    for leaf, rule in E["keys"].get(key, []):
        t = truth(rule, ans)
        if t is not None:
            ov[leaf] = t
    after = _eval_after(E, ov) if ov else before
    sup, sclass, excl, mref, res, why, trans = None, None, False, False, False, [], []
    crit_names, ctx = crit_names_ctx.get(E["dz"], (set(), set()))
    if before and after:
        newT = {k for k, v in ov.items() if v == "T" and k in crit_names and k not in ctx}
        newF = {k for k, v in ov.items() if v == "F" and k in crit_names}
        if after["state"] == "MET" and before["state"] != "MET":
            sup, sclass = "MET", "DIRECT_CRITERION"
            why.append("진단 기준 충족으로 바뀜")
        elif newT:
            sup, sclass = "CRITERIA", "DIRECT_CRITERION"
            why.append(f"기준 조건 충족: {sorted(newT)}")
        if after["refuted"] and not before["refuted"]:
            excl = True
            why.append("출처 기각(배제) 조합 충족")
        if newF:
            trans.append("CONDITION_NOT_MET")
            why.append(f"기준 조건 불충족: {sorted(newF)}(배제 근거 아님)")
        if before["min_remaining"] is not None and after["min_remaining"] is None and after["state"] != "MET":
            trans.append("PATH_ELIMINATED")
        if after["state"] == "NOT_MET" and before["state"] != "NOT_MET":
            trans.append("CRITERIA_NOT_MET")
            why.append("진단 기준 불충족 확정(질환 배제 아님 — 기준 경로 소멸)")
        if after["state"] in ("MET", "NOT_MET") and before["state"] == "UNDETERMINED" or (
                before["min_remaining"] is not None and after["min_remaining"] is not None and after["min_remaining"] < before["min_remaining"]):
            res = True
    if E["pack"] and key.startswith("CODE:") and ans == "PRESENT":
        code = key[5:]
        if any(x.get("literal") == code for x in E["pack"].get("compatible") or []):
            if sup is None:
                sup, sclass = "GUIDELINE_TRIGGER", "SUSPICION_TRIGGER"
            why.append("지침 의심 계기(비특이 — 확정 근거 아님)")
    rk = relation_known(E, key)
    base = {"criteria": (before or {}).get("state"), "criteria_after": (after or {}).get("state"),
            "min_remaining": (before or {}).get("min_remaining"), "min_remaining_after": (after or {}).get("min_remaining"), "overrides": ov}
    if key.startswith("CID:") and E["cid"] and curated_symptoms(E["cid"]) == 0:
        why.append("이 질환의 B19 증상 지식이 문헌 공출현뿐(선별 표현형 관계 0) — 관계 없음을 '없음'으로 해석 불가")
        return dict(base, support=None, support_class=None, transition=trans, exclude=False, med_refute=False, refute=False,
                    resolve=False, why=why, knowledge_gap=True, relation_known=False)
    if key.startswith("CID:") and E["cid"]:
        f = key[4:]
        rels = kbx.relations(E["cid"], f)
        ph = [r for r in rels if r["kind"] in kbx.PHENO_KINDS]
        ng = [r for r in rels if r["kind"] in kbx.NEG_KINDS and r["match"] == "EXACT"]
        if ans == "PRESENT":
            if ng and not [r for r in ph if r["match"] == "EXACT"]:
                mref = True
                why.append("B19 선별 '없음' 관계(의학적 반박 — 배제 아님)")
            elif [r for r in ph if r["match"] == "EXACT"]:
                if sup is None:
                    sup, sclass = "B19_EXACT", "GENERAL_ASSOCIATION"
                why.append("B19 표현형 관계(직접) — 일반 관련성")
            elif ph:
                if sup is None:
                    sup, sclass = "B19_HIER", "GENERAL_ASSOCIATION"
                why.append("B19 표현형 관계(상·하위) — 일반 관련성")
    cf = cross()[0].get(key)
    if cf and positive_answer(key, ans) and E["dz"] in (cf.get("positive_in") or []):
        if sup is None:
            sup, sclass = "SHARED_POSITIVE", "SHARED_POSITIVE"
        why.append(f"출처상 이 질환에서도 양성 가능({cf['sources'][0]['id']})")
    return dict(base, support=sup, support_class=sclass, transition=trans, exclude=excl, med_refute=mref, refute=bool(excl or mref),
                resolve=res, why=why, relation_known=rk)


@lru_cache(maxsize=4096)
def curated_symptoms(dcid):
    """질환의 B19 선별 표현형 관계(문헌 공출현 제외) 중 증상·징후(T184) 수 — 0 이면 증상 관계 '없음'을 해석할 근거가 없음."""
    from . import differential as DF
    prof = DF._K().disease_profile(dcid)
    return sum(1 for f, rels in prof.items() if any(r["kind"] in kbx.PHENO_KINDS for r in rels) and "T184" in kbx.tuis(f))


@lru_cache(maxsize=1)
def discriminators():
    """85회차(지시 6·7): 출처가 확인된 질환 쌍 구별 지식(knowledge/discriminators.yaml). key → 항목 목록.
    항목: target(지지 방향 질환) · comparator(비교 질환) · key · answers(이 응답일 때) · direction(FAVORS_TARGET/AGAINST_TARGET) · applicability · source · limits."""
    p = H / "knowledge" / "discriminators.yaml"
    d = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    out = {}
    for x in d.get("discriminators") or []:
        for k in x.get("match_keys") or [x["key"]]:
            out.setdefault(k, []).append(x)
    return out


@lru_cache(maxsize=1)
def differential_tools():
    """출처 지침이 '혼동 질환 확인 수단'으로 명시한 검사(결과 방향 없음). (target, comparator, key) 목록."""
    p = H / "knowledge" / "discriminators.yaml"
    d = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    return [dict(x, key=k) for x in d.get("differential_tools") or [] for k in x.get("keys") or []]


def _tool(cur, alt, key):
    """이 키가 (cur, alt) 쌍의 지침 명시 감별 확인 수단인가 → (평가 대상 질환, 항목) 또는 None. 쌍 순서와 무관(평가 대상 = 출처의 comparator)."""
    for x in differential_tools():
        if x["key"] == key and {x["target"], x["comparator"]} == {cur, alt}:
            return x["comparator"], x
    return None


def _verified(cur, alt, key, ans):
    """출처 구별 지식 중 이 응답에 해당하는 것 → [('CURRENT'|'ALT', 항목)]. 지식이 없으면 []."""
    out = []
    for d in discriminators().get(key, []):
        if ans not in (d.get("answers") or []):
            continue
        pair = {d["target"], d["comparator"]}
        if pair != {cur, alt}:
            continue
        fav = d["target"] if d.get("direction", "FAVORS_TARGET") == "FAVORS_TARGET" else d["comparator"]
        out.append(("CURRENT" if fav == cur else "ALT", d))
    return out


def classify_pair(eff_A, eff_B, key, alt_role, cur=None, alt=None):
    """같은 키의 응답별 효과(현재 A, 대안 B) → 구별 유형 집합·구별 강도·세 가지 가치(지시 6절).
    85회차 수정(4-1·4-2):
      · 진단 기준 불충족(조건·경로·전체)은 반박·배제·구별 근거가 아니다(라벨 CRITERIA_NOT_MET_* 로만 표시).
      · 한쪽만 지지하고 다른 쪽은 관계 미확인이면 구별 효과 미확인(ALT/CURRENT_RELATION_UNKNOWN) — 강한 구별 아님.
      · 한쪽의 독립 지지(진단 기준 조건)는 *_INDEPENDENT_SUPPORT(그 질환의 판단 해결 가치) — 다른 질환과의 구별로 자동 승격하지 않음.
      · 구별 강도 STRONG = 출처 구별 지식(VERIFIED_FAVORS_*) 또는 출처 기각(배제) 조합이 한쪽에만 충족(EXCLUDES_*).
        MODERATE = 한쪽 의학적 반박(B19 선별 '없음')이고 다른 쪽은 관계가 알려져 있음. LIMITED = 공통 지지·양쪽 개별 해결. UNVERIFIED = 한쪽 지식만.
    반환: labels · discrimination · resolves_current(가치 1) · resolves_alt(가치 2) · discriminates(가치 3)."""
    labels = set()
    order = {"NONE": 0, "UNVERIFIED": 1, "LIMITED": 2, "MODERATE": 3, "STRONG": 4}
    disc = "NONE"

    def up(x):
        nonlocal disc
        if order[x] > order[disc]:
            disc = x
    if any(e.get("knowledge_gap") for e in list(eff_A.values()) + list(eff_B.values())):
        return {"labels": ["UNKNOWN_EFFECT", "KNOWLEDGE_GAP"], "discrimination": "NONE", "resolves_current": False, "resolves_alt": False, "discriminates": False}
    any_eff = False
    for ans in [k for k in eff_A if k != "UNKNOWN"]:
        a, b = eff_A[ans], eff_B[ans]
        ca, cb = a.get("support_class"), b.get("support_class")
        any_eff |= bool(ca or cb or a["refute"] or b["refute"] or a["resolve"] or b["resolve"] or a.get("transition") or b.get("transition"))
        for side, d in (_verified(cur, alt, key, ans) if cur and alt else []):
            labels.add(f"VERIFIED_FAVORS_{side}")
            up("STRONG")
        if a.get("exclude") and not b.get("exclude"):
            labels.add("EXCLUDES_CURRENT")
            up("STRONG")
        if b.get("exclude") and not a.get("exclude"):
            labels.add("EXCLUDES_ALT")
            up("STRONG")
        if a.get("med_refute") and not b.get("med_refute"):
            labels.add("REFUTES_CURRENT")
            up("MODERATE" if b.get("relation_known") else "UNVERIFIED")
        if b.get("med_refute") and not a.get("med_refute"):
            labels.add("REFUTES_ALT")
            up("MODERATE" if a.get("relation_known") else "UNVERIFIED")
        if "CRITERIA_NOT_MET" in (a.get("transition") or []):
            labels.add("CRITERIA_NOT_MET_CURRENT")
        if "CRITERIA_NOT_MET" in (b.get("transition") or []):
            labels.add("CRITERIA_NOT_MET_ALT")
        if ca and cb:
            labels.add("COMMON_SUPPORT")
            if "SHARED_POSITIVE" in (ca, cb) or (ca == "DIRECT_CRITERION" and cb == "DIRECT_CRITERION"):
                labels.add("POSITIVE_IN_BOTH")
            up("LIMITED")
        if ca == "DIRECT_CRITERION":
            labels.add("CURRENT_INDEPENDENT_SUPPORT")
        if cb == "DIRECT_CRITERION":
            labels.add("ALT_INDEPENDENT_SUPPORT")
        if ca and not cb:
            if not b.get("relation_known"):
                labels.add("ALT_RELATION_UNKNOWN")
            if ca != "DIRECT_CRITERION":
                labels.add("NONSPECIFIC_ONE_SIDE")
            up("UNVERIFIED")
        if cb and not ca:
            if not a.get("relation_known"):
                labels.add("CURRENT_RELATION_UNKNOWN")
            if cb != "DIRECT_CRITERION":
                labels.add("NONSPECIFIC_ONE_SIDE")
            up("UNVERIFIED")
        if a["resolve"] and b["resolve"]:
            labels.add("BOTH_RESOLVE_LIMITED")
            up("LIMITED")
    tl = _tool(cur, alt, key) if cur and alt else None
    if tl:
        evaluates_alt = tl[0] == alt
        eff = eff_B if evaluates_alt else eff_A
        if any(e["resolve"] or e.get("support_class") == "DIRECT_CRITERION" or e.get("exclude") for k, e in eff.items() if k != "UNKNOWN"):
            labels.add("GUIDELINE_DIFFERENTIAL_TOOL")   # 지침 명시 감별 확인 수단 + 실제로 그 질환 판단을 바꿈 — 결과 방향(구별 강도)은 올리지 않음
    if alt_role == "B_COMORBIDITY_REVIEW" and labels & {"ALT_INDEPENDENT_SUPPORT", "VERIFIED_FAVORS_ALT"}:
        labels.add("COEXISTENCE_REVIEW")
    if not any_eff:
        labels.add("UNKNOWN_EFFECT")
    if not (eff_A and any(e.get("relation_known") for e in eff_A.values())) and not any(e.get("relation_known") for e in eff_B.values()):
        labels.add("KNOWLEDGE_SCOPE_GAP")
    resolves_current = any(eff_A[k]["resolve"] or eff_A[k]["support"] == "MET" or eff_A[k].get("exclude") for k in eff_A if k != "UNKNOWN")
    resolves_alt = any(eff_B[k]["resolve"] or eff_B[k]["support"] == "MET" or eff_B[k].get("exclude") for k in eff_B if k != "UNKNOWN")
    return {"labels": sorted(labels), "discrimination": disc, "resolves_current": resolves_current, "resolves_alt": resolves_alt,
            "discriminates": disc in ("STRONG", "MODERATE")}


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
    # 85회차(4-4): 정식 검사 상태로 구분 — 시행됨·결과 대기만 PENDING(결과 확인), 주문·시행 대기는 ORDERED_UNVERIFIED(시행 여부 확인),
    # 미시행·취소·상태 불명은 새 검사 검토 대상(UNOBSERVED). 시행 여부가 불명확한 검사를 결과 대기로 취급하지 않는다.
    from vcore import record as REC

    def _concepts(states):
        ts = {o.get("b09_test") for o in led["V_validated"]["pending"] if o.get("b09_test") and REC.canonical_test_state(o) in states}
        return set().union(*[mds.concept_of_short(s) for s in ts]) if ts else set()
    pending_concepts = _concepts(REC.TS_RESULT_AWAITED)
    ordered_concepts = _concepts(REC.TS_ORDER_UNVERIFIED)

    def status(key):
        if key.startswith("CODE:") and key[5:] in known_codes:
            return "KNOWN"
        if key.startswith("LAB:"):
            cs = set(key[4:].split("|"))
            if cs & known_labs:
                return "KNOWN"
            if cs & pending_concepts:
                return "PENDING"
            if cs & ordered_concepts:
                return "ORDERED_UNVERIFIED"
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
        ans = answers_for(rules, num_valid(rules))
        eff = {E["dz"]: {a: effect(E, key, a, ctxmap) for a in ans} for E in entries}
        pairs = []
        for E in entries[1:]:
            c = classify_pair(eff[cur_dz], eff[E["dz"]], key, role.get(E["dz"]), cur_dz, E["dz"])
            d2 = d2_stat(entries[0]["cid"], E["cid"], key)
            d3 = dict(c)
            if d2["status"] in ("FAVORS_CURRENT", "FAVORS_ALT"):
                if not c["discriminates"]:
                    d3 = dict(c, labels=sorted(set(c["labels"]) | {"STAT_" + d2["status"]}), discrimination=c["discrimination"], stat_only=True)
                elif ("VERIFIED_FAVORS_CURRENT" in c["labels"] and d2["status"] == "FAVORS_ALT") or ("VERIFIED_FAVORS_ALT" in c["labels"] and d2["status"] == "FAVORS_CURRENT"):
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

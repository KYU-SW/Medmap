"""JV v0.2 판단 타당성 핵심 알고리즘 — A(근거 사실 정확성) · B(근거의 의학적 가치) · C(판단 단계 충분성)를 분리 계산.

입력 = vcore.core.verify 의 근거 장부(led) 하나(공통 검증 입력). 원 입력을 다시 읽지 않는다.
B 근거 가치(관측 묶음 = 근거 장부 항목 1개 = 독립 단위; 같은 개념·같은 검사 그룹 반복 기록은 1개):
  역할 출처 ① 진단 기준 지식 묶음(BASE-10B YAML, 출처 인용): 기준 조건 충족 → DIRECT_DIAGNOSTIC · 기각 조합 조건 충족 → EXCLUSION_RELEVANT ·
           compatible(지침 의심 계기, 대부분 '비특이' 명시) → NONSPECIFIC_TRIGGER · risk_factors → RISK_FACTOR · weakening → EXPLICIT_REFUTE
       ② B19 지식 관계: 직접 표현형 → GENERAL_SUPPORT · 상·하위 → INDIRECT · '없음' 관계 → EXPLICIT_REFUTE · 위험·노출 → RISK_FACTOR · 관계 없음 → UNKNOWN_RELATION
       ③ 실제 기록 통계(MIMIC-IV 퇴원 기록 HPI·ROS '명시적 있음/없음' 집계 = B19 sc_lik, 언급 없음은 분모 밖):
           LR+ = P(있음|d) / P(있음|d 아닌 입원) — 원 개수에서 직접 계산, Katz 95% 구간. 30건 미만이면 계산 안 함(None).
           한계: 기록 조건부(질문했을 때 답 확률 아님) · 퇴원 진단 라벨 · 판단 시점 입력 아님 · 여러 근거 결합(곱) 안 함(종속성 미상).
C 판단 단계 알고리즘(같은 장부·같은 B 위):
  V0  JV v0.1 상태 규칙(pipeline.states_of 'JV')
  V1  지침·판단 단계 논리 제약: 의심 = 기준 조건 일부 충족 또는 지침 의심 계기 · 확정 = 기준 충족 · 배제 = 기각 조합 충족.
      B19 일반 관계만 있으면 '관련 있음·충분성 불명'(RELATED_UNCLEAR) — 지지(SUPPORTED)로 올리지 않음.
  V2  근거 구별력(실제 기록 우도비): 의심 = LR+ 구간 하한 > 1 인 근거 존재. 확정·배제 = 사전 확률이 없어 판정 불가(HOLD).
  V3  정식 구조적 논증(일반 지식만): B19 관계를 취소 가능 규칙으로, 인용 사실을 전제로, 반대 관계를 반박으로 — grounded 수용 상태.
  V4  V1 + V2: V1 단계 논리 + 의심 근거의 특이성 표시(지침 의심 계기만 있고 구별력 근거가 없으면 D3) · B19 관계도 LR 하한 > 1 이면 의심 지지.
  V5  V1 + V3: 지침 기준·기각·의심 계기·약화·적용 제외를 규칙·예외로 하는 구조적 논증 + 의료진 인용 근거만의 논증(인용 추론 충분성) 분리.
  V6  (Claude 추천) V5 + 실제 기록 통계를 '수치 가중치'가 아니라 '추론 공격(undercut)'으로만 사용:
      B19 일반 관계 → 의심 규칙은 실제 기록에서 비연관(LR 구간이 1 포함·1 미만)이 확인되면 공격당함. 통계 없으면 공격 안 함(미확인 ≠ 반대).
확률·민감도·근거 질량을 만들지 않는다. 출력 상태는 pipeline.STATES 어휘 + RELATED_UNCLEAR.
"""
from __future__ import annotations

import math
from functools import lru_cache

from vcore import argumentation as AR
from vcore import mds

ALGOS = ["V0", "V1", "V2", "V3", "V4", "V5", "V6"]
VALUE_CLASSES = ["DIRECT_DIAGNOSTIC", "EXCLUSION_RELEVANT", "GENERAL_SUPPORT", "NONSPECIFIC_TRIGGER", "RISK_FACTOR", "INDIRECT",
                 "INTERPRETATION_CONTEXT", "EXPLICIT_REFUTE", "UNKNOWN_RELATION", "NOT_USABLE"]
MIN_N = 30   # 통계 최소 표본(B19 sc_lik 저장 기준과 같은 값 — 새 문턱 아님)
# 우도비 크기 구간 — 출처: McGee S. Simplifying likelihood ratios. J Gen Intern Med 2002;17:647-650(Jaeschke·Guyatt JAMA 1994 Users' Guides 구간과 같음):
# LR+ 1–2 거의 변화 없음(minimal) · 2–5 작음 · 5–10 중간 · >10 큼. 구간 하한(95%)으로 판정 — 'DISCRIMINATING' = 하한 ≥ 2.
LR_BANDS = [(10, "LARGE"), (5, "MODERATE"), (2, "SMALL"), (1, "MINIMAL")]
DISC_LR = 2.0


@lru_cache(maxsize=1)
def leaf_roles():
    import yaml
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "knowledge" / "leaf_roles.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return {dz: {x["leaf"] for x in (v.get("INTERPRETATION_CONTEXT") or [])} for dz, v in d.items()}


def lr_band(lo):
    for th, name in LR_BANDS:
        if lo is not None and lo >= th:
            return name
    return "NONE_OR_BELOW_1"


def discriminating(x):
    st = x.get("stat") or {}
    return bool(st.get("lr_pos_ci")) and st["lr_pos_ci"][0] >= DISC_LR


# ---------------- 실제 기록 통계 ----------------
@lru_cache(maxsize=1)
def _sc():
    import engine_b19 as E   # vcore 가 B19 엔진 경로를 sys.path 에 넣음
    s = E.SCLik()
    return s if s.ok else None


@lru_cache(maxsize=20000)
def lr_stat(dcid, fcid):
    """실제 기록 우도비(원 개수): 반환 dict 또는 None. d 아닌 입원 = 전체(ALL) − d (같은 표, 같은 정의)."""
    sc = _sc()
    if sc is None or not dcid or not fcid:
        return None
    r, a = sc._cnt(dcid, fcid), sc._cnt("ALL", fcid)
    if not r or not a:
        return None
    dp, dn = r
    ap, an = a
    op, on = ap - dp, an - dn
    n1, n2 = dp + dn, op + on
    if n1 < MIN_N or n2 < MIN_N or dp == 0 or op == 0:
        return {"n_d": n1, "n_other": n2, "lr_pos": None, "why": "표본 부족 또는 0 칸"}
    p1, p2 = dp / n1, op / n2
    lr = p1 / p2
    se = math.sqrt(1 / dp - 1 / n1 + 1 / op - 1 / n2)
    lo, hi = math.exp(math.log(lr) - 1.96 * se), math.exp(math.log(lr) + 1.96 * se)
    lrn = None
    if dn and on:
        q1, q2 = dn / n1, on / n2
        lrn = q1 / q2
    return {"n_d": n1, "n_other": n2, "p_yes_d": round(p1, 4), "p_yes_other": round(p2, 4), "lr_pos": round(lr, 3), "lr_pos_ci": [round(lo, 3), round(hi, 3)], "band_lower": lr_band(lo),
            "lr_neg": None if lrn is None else round(lrn, 3), "direction": "POSITIVE" if lo > 1 else ("NEGATIVE" if hi < 1 else "NO_CLEAR_ASSOCIATION"),
            "source": "B19 sc_lik MIMIC4_NOTE_HPI_ROS(기록 조건부, 언급 없음 제외)"}


def pair_lr(d1, d2, fcid):
    """두 질환 사이 구별력: P(있음|d1)/P(있음|d2)(같은 표·원 개수). 없으면 None."""
    sc = _sc()
    if sc is None:
        return None
    r1, r2 = sc._cnt(d1, fcid), sc._cnt(d2, fcid)
    if not r1 or not r2 or sum(r1) < MIN_N or sum(r2) < MIN_N or not r1[0] or not r2[0]:
        return None
    p1, p2 = r1[0] / sum(r1), r2[0] / sum(r2)
    se = math.sqrt(1 / r1[0] - 1 / sum(r1) + 1 / r2[0] - 1 / sum(r2))
    lr = p1 / p2
    return {"ratio": round(lr, 3), "ci": [round(math.exp(math.log(lr) - 1.96 * se), 3), round(math.exp(math.log(lr) + 1.96 * se), 3)], "n": [sum(r1), sum(r2)]}


# ---------------- 지식 묶음 역할 ----------------
def _pack(led):
    c = (led.get("criteria") or [None])[0]
    if not c or c.get("state") == "NO_CRITERIA_KNOWLEDGE" or not c.get("disease"):
        return None, c
    return mds.packs().get(c["disease"]), c


def _leaf_codes(pk, leaf):
    """기준 조건 → 그 조건을 만드는 관찰 코드·검사 개념."""
    f = (pk.get("findings") or {}).get(leaf) or {}
    out = set()
    if f.get("code"):
        out.add(("CODE", f["code"]))
    if f.get("concept"):
        out.add(("LAB", f["concept"]))
    for x in f.get("of") or []:
        if str(x).startswith(("MM:", "OBS:")):
            out.add(("CODE", x))
        else:
            out |= _leaf_codes(pk, x)
    if str(leaf).startswith(("MM:", "OBS:")):
        out.add(("CODE", leaf))
    return out


def _oids_for(led, key):
    info = (led.get("criteria_run") or {}).get("info") or {}
    kind, name = key
    if kind == "CODE":
        return set(info.get("code_sources", {}).get(name, []))
    shorts = [s for s in mds.lab_short_to_loinc() if name in mds.concept_of_short(s)]
    return {m for s in shorts for m in info.get("lab_sources", {}).get(s, [])}


def _present_codes(led):
    req = (led.get("criteria_run") or {}).get("request") or {}
    return {o["code"]: o["status"] for o in req.get("observations", [])}


def evidence_values(led, lstates):
    """B: 근거 장부 항목(관측 묶음)별 가치 분류. 반환 [{eid, name, oids, b19, roles, value_class, stat, independent_unit}]."""
    pk, crit = _pack(led)
    dcid = led["A_judgment"].get("disease_cid")
    present = _present_codes(led)
    role_oids = {}   # oid → set(role)
    leaf_of = {}
    if pk:
        crit_names = set(mds.leaf_names(mds.build_tree(pk, "criteria")[0]))
        ref_names = set(mds.leaf_names(mds.build_tree(pk, "refuting")[0])) if pk.get("refuting") else set()
        ctx = leaf_roles().get(pk["disease"], set())
        for leaf, st in (lstates or {}).items():
            if st != "T":
                continue
            role = "INTERPRETATION_CONTEXT" if leaf in ctx else ("DIRECT_DIAGNOSTIC" if leaf in crit_names else ("EXCLUSION_RELEVANT" if leaf in ref_names else None))
            if not role:
                continue
            for key in _leaf_codes(pk, leaf):
                for m in _oids_for(led, key):
                    role_oids.setdefault(m, set()).add(role)
                    if role != "INTERPRETATION_CONTEXT":
                        leaf_of.setdefault(m, set()).add(leaf)
        for grp, role in (("compatible", "NONSPECIFIC_TRIGGER"), ("risk_factors", "RISK_FACTOR")):
            for x in pk.get(grp) or []:
                if present.get(x["literal"]) == "PRESENT":
                    for m in _oids_for(led, ("CODE", x["literal"])):
                        role_oids.setdefault(m, set()).add(role)
        for w in pk.get("weakening") or []:
            lits = w.get("all_of") or []
            if lits and all(present.get(x) == "PRESENT" for x in lits):
                for x in lits:
                    for m in _oids_for(led, ("CODE", x)):
                        role_oids.setdefault(m, set()).add("EXPLICIT_REFUTE")
    out = []
    C = led["C_independent_evidence"]
    for cat, items in C.items():
        for e in items:
            if e.get("time_status") not in ("AVAILABLE_AT_JUDGMENT", "HYPOTHETICAL"):
                continue
            oids = set(e.get("observation_ids") or [])
            roles = set().union(*[role_oids.get(m, set()) for m in oids]) if oids else set()
            b19 = {"DIRECT_SUPPORT": "GENERAL_SUPPORT", "INDIRECT_SUPPORT": "INDIRECT", "EXPLICIT_OPPOSE": "EXPLICIT_REFUTE",
                   "RISK_OR_AUXILIARY": "RISK_FACTOR" if e.get("obs_type") not in ("lab", "test") else "UNKNOWN_RELATION",
                   "RELATION_UNCONFIRMED": "UNKNOWN_RELATION", "NOT_COMPARABLE": "NOT_USABLE", "KNOWLEDGE_MISSING": "UNKNOWN_RELATION"}.get(cat, "UNKNOWN_RELATION")
            stat = lr_stat(dcid, e.get("concept")) if (e.get("obs_type") not in ("lab", "test") and e.get("polarity") == "PRESENT") else None
            order = ["EXPLICIT_REFUTE", "DIRECT_DIAGNOSTIC", "EXCLUSION_RELEVANT", "NONSPECIFIC_TRIGGER", "GENERAL_SUPPORT", "RISK_FACTOR", "INDIRECT", "INTERPRETATION_CONTEXT", "UNKNOWN_RELATION", "NOT_USABLE"]
            cand = roles | {b19}
            if cat == "NOT_COMPARABLE":
                cand = {"NOT_USABLE"}
            vc = next(c for c in order if c in cand)
            out.append({"eid": e["eid"], "name": e.get("name"), "concept": e.get("concept"), "obs_type": e.get("obs_type"), "polarity": e.get("polarity"),
                        "oids": sorted(oids), "b19_category": cat, "guideline_roles": sorted(roles), "criteria_leaves": sorted(set().union(*[leaf_of.get(m, set()) for m in oids])) if oids else [],
                        "value_class": vc, "stat": stat, "n_mentions": e.get("n_mentions"), "independent_unit": e["eid"]})
    return out


# ---------------- 단계 판정 알고리즘 ----------------
def _common_flags(led, states):
    """사실·시점·지식 상태(모든 알고리즘 공통 — A 와 시점은 C 와 독립)."""
    j = led["A_judgment"]
    cited = led["B_cited_reason_check"]
    S = set()
    if j.get("at") is None:
        S.add("TIME_UNVERIFIABLE")
    if not j.get("stated_reasons"):
        S.add("NO_CITED_REASON")
    if any(c["status"] == "MISMATCH" or c.get("record_comparison") == "MISMATCH" for c in cited):
        S.add("CITED_CONFLICT")
    run_st = (led.get("criteria_run") or {}).get("status")
    if run_st not in (None, "OK", "NO_CRITERIA_KNOWLEDGE", "SKIPPED", "NOT_RUN") or "CRITERIA_EVAL_FAILED" in (led.get("status_flags") or []):
        S.add("SYSTEM_ERROR")
    return S


def _finalize(S, led):
    if led["A_judgment"].get("at") is None and "SUPPORTED" in S:
        S.discard("SUPPORTED")
        S.add("HOLD")
    return sorted(S)


def stage_v1(led, ev, lstates, use_stats=False):
    pk, crit = _pack(led)
    st = led["A_judgment"]["stage"]
    S = _common_flags(led, None)
    trace = []
    cs = (crit or {}).get("state")
    refuted = bool((crit or {}).get("refuted"))
    vc = {x["value_class"] for x in ev}
    direct_dx = [x for x in ev if x["value_class"] == "DIRECT_DIAGNOSTIC"]
    trig = [x for x in ev if "NONSPECIFIC_TRIGGER" in x["guideline_roles"]]
    gen = [x for x in ev if x["value_class"] in ("GENERAL_SUPPORT", "INDIRECT", "RISK_FACTOR", "NONSPECIFIC_TRIGGER")]
    stat_pos = [x for x in ev if discriminating(x)]
    refute = [x for x in ev if x["value_class"] == "EXPLICIT_REFUTE"]
    has_kb = bool(pk) or any(x["b19_category"] not in ("KNOWLEDGE_MISSING",) for x in ev) and "KNOWLEDGE_MISSING" not in (led.get("status_flags") or [])
    link_failed = "JUDGMENT_LINK_FAILED" in (led.get("status_flags") or [])
    if link_failed or (not pk and not any(x["b19_category"] not in ("KNOWLEDGE_MISSING", "RELATION_UNCONFIRMED", "NOT_COMPARABLE") for x in ev)
                       and "KNOWLEDGE_MISSING" in (led.get("status_flags") or [])):
        S.add("KNOWLEDGE_MISSING")
    if st in ("RULED_OUT", "WITHDRAWN"):
        if cs == "MET" or direct_dx and not refuted:
            S.add("CONTRARY_EVIDENCE")
            trace.append("배제 단계인데 진단 기준 충족 또는 기준 조건 충족 근거")
        if refuted and cs != "MET":
            S.add("SUPPORTED")
            trace.append("지침 기각 조합 충족 → 배제 단계 뒷받침")
        elif pk and pk.get("refuting"):
            S.add("PARTIAL")
            trace.append("기각 조합 미충족 — 기준 불충족만으로 배제 근거 아님")
        elif pk:
            S |= {"KNOWLEDGE_MISSING", "HOLD"}
            trace.append("출처 있는 기각 조합 없음 — 배제 충분성 판정 불가")
        else:
            S.add("HOLD")
        return _finalize(S, led), trace
    if refuted:
        S.add("CONTRARY_EVIDENCE")
        trace.append("지침 기각 조합 충족")
    if refute:
        S.add("CONTRARY_EVIDENCE")
        trace.append("반대 근거: " + ", ".join(x["name"] or x["eid"] for x in refute))
    if st == "CONFIRMED":
        if cs == "MET" and not refuted:
            S.add("SUPPORTED")
            trace.append("확정 단계 — 출처 진단 기준 충족")
        elif not pk:
            S |= {"HOLD", "KNOWLEDGE_MISSING"}
            trace.append("출처 진단 기준 없음 — 확정 충분성 판정 불가")
        elif direct_dx or gen:
            S.add("PARTIAL")
            trace.append("확정 단계인데 기준 미충족 — 관련 근거는 있으나 확정에 부족")
        else:
            S.add("NO_SUPPORT")
        return _finalize(S, led), trace
    # 의심·작업 단계
    if direct_dx or cs == "MET":
        S.add("SUPPORTED")
        trace.append("의심 단계 — 진단 기준 조건 일부(또는 전부) 충족: " + ", ".join(sorted({l for x in direct_dx for l in x["criteria_leaves"]})))
    elif trig:
        S.add("SUPPORTED")
        trace.append("의심 단계 — 지침이 명시한 의심 계기(비특이 소견): " + ", ".join(x["name"] or x["eid"] for x in trig) + " — 의심은 합리적이나 확정 근거 아님")
    elif use_stats and stat_pos:
        S.add("SUPPORTED")
        trace.append(f"의심 단계 — 실제 기록에서 구별력 있는 근거(LR+ 95% 하한 ≥ {DISC_LR}, McGee 2002 구간): " + ", ".join(f"{x['name']}({x['stat']['lr_pos']} {x['stat']['lr_pos_ci']})" for x in stat_pos))
    elif gen:
        S.add("RELATED_UNCLEAR")
        trace.append("일반 지식 관계만 있음(지침 의심 계기·기준 조건 아님) — 관련성은 있으나 의심 충분성 판단 불명")
    elif not pk and "KNOWLEDGE_MISSING" in S:
        S.add("HOLD")
    else:
        S.add("NO_SUPPORT")
        trace.append("의심을 뒷받침하는 근거 없음")
    return _finalize(S, led), trace


def stage_v2(led, ev, lstates):
    st = led["A_judgment"]["stage"]
    S = _common_flags(led, None)
    trace = []
    pos = [x for x in ev if discriminating(x)]
    weak = [x for x in ev if (x.get("stat") or {}).get("direction") == "POSITIVE" and not discriminating(x)]
    neg = [x for x in ev if (x.get("stat") or {}).get("direction") == "NEGATIVE"]
    anyrel = [x for x in ev if x["value_class"] not in ("UNKNOWN_RELATION", "NOT_USABLE")]
    if st != "SUSPECTED" and st not in ("WORKING", "UNSPECIFIED"):
        S.add("HOLD")
        trace.append("확정·배제 단계는 사전 확률이 없어 우도비만으로 판정 불가")
        return _finalize(S, led), trace
    if pos:
        S.add("SUPPORTED")
        trace.append(f"LR+ 95% 하한 ≥ {DISC_LR}: " + ", ".join(f"{x['name']} {x['stat']['lr_pos']} {x['stat']['lr_pos_ci']}" for x in pos))
    elif weak:
        S.add("RELATED_UNCLEAR")
        trace.append("양의 연관은 있으나 구별력 거의 없음(LR+ 하한 1–2): " + ", ".join(f"{x['name']} {x['stat']['lr_pos']}" for x in weak))
    elif anyrel:
        S.add("RELATED_UNCLEAR")
        trace.append("관계는 있으나 실제 기록 통계로 양의 연관 미확인(통계 없음 또는 구간이 1 포함)")
    else:
        S.add("NO_SUPPORT")
    if neg and not pos:
        trace.append("음의 연관 근거(LR+ 상한 < 1): " + ", ".join(x["name"] for x in neg) + " — 반대 근거로 쓰지 않음(기록 조건부 통계)")
    return _finalize(S, led), trace


# ---------------- 구조적 논증 ----------------
def _cited_premises(led, ev):
    """인용 근거 → 논증 전제. 인용이 기록 관측과 맞으면 그 관측 사실(같은 이름)을 CITED 전제로(ok=True), 아니면 ok=False(공격 대상)."""
    prem = {}
    for c in led["B_cited_reason_check"]:
        ok = c["status"] == "MATCH"
        oids = {o["oid"] for o in c.get("matched_observations") or []}
        facts = [f"obs:{x['eid']}" for x in ev if oids & set(x["oids"])] or [f"cited:{c['rid']}"]
        for f in facts:
            prem.setdefault(f, []).append({"kind": "CITED", "ok": ok, "note": f"{c['raw']}: {c['status']} — {c['why']}"[:200], "rid": c["rid"]})
    return prem


def build_af(led, ev, lstates, mode):
    """mode: V3(일반 지식만) · V5(지침 규칙) · V6(지침 + 통계 공격). 반환 (AF, 목표 결론 dict, 설명용 메타)."""
    pk, crit = _pack(led)
    dz = led["A_judgment"].get("disease_cid") or "D"
    no_time = led["A_judgment"].get("at") is None
    obs_prem = {f"obs:{x['eid']}": {"kind": "OBSERVED"} for x in ev if x["value_class"] != "NOT_USABLE"}
    cited = _cited_premises(led, ev)
    premises = {}
    for k, v in obs_prem.items():
        premises.setdefault(k, []).append(v)
    for k, vs in cited.items():
        premises.setdefault(k, []).extend(vs)
    if no_time:
        premises["time_unverified"] = [{"kind": "OBSERVED"}]
    rules = []
    SUS, CONF, NEG = "suspect", "confirm", "~confirm"
    tx = ("time_unverified",)
    for x in ev:
        f = f"obs:{x['eid']}"
        if x["value_class"] == "NOT_USABLE":
            continue
        if mode == "V3":
            if x["b19_category"] == "DIRECT_SUPPORT":
                rules.append(AR.Rule(f"K_{x['eid']}", (f,), SUS, exceptions=tx, source="B19 지식 관계(직접 표현형)"))
            if x["b19_category"] in ("INDIRECT_SUPPORT", "RISK_OR_AUXILIARY"):
                rules.append(AR.Rule(f"KR_{x['eid']}", (f,), "related", exceptions=tx, source="B19 지식 관계(상·하위·위험·검사)"))
            if x["b19_category"] == "EXPLICIT_OPPOSE":
                rules.append(AR.Rule(f"KN_{x['eid']}", (f,), "~" + SUS, exceptions=tx, source="B19 지식 관계(없음)"))
        else:
            if x["b19_category"] in ("INDIRECT_SUPPORT", "RISK_OR_AUXILIARY") and not x["guideline_roles"]:
                rules.append(AR.Rule(f"KR_{x['eid']}", (f,), "related", exceptions=tx, source="B19 지식 관계(상·하위·위험·검사)"))
            if x["b19_category"] in ("DIRECT_SUPPORT",) and "NONSPECIFIC_TRIGGER" not in x["guideline_roles"] and "DIRECT_DIAGNOSTIC" not in x["guideline_roles"]:
                exc = list(tx)
                # 일반 관계 → '관련'만. V6: 의심 규칙 = 일반 관계 + 실제 기록 구별력(LR 하한 ≥ 2) — 구별력 거의 없음(1–2)·비연관이면 규칙 공격(undercut)
                rules.append(AR.Rule(f"K_{x['eid']}", (f,), "related", exceptions=tuple(exc), source="B19 지식 관계(직접 표현형)"))
                if mode == "V6" and x.get("stat") and x["stat"].get("lr_pos_ci"):
                    if not discriminating(x):
                        premises[f"nondisc:{x['eid']}"] = [{"kind": "OBSERVED"}]
                        exc.append(f"nondisc:{x['eid']}")
                    rules.append(AR.Rule(f"KS_{x['eid']}", (f,), SUS, exceptions=tuple(exc), source="B19 지식 관계 — 실제 기록 구별력 부족 시 공격(McGee 구간)"))
            if "NONSPECIFIC_TRIGGER" in x["guideline_roles"]:
                rules.append(AR.Rule(f"G_TRIG_{x['eid']}", (f,), SUS, exceptions=tx, source=f"지침 의심 계기({(pk or {}).get('_file')} compatible)"))
            if x["value_class"] == "EXPLICIT_REFUTE":
                rules.append(AR.Rule(f"KN_{x['eid']}", (f,), "~" + SUS, exceptions=tx, source="B19 '없음' 관계 또는 지침 약화 조건"))
                rules.append(AR.Rule(f"KNC_{x['eid']}", (f,), NEG, exceptions=tx, source="B19 '없음' 관계 또는 지침 약화 조건"))
    if mode in ("V5", "V6") and pk:
        # 기준 조건 충족 사실 → 의심(취소 가능) · 기준 경로 충족 → 기준 충족(엄격, 정의) → 확정 지지(취소 가능, 예외 = 적용 제외·해석 제한)
        leaf_fact = {}
        for x in ev:
            for l in x["criteria_leaves"]:
                leaf_fact.setdefault(l, []).append(f"obs:{x['eid']}")
        crit_names = set(mds.leaf_names(mds.build_tree(pk, "criteria")[0]))
        for l, fs in leaf_fact.items():
            for f in fs:
                premises.setdefault(f"leaf:{l}", [{"kind": "OBSERVED"}])
                if l in crit_names:
                    rules.append(AR.Rule(f"G_LEAF_{l}_{f}", (f,), SUS, exceptions=tx, source="진단 기준 조건 충족"))
        if (crit or {}).get("state") == "MET":
            premises["criteria_met"] = [{"kind": "OBSERVED"}]
            exc = list(tx)
            for lf in (pk.get("findings") or {}).values():
                for u in lf.get("uncertain_if_any") or []:
                    if _present_codes(led).get(u) == "PRESENT":
                        premises[f"interpretation_limited:{u}"] = [{"kind": "OBSERVED"}]
                        exc.append(f"interpretation_limited:{u}")
            rules.append(AR.Rule("G_CRIT", ("criteria_met",), CONF, exceptions=tuple(exc), source=str((crit or {}).get("definition_source"))))
            rules.append(AR.Rule("G_CRIT_S", ("criteria_met",), SUS, exceptions=tx, source="기준 충족은 의심도 뒷받침"))
        if (crit or {}).get("refuted"):
            premises["refuting_met"] = [{"kind": "OBSERVED"}]
            rules.append(AR.Rule("G_REF", ("refuting_met",), NEG, exceptions=tx, source="지침 기각 조합(자동 배제 아님 — 취소 가능)"))
            rules.append(AR.Rule("G_REF_S", ("refuting_met",), "~" + SUS, exceptions=tx, source="지침 기각 조합"))
        if (crit or {}).get("state") == "NOT_APPLICABLE":
            premises["not_applicable"] = [{"kind": "OBSERVED"}]
    af = AR.AF(premises, rules)
    return af, {"suspect": SUS, "confirm": CONF, "exclude": NEG}


def stage_arg(led, ev, lstates, mode):
    st = led["A_judgment"]["stage"]
    pk, crit = _pack(led)
    S = _common_flags(led, None)
    af, G = build_af(led, ev, lstates, mode)
    s_sus, s_conf, s_neg = af.status_of(G["suspect"]), af.status_of(G["confirm"]), af.status_of(G["exclude"])
    s_nsus = af.status_of("~" + G["suspect"])
    trace = [f"논증 수용: 의심 {s_sus} · 확정 {s_conf} · 배제 {s_neg} · 의심 반대 {s_nsus}"]
    rel = af.status_of("related")
    if st in ("RULED_OUT", "WITHDRAWN"):
        if s_neg == "ACCEPTED":
            S.add("SUPPORTED")
        elif mode != "V3" and pk and pk.get("refuting"):
            S.add("PARTIAL")
        else:
            S.add("HOLD")
            if mode != "V3" and pk and not pk.get("refuting"):
                S.add("KNOWLEDGE_MISSING")
        if s_conf == "ACCEPTED" or s_sus == "ACCEPTED" and any(x["value_class"] == "DIRECT_DIAGNOSTIC" for x in ev):
            S.add("CONTRARY_EVIDENCE")
    elif st == "CONFIRMED":
        if s_conf == "ACCEPTED":
            S.add("SUPPORTED")
        elif mode != "V3" and not pk:
            S |= {"HOLD", "KNOWLEDGE_MISSING"}
        elif s_sus in ("ACCEPTED", "UNDECIDED") or rel == "ACCEPTED":
            S.add("PARTIAL")
        elif mode == "V3":
            S.add("PARTIAL" if s_sus != "NO_ARGUMENT" else "NO_SUPPORT")
        else:
            S.add("NO_SUPPORT")
        if s_neg in ("ACCEPTED", "UNDECIDED") and s_neg != "NO_ARGUMENT" or s_nsus == "ACCEPTED":
            S.add("CONTRARY_EVIDENCE")
    else:
        if s_sus == "ACCEPTED":
            S.add("SUPPORTED")
        elif s_sus == "UNDECIDED":
            S.add("RELATED_UNCLEAR")
        elif rel == "ACCEPTED" or s_sus == "REJECTED":
            S.add("RELATED_UNCLEAR")
        elif "JUDGMENT_LINK_FAILED" in (led.get("status_flags") or []) or (mode != "V3" and not pk and "KNOWLEDGE_MISSING" in (led.get("status_flags") or [])):
            S |= {"KNOWLEDGE_MISSING", "HOLD"}
        else:
            S.add("NO_SUPPORT")
        if s_nsus in ("ACCEPTED", "UNDECIDED") and s_nsus != "NO_ARGUMENT" or s_neg in ("ACCEPTED", "UNDECIDED") and s_neg != "NO_ARGUMENT":
            S.add("CONTRARY_EVIDENCE")
    if "JUDGMENT_LINK_FAILED" in (led.get("status_flags") or []):
        S.add("KNOWLEDGE_MISSING")
    target = {"RULED_OUT": G["exclude"], "WITHDRAWN": G["exclude"], "CONFIRMED": G["confirm"]}.get(st, G["suspect"])
    return _finalize(S, led), trace, {"target": target, "explain": af.explain(target), "n_args": len(af.args), "n_attacks": len(af.attacks),
                                      "attacks": [{"by": s, "on": t, "kind": k, "why": w} for s, t, k, w in af.attacks][:60], "truncated": af.truncated}


# ---------------- 진입점 ----------------
def stage(led, lstates, algo, v0_states=None):
    """한 알고리즘의 단계 상태만(인용 근거만의 장부 재평가에도 같은 함수 사용)."""
    ev = evidence_values(led, lstates)
    if algo == "V0":
        return v0_states
    if algo in ("V1", "V4"):
        return stage_v1(led, ev, lstates, use_stats=(algo == "V4"))[0]
    if algo == "V2":
        return stage_v2(led, ev, lstates)[0]
    return stage_arg(led, ev, lstates, algo)[0]


def assess(led, lstates, v0_states=None, algos=ALGOS, cited=None):
    """모든 알고리즘의 단계 상태 + 공통 A·B. cited = (인용 근거만 남긴 장부, 그 조건 상태) — '판단의 이유' 충분성(알고리즘별). 반환 dict."""
    ev = evidence_values(led, lstates)
    res = {"A_fact": [{"raw": c.get("raw"), "status": c["status"], "why": c.get("why")} for c in led["B_cited_reason_check"]],
           "B_evidence": ev, "C": {}}
    for a in algos:
        if a == "V0":
            res["C"]["V0"] = {"states": v0_states, "trace": ["JV v0.1 규칙"]}
        elif a == "V1":
            s, t = stage_v1(led, ev, lstates)
            res["C"]["V1"] = {"states": s, "trace": t}
        elif a == "V2":
            s, t = stage_v2(led, ev, lstates)
            res["C"]["V2"] = {"states": s, "trace": t}
        elif a == "V4":
            s, t = stage_v1(led, ev, lstates, use_stats=True)
            trig_only = [x for x in ev if "NONSPECIFIC_TRIGGER" in x["guideline_roles"]] and not [x for x in ev if x["value_class"] == "DIRECT_DIAGNOSTIC"]
            disc = [x for x in ev if discriminating(x)]
            if trig_only and not disc and "SUPPORTED" in s:
                t.append("D3: 지침 의심 계기만 있고 실제 기록에서 구별력이 확인된 근거 없음(의심 합리성 ≠ 확정 근거)")
            res["C"]["V4"] = {"states": s, "trace": t, "d3": bool(trig_only and not disc)}
        elif a in ("V3", "V5", "V6"):
            s, t, x = stage_arg(led, ev, lstates, a)
            res["C"][a] = {"states": s, "trace": t, "argument": x}
    if cited is not None:
        cl, cls = cited
        for a in algos:
            if a == "V0":
                continue
            res["C"][a]["cited_only_states"] = stage(cl, cls, a) if cl is not None else ["NO_CITED_REASON"]
    d3, d3_names = d3_specificity(ev)
    res["D3"] = {"flag": d3, "evidence": d3_names}
    return res


def d3_specificity(ev):
    """D3(특이성 부족) 판정 — V4/V6 공통: 지지 근거가 비특이 계기·일반 관계뿐이고 기준 조건·실제 기록 양의 연관 근거가 없음."""
    sup = [x for x in ev if x["value_class"] in ("NONSPECIFIC_TRIGGER", "GENERAL_SUPPORT", "INDIRECT", "RISK_FACTOR")]
    strong = [x for x in ev if x["value_class"] == "DIRECT_DIAGNOSTIC" or discriminating(x)]
    return bool(sup) and not strong, [x["name"] for x in sup]

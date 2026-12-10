"""JV v0.2 대안·동반 질환 분석 + 구별 질문·검사 연결(지시 8·9·10절).

입력 = 공통 근거 장부(led)·현재 판단 상태·근거 가치(validity.evidence_values). 원 입력을 읽지 않는다(관측 = led V_validated.usable).
후보 생성(모드 비교):
  LIST     : 판단 질환 지식 묶음의 감별·동반 목록(when_any 소견이 검증된 관측에 있을 때)
  SCAN     : LIST + 지식 묶음 10질환 전체를 같은 관측 장부로 평가(JV v0.1 방식)
  B19      : SCAN + B19 후보 생성 함수(knowledge_b19.diseases_with_finding — 문헌 공출현·'없음' 관계 제외, differentials) 를 검증된 관측 전체로
  SETCOVER : B19 후보 중 '현재 판단이 설명하지 못하는 관측'을 추가로 설명하는 후보만(집합 피복 기여도 > 0) + LIST
후보 비교(모든 모드 공통 계산): 공유 근거 · 현재 판단 쪽 근거 · 후보 특이 근거 · 상충 · 구별력(실제 기록 질환 쌍 비율) · 미확인 조건 · 지식 부족.
분류: A ALTERNATIVE(혼동 가능) · B COMORBIDITY_REVIEW(함께 존재 검토) · C SHARED_ONLY(공통 소견만 — 근거 부족) · D KNOWLEDGE_LIMITED(비교 지식 부족)
  A: 공유 근거가 있고, (지침·감별 목록에 있음 또는 후보 자체 진단 기준 조건·직접 지지) — 공통 소견만으로는 A 아님
  B: 현재 판단이 뒷받침되고 상충이 없으며, 후보가 '현재 판단이 설명하지 못하는 관측'을 직접 지지·기준 조건으로 설명(독립 근거)
  C: 공유 근거만(특이 근거 없음·목록 아님) — 개수만 보고, 질문·검사 대상으로 쓰지 않음
  D: 목록에는 있으나 엔진 지식이 없어 비교 불가
"""
from __future__ import annotations

import copy
from functools import lru_cache

from vcore import core, kbx, mds, qvalue

from . import validity as V

EN = {"MM:COPD": "copd", "MM:COPD_EXACERBATION": "copd exacerbation", "MM:HEART_FAILURE": "heart failure", "MM:IRON_DEFICIENCY": "iron deficiency",
      "MM:IRON_DEFICIENCY_ANEMIA": "iron deficiency anemia", "MM:LUNG_CANCER": "lung carcinoma", "MM:MYOCARDIAL_INFARCTION": "acute myocardial infarction",
      "MM:PE": "pulmonary embolism", "MM:PNEUMONIA": "pneumonia", "MM:T2D": "type 2 diabetes mellitus"}
SUPPORT_KINDS = kbx.PHENO_KINDS


@lru_cache(maxsize=1)
def _K():
    import knowledge_b19 as K
    return K


@lru_cache(maxsize=64)
def pack_cid(dz):
    """지식 묶음 질환 코드 → 질환 개념(cid). 판단 연결 함수(judgment.link_text)로 영문 이름 연결.
    v0.2: 연결된 개념에 B19 표현형 지식이 없으면 동의 묶음 → 직접 상위 개념(1단계) 순으로 표현형 지식이 있는 개념을 씀(예: 급성 심근경색 → 심근경색).
    어떤 개념을 썼는지 PACK_CID_NOTE 에 남긴다."""
    from vcore.judgment import link_text
    cid, _st, _c = link_text(EN.get(dz, dz))
    if not cid or kbx.has_phenotype_knowledge(cid):
        return cid
    for c in sorted(kbx.same(cid)):
        if kbx.has_phenotype_knowledge(c):
            PACK_CID_NOTE[dz] = {"linked": cid, "used": c, "via": "동의 묶음"}
            return c
    for c in sorted(_K().parents(cid)):
        if kbx.kind(c) == "disease" and kbx.has_phenotype_knowledge(c):
            PACK_CID_NOTE[dz] = {"linked": cid, "used": c, "via": "직접 상위 개념(1단계)"}
            return c
    PACK_CID_NOTE[dz] = {"linked": cid, "used": cid, "via": "표현형 지식 없음"}
    return cid


PACK_CID_NOTE = {}


def _pack_of_cid(cid):
    for dz in EN:
        pc = pack_cid(dz)
        if pc and cid and (cid == pc or kbx.same(cid) & kbx.same(pc)):
            return dz
    return None


def _support(dcid, obs):
    """관측 목록 중 질환 dcid 의 표현형 지식 관계(동의·상하위)가 있는 양성 소견 cid 집합 + '없음' 관계 소견."""
    sup, neg = {}, set()
    if not dcid:
        return sup, neg
    for o in obs:
        if not o.get("cid") or o.get("obs_type") in ("lab", "test") or o.get("polarity") != "PRESENT":
            continue
        rels = kbx.relations(dcid, o["cid"])
        ph = [r for r in rels if r["kind"] in SUPPORT_KINDS]
        if [r for r in rels if r["kind"] in kbx.NEG_KINDS and r["match"] == "EXACT"] and not [r for r in ph if r["match"] == "EXACT"]:
            neg.add(o["cid"])
        elif ph:
            sup[o["cid"]] = "EXACT" if any(r["match"] == "EXACT" for r in ph) else "HIER"
    return sup, neg


def _alt_ledger(case, led, dz_or_cid):
    c = copy.deepcopy(case)
    txt = EN.get(dz_or_cid)
    c["judgment"] = {"disease_cid": None if txt else dz_or_cid, "disease_text": txt, "stage": "SUSPECTED", "at": case["judgment"].get("at"), "reasons": []}
    return c, core.verify(c, obs=led["E_trace"]["observations"])


def candidates(case, led, mode="B19", max_b19=400):
    """후보 질환 → 출처. 질환 키 = 지식 묶음 코드(MM:…) 또는 B19 질환 cid."""
    from .pipeline import packs, _pack_of
    pk, crit = _pack_of(led)
    cur = pk["disease"] if pk else None
    cur_cid = led["A_judgment"].get("disease_cid")
    usable = led["V_validated"]["usable"]
    pos_codes = {o.get("b09_code") for o in usable if o.get("polarity") in (None, "PRESENT") and o.get("b09_code")}
    cand = {}
    if pk:
        for dd in pk.get("differential") or []:
            if not dd.get("when_any") or pos_codes & set(dd["when_any"]):
                cand[dd["candidate"]] = {"from": {"LIST_DIFFERENTIAL"}, "why_ko": dd.get("why_ko"), "source": dd.get("source")}
        for cx in pk.get("coexistence") or []:
            cand.setdefault(cx["with"], {"from": set(), "why_ko": cx.get("note_ko"), "source": cx.get("source")})["from"].add("LIST_COEXISTENCE")
        # 84회차: 지식 묶음 밖의 출처 있는 감별 대상(knowledge/cross_findings.yaml — 원문 인용). 진단 기준 지식이 없어 D(지식 부족) 후보로만.
        from . import bidir as _B
        for x in _B.cross()[1]:
            if x["for"] == pk["disease"]:
                cand.setdefault(x["candidate"], {"from": set(), "why_ko": f"{x['label_ko']} — 출처 감별 목록(진단 기준 지식 없음)", "source": x["source"]})["from"].add("LIST_DIFFERENTIAL")
    if mode in ("SCAN", "B19", "SETCOVER"):
        for dz in packs():
            if dz != cur:
                cand.setdefault(dz, {"from": set(), "why_ko": None, "source": None})["from"].add("SCAN")
    if mode in ("B19", "SETCOVER"):
        K = _K()
        cnt = {}
        for o in usable:
            if not o.get("cid") or o.get("obs_type") in ("lab", "test") or o.get("polarity") != "PRESENT":
                continue
            for d, rk, _m in K.diseases_with_finding(o["cid"]):
                if rk in ("LIT", "PHENO_NOT") or (cur_cid and kbx.same(d) & kbx.same(cur_cid)):
                    continue
                cnt[d] = cnt.get(d, 0) + 1
        for d in (K.differentials(cur_cid) if cur_cid else ()):
            if not (cur_cid and kbx.same(d) & kbx.same(cur_cid)):
                cand.setdefault(_pack_of_cid(d) or d, {"from": set(), "why_ko": None, "source": "B19 DisMech 감별"})["from"].add("B19_DIFFERENTIAL")
        for d in sorted(cnt, key=lambda x: (-cnt[x], x))[:max_b19]:
            key = _pack_of_cid(d) or d
            if key == cur:
                continue
            cand.setdefault(key, {"from": set(), "why_ko": None, "source": None})["from"].add("B19_FINDING")
    return cand


def compare(case, led, states, ev, mode="B19"):
    """후보별 비교 + 분류. 반환 (후보 목록, 요약)."""
    from .pipeline import packs, _pack_of, leaf_states
    pk, crit = _pack_of(led)
    cur_cid = led["A_judgment"].get("disease_cid")
    usable = led["V_validated"]["usable"]
    cur_sup, cur_neg = _support(cur_cid, usable)
    # 84회차 수정(보류 사례 H5 실패 원인): 현재 판단이 쓰는 근거에 지침 의심 계기·일반 지지도 포함 — 빠지면 공유 소견이 대안의 '특이' 근거로 잡힘
    cur_dx = {x["concept"] for x in ev if x["value_class"] in ("DIRECT_DIAGNOSTIC", "NONSPECIFIC_TRIGGER", "GENERAL_SUPPORT", "INDIRECT") and x.get("concept")}
    explained = set(cur_sup) | cur_dx
    # v0.2 수정 2: 현재 판단이 이미 쓰는 관측(관측 id) — 후보 기준 조건이 이 관측으로만 충족되면 '후보 특이' 근거가 아님(공유 근거)
    cur_oids = {m for x in ev if x["value_class"] in ("DIRECT_DIAGNOSTIC", "NONSPECIFIC_TRIGGER", "GENERAL_SUPPORT", "INDIRECT", "RISK_FACTOR") for m in x["oids"]}
    pos_findings = {o["cid"]: o.get("name") for o in usable if o.get("cid") and o.get("polarity") == "PRESENT" and o.get("obs_type") not in ("lab", "test")}
    unexplained = set(pos_findings) - explained
    cur_ok = "SUPPORTED" in states and not ({"CONTRARY_EVIDENCE", "CITED_CONFLICT"} & set(states))
    cand = candidates(case, led, mode)
    out = []
    for key, meta in cand.items():
        is_pack = key in packs()
        dcid = pack_cid(key) if is_pack else key
        row = {"disease": key, "cid": dcid, "label": (packs()[key].get("label_ko") if is_pack else kbx.name(dcid)), "from": sorted(meta["from"]),
               "why": meta["why_ko"], "source": meta["source"], "has_criteria_pack": is_pack}
        listed = bool(meta["from"] & {"LIST_DIFFERENTIAL", "LIST_COEXISTENCE", "B19_DIFFERENTIAL"})
        listed_diff = bool(meta["from"] & {"LIST_DIFFERENTIAL", "B19_DIFFERENTIAL"})   # v0.2 수정 2: 지침 '공존 가능' 목록은 혼동(A) 근거가 아님
        if not dcid or (not kbx.has_phenotype_knowledge(dcid) and not is_pack):
            row.update({"role": "D_KNOWLEDGE_LIMITED", "shared": [], "candidate_specific": [], "current_specific": [], "contrary": []})
            if listed:
                out.append(row)
            continue
        sup, neg = _support(dcid, usable)
        crit_T, crit_spec, cstate, alt_led = [], [], None, None
        if is_pack:
            _c2, alt_led = _alt_ledger(case, led, key)
            ls2 = leaf_states(alt_led)
            ctx = V.leaf_roles().get(key, set())
            pk2 = packs()[key]
            crit_names = set(mds.leaf_names(mds.build_tree(pk2, "criteria")[0]))
            crit_T = sorted(k for k, v in ls2.items() if v == "T" and k in crit_names and k not in ctx)
            cstate = ((alt_led.get("criteria") or [{}])[0]).get("state")
            ev2 = V.evidence_values(alt_led, ls2)
            # 후보 기준 조건 중 현재 판단이 쓰지 않는 관측으로 충족된 것만 '후보 특이'(관측 id 기준 — 개념 id 없는 검사·관찰 코드도 처리)
            crit_spec = sorted({l for x in ev2 if x["value_class"] == "DIRECT_DIAGNOSTIC" and set(x["oids"]) - cur_oids for l in x["criteria_leaves"]})
            for x in ev2:
                if x["value_class"] == "DIRECT_DIAGNOSTIC" and x.get("concept"):
                    sup.setdefault(x["concept"], "CRITERIA")
                if "NONSPECIFIC_TRIGGER" in x["guideline_roles"] and x.get("concept"):
                    sup.setdefault(x["concept"], "GUIDELINE_TRIGGER")   # 후보 질환 지침의 의심 계기(공유 근거 계산용 — 독립 근거(own)로는 세지 않음)
            if cstate == "MET":
                row["candidate_criteria_met"] = True
            row["alt_ledger_flags"] = alt_led.get("status_flags")
        shared = sorted(set(sup) & explained)
        cand_spec = sorted(set(sup) - explained)
        cur_spec = sorted(explained - set(sup))
        # v0.2 수정(1차 평가에서 사례당 A/B 13.7개 — 일반 증상의 직접 관계만으로 A 분류): 독립 '특이' 근거 = 후보 진단 기준 조건 충족 또는
        # 실제 기록 구별력(LR+ 95% 하한 ≥ 2, McGee 구간). 지식 관계(EXACT)만으로는 특이 근거로 세지 않음.
        own_spec = sorted({f for f in sup if V.discriminating({"stat": V.lr_stat(dcid, f)})})
        own = bool(crit_spec) or bool(own_spec)
        disc = []
        for f in set(sup) | explained:
            pr = V.pair_lr(cur_cid, dcid, f) if cur_cid and dcid else None
            if pr and (pr["ci"][0] > 1 or pr["ci"][1] < 1):
                disc.append({"finding": kbx.name(f), "ratio_current_over_candidate": pr["ratio"], "ci": pr["ci"], "n": pr["n"]})
        cur_met = ((crit or {}).get("state") == "MET") and cur_ok
        if (listed_diff and shared and not cur_met) or (own and shared):
            role = "A_ALTERNATIVE"          # 혼동 가능: 공유 근거 + (지침·감별 목록 또는 후보 특이 근거). 현재 판단이 기준 충족으로 뒷받침되면 목록만으로는 A 아님
        else:
            role = "C_SHARED_ONLY" if shared else None
        if cur_ok and own and ((set(cand_spec) & unexplained & set(own_spec)) or crit_spec):
            role = "B_COMORBIDITY_REVIEW"   # 동반 검토: 현재 판단 뒷받침 + 후보가 현재 판단이 설명 못 하는 관측을 특이 근거로 설명
        if role is None:
            if own:
                role = "A_ALTERNATIVE"      # 공유 근거는 없으나 후보 특이 근거가 있음(현재 판단과 다른 설명 후보)
            elif listed:
                role = "C_SHARED_ONLY"
            else:
                continue
        if mode == "SETCOVER" and not listed and not (set(sup) & unexplained):
            continue
        row.update({"role": role, "criteria_state": cstate, "criteria_true_leaves": crit_T,
                    "shared": [kbx.name(x) or x for x in shared] + [f"기준 조건 {l}(공유 관측)" for l in crit_T if l not in crit_spec],
                    "candidate_specific": [kbx.name(x) or x for x in cand_spec] + [f"기준 조건 {l}" for l in crit_spec],
                    "current_specific": [kbx.name(x) or x for x in cur_spec], "contrary": [kbx.name(x) or x for x in neg],
                    "explains_unexplained": [kbx.name(x) or x for x in set(sup) & unexplained], "discriminating_stats": disc,
                    "candidate_specific_evidence": [kbx.name(x) or x for x in own_spec] + [f"기준 조건 {l}" for l in crit_spec],
                    "_alt_led": alt_led})
        out.append(row)
    order = {"B_COMORBIDITY_REVIEW": 0, "A_ALTERNATIVE": 1, "C_SHARED_ONLY": 2, "D_KNOWLEDGE_LIMITED": 3}
    out.sort(key=lambda r: (order[r["role"]], not r["has_criteria_pack"], -len(r.get("candidate_specific") or []), str(r["disease"])))
    summ = {"n_candidates_generated": len(cand), "by_role": {k: sum(1 for r in out if r["role"] == k) for k in order},
            "unexplained_findings": [pos_findings[x] for x in unexplained]}
    return out, summ


# ---------------- 구별 질문·검사 ----------------
def _askable_finding(cid):
    """문진·진찰로 물을 수 있는 소견: UMLS 의미 유형 Sign or Symptom(T184) 만(질환·유전 감수성·검사 개념 제외 — 일반 규칙)."""
    return kbx.kind(cid) == "finding" and "T184" in kbx.tuis(cid)


def distinguishing_items(case, led, states, alts, max_per_alt=3):
    """대안(A·B) 각각에 대해 현재 판단과 구별하는 확인 항목. alts 가 비면 구별 항목 없음(현재 판단 검증 항목과 분리).
    출처: ① 후보·현재 지식 묶음의 미확인 기준 조건(같은 공통 코어 qvalue — 응답별 기준 상태) ② B19 지식에서 한쪽에만 관계가 있는 미관측 소견
    (질환 쌍 실제 기록 비율로 구별력 표시, 없으면 '지식 관계 차이만'). 이미 확인된 관측은 제외."""
    known = {o.get("cid") for o in led["E_trace"]["observations"] if o.get("cid")}
    known |= {o.get("b09_code") for o in led["E_trace"]["observations"] if o.get("b09_code")}
    cur_cid = led["A_judgment"].get("disease_cid")
    from .pipeline import packs
    items = []
    for a in alts:
        if a["role"] not in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW"):
            continue
        got = []
        # ① 후보 지식 묶음의 미확인 기준 조건(후보 장부 qvalue) — 같은 관측 장부, 가상 응답은 원 기록 불변
        if a.get("_alt_led") is not None and a["disease"] in packs() and a.get("criteria_state") != "MET":   # 후보 기준 이미 충족 → 기준 질문 불필요(의료진 검토 대상)
            c2, _ = _alt_ledger(case, led, a["disease"])
            sel = qvalue.select(c2, a["_alt_led"])
            for c in sel["ranked"][:max_per_alt]:
                if c.get("key") in known:
                    continue
                by = {k: (v or {}).get("criteria_state") for k, v in ((c.get("simulation") or {}).get("by_answer") or {}).items()}
                got.append({"pair": [led["A_judgment"].get("disease_text"), a["label"]], "alt": a["disease"], "role": a["role"],
                            "item": c.get("label"), "leaf": c.get("leaf"), "method": c.get("method"), "how": c.get("how"),
                            "why": f"{a['label']} 기준 조건 확인 — 응답에 따라 {a['label']} 기준 상태가 달라짐", "by_answer_candidate_criteria": by,
                            "shared_evidence": a.get("shared"), "missing_distinguishing": c.get("label"), "source": c.get("source_ref"), "basis": "CANDIDATE_CRITERIA"})
        # ② B19 지식 차이(한쪽에만 표현형 관계) — 미관측 소견만
        if a.get("cid") and cur_cid:
            K = _K()
            prof_a, prof_c = K.disease_profile(a["cid"]), K.disease_profile(cur_cid)
            diffs = []
            for f, rels in prof_a.items():
                if f in known or not _askable_finding(f):
                    continue
                ph_a = [r for r in rels if r["kind"] in SUPPORT_KINDS]
                if not ph_a:
                    continue
                ph_c = [r for r in prof_c.get(f, ()) if r["kind"] in SUPPORT_KINDS]
                neg_c = [r for r in prof_c.get(f, ()) if r["kind"] in kbx.NEG_KINDS]
                if ph_c and not neg_c:
                    continue
                pr = V.pair_lr(a["cid"], cur_cid, f)
                diffs.append((f, pr, bool(neg_c)))
            # 구별력 표시가 있는 것(구간이 1 밖) 우선, 그다음 현재 질환 '없음' 관계, 그다음 이름 — 수치 가중치 아님(정렬 기준 명시)
            diffs.sort(key=lambda t: (not (t[1] and (t[1]["ci"][0] > 1 or t[1]["ci"][1] < 1)), not t[2], kbx.name(t[0]) or t[0]))
            for f, pr, negc in diffs[:max_per_alt]:
                got.append({"pair": [led["A_judgment"].get("disease_text"), a["label"]], "alt": a["disease"], "role": a["role"],
                            "item": kbx.name(f), "cid": f, "method": "PATIENT_QUESTION", "how": "문진·진찰",
                            "why": f"{kbx.name(f)} 는 {a['label']} 의 표현형 지식 관계가 있고 현재 판단 질환에는 " + ("'없음' 관계" if negc else "관계 없음"),
                            "by_answer": {"있음": f"{a['label']} 지지 근거 추가(현재 판단 근거 변화 없음)",
                                          "없음": "변화 없음 — 음성 응답은 반대 근거로 쓰지 않음(빈도 ≥80% 소견만 참고 표시)", "모름": "변화 없음(미확인 유지)"},
                            "still_uncertain": f"{a['label']} 진단 기준 충족 여부는 별도 확인 필요" if a["disease"] in packs() else f"{a['label']} 진단 기준 지식 없음",
                            "discrimination": pr, "shared_evidence": a.get("shared"), "basis": "KNOWLEDGE_DIFFERENCE"})
        items.extend(got)
    return items


def resolution_method(item):
    """불확실성 해결 방법 구분(지시 10절)."""
    m = item.get("method")
    return {"PATIENT_QUESTION": "PATIENT_INTERVIEW", "RECORD_CHECK": "RECORD_REVIEW", "RESULT_CHECK": "PENDING_RESULT", "TEST_ORDER": "NEW_TEST_REVIEW"}.get(m, "UNKNOWN_METHOD")


def distinguishing_tests(led, alts, lstates_by_alt=None):
    """대안 지식 묶음 info_items 중 후보 기준 미확인 조건을 푸는 검사 — 구별 목적·적용 조건 포함(현재 판단 검사와 별도 표시)."""
    from .pipeline import packs, leaf_states
    out = []
    for a in alts:
        if a["role"] not in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW") or a["disease"] not in packs() or a.get("_alt_led") is None or a.get("criteria_state") == "MET":
            continue
        pk2 = packs()[a["disease"]]
        ls2 = leaf_states(a["_alt_led"])
        for it in pk2.get("info_items") or []:
            if it.get("purpose") != "CRITERIA":
                continue
            res = it.get("resolves") or []
            unk = [x for x in res if ls2.get(x, "U") in ("U", "C")]
            if res and not unk:
                continue
            req = {x: ls2.get(x, "U") for x in it.get("requires_true") or []}
            if any(v == "F" for v in req.values()):
                continue
            out.append({"id": f"{a['disease']}:{it['id']}", "name": it.get("item_ko"), "distinguish": [led["A_judgment"].get("disease_text"), a["label"]],
                        "alt": a["disease"], "role": a["role"], "resolves": unk,
                        "applicability": "충족" if req and all(v == "T" for v in req.values()) else ("조건 없음" if not req else "적용 조건 미확인 — 판단 보류"),
                        "why": f"{a['label']} 진단 기준의 미확인 조건 해결 — 현재 판단과 구별", "source": it.get("source"),
                        "burden": "출처 지식에 부담·위험 정보 없음(미기재)", "final_decision": "의료진"})
    return out

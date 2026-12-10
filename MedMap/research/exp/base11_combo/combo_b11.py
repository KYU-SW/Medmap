"""BASE-11 복합질환 진단 누락 검토 — 공통 알고리즘(질환 이름 하드코딩 없음 · 새 추론 엔진 없음).

입력: 동결 BASE-10B 엔진 결과(r — literal 상태·진단 기준 상태 A), 공통 결함 수정 의심 검토(B, suspicion_b11), 원본 사례(case — 검사·관찰 시각),
      기존 질환 목록(known_conditions: 기록된 확진 질환 — 의사 잠정 진단과 별개), 지식(combo_b11.yaml · 질병 지식 묶음 · suspicion_b11.yaml).

절차(decide()):
 1) 질환 상태 분리: EXISTING(기록된 확진·병력 literal) / WORKING_DX(의사 잠정 진단 — 근거 아님) / 그 밖 후보 N. 기존 질환 E 의 현재 상태 = BASELINE · EXACERBATION_SUPPORTED(악화 표지 관측)
 2) 소견 관계: 관측(PRESENT) literal f 마다
      EXPLAINED_BY(E)  f ∈ explains(E) ∪ (E 악화 표지 관측 시 exacerbation 표지)
      SHARED(N)        f 가 E 로 설명 가능하면서 N 의 근거 literal
      DISTINGUISHING(N) f 가 N 의 근거 literal 이고 어떤 기존 질환으로도 설명 안 됨
      UNEXPLAINED      어떤 기존 질환으로도 설명 안 됨
      CONTRADICTS(E)   f ∈ course_contradicts(E)
      NEW_OR_WORSENING f 의 출처 검사에서 이전 정상 → 현재 이상, 또는 같은 관찰이 이전 '없음' → 현재 '있음'
      NOT_EVALUABLE    N 의 구별에 필요한데 미확인(상태 UNKNOWN)
 3) 새 질환 N 의 검토 단계(tier, 결정 규칙 — 가중치·확률 없음):
      T1 CONFIRMED_CRITERIA  A(N) 기준 충족
      T2 DISTINCT_EVIDENCE   강한 반박 없음 ∧ B(N)=SUPPORTED ∧ (DISTINGUISHING(N) ≠ ∅ ∨ CONTRADICTS 가 N 근거)
      T3 MASKED_POSSIBLE     강한 반박 없음 ∧ [ (B(N)=SUPPORTED ∧ 근거가 전부 SHARED ∧ (관계(E→N) ∨ NEW_OR_WORSENING))
                                              ∨ (B(N)=INFO_NEEDED ∧ (DISTINGUISHING ≠ ∅ ∨ CONTRADICTS) ∧ (관계 ∨ NEW_OR_WORSENING ∨ N 위험인자 관측))
                                              ∨ CONTRADICTS(N) ≠ ∅ — 기존 질환 경과 모순 소견이 지식상 N 을 가리킴(implicates) ]
      ANY 소견(하위 literal 중 하나)은 관측된 하위 literal 이 모두 기존 질환으로 설명되면 설명된 것으로 본다(상속).
      INFO_ONLY              B(N) ∈ {SUPPORTED, INFO_NEEDED} 인데 T1~T3 아님(공유 소견만 등) → 후보 아님, 구별 정보만 제시(H0·H1 유지)
      REFUTED                강한 반박 근거(지침 기각 조합) 관측
      NONE                   근거 없음
    후보 = T1~T3. 순위 = 사전식 키 (tier, 경과 모순 없음, 시간 변화 없음, 급성 안전성 질환 아님, 개념 id) — 마지막 키는 동률 정리용(등록·입력 순서와 무관).
    절약 원칙: 설명되는 소견 '개수'로 새 질환을 고르지 않는다 — 새 질환은 기존 질환으로 설명되지 않는 근거(T2)·경과 모순·관계+시간 변화(T3) 가 있을 때만 후보.
 4) 가설 비교(E 마다): H0 E 단독(기저) · H1 E 악화 · H2 E + N(후보 N 마다) · H3 N 이 주원인(N 근거가 모두 E 와 무관하고 E 설명 소견이 없음) — 상호 배타 가정 없음.
 5) 복합질환 정보 선택: N 구별에 필요한 미확인 literal 마다 가정 입력(PRESENT/ABSENT)으로 B·tier 를 다시 계산해 판단 변화(확률 없음).
제거 실험 플래그(ablate): scope(설명 범위·공유 분석) · contra(경과 모순) · temporal(시간 변화) · refute(강한 반박) · relation(공존·위험 관계)."""
from __future__ import annotations

from functools import lru_cache

import yaml

import b11paths
import registry_b09 as R
import suspicion_b11 as Q

KNOW = b11paths.KNOW / "combo_b11.yaml"
TIER_KO = {"T1": "진단 기준 충족", "T2": "기존 질환으로 설명되지 않는 구별 근거", "T3": "기존 질환에 가려질 수 있음(공유 소견 + 관계·시간 변화)",
           "INFO_ONLY": "후보 아님 — 구별 정보 부족(기존 질환 설명 가능)", "REFUTED": "강한 반박 근거", "NONE": "근거 없음"}
TIER_ORDER = {"T1": 1, "T2": 2, "T3": 3}
ABLATIONS = ("scope", "contra", "temporal", "refute", "relation")


@lru_cache(maxsize=1)
def knowledge() -> dict:
    k = yaml.safe_load(KNOW.read_text(encoding="utf-8"))
    validate(k)
    return k


def validate(k) -> dict:
    err, quotes = [], {}
    for e, p in k["profiles"].items():
        for sec in ("explains", "exacerbation", "course_contradicts", "relations"):
            for i, x in enumerate(p.get(sec) or []):
                q = R.verify_quote(x["source"])
                quotes[f"{e}.{sec}[{i}]"] = q
                if q in ("NOT_FOUND", "UNKNOWN_SOURCE"):
                    err.append(f"{e}.{sec}[{i}] 출처 {q}")
                if x.get("evidence_grade") == "SOURCED" and q == "NO_QUOTE":
                    err.append(f"{e}.{sec}[{i}] SOURCED 인데 인용 없음")
                for lit in x.get("literals") or []:
                    if lit.startswith(("hyp:", "state:")):
                        err.append(f"{e}.{sec}: 가설·진단 상태 literal 금지 {lit}")
    if err:
        raise ValueError("; ".join(err))
    return quotes


def _pack_relations():
    """질병 지식 묶음의 공존 관계(coexistence·differential coexistence) → (기존, 새) 쌍."""
    out = {}
    for p in R.packs():
        for x in p.get("coexistence") or []:
            out.setdefault((p["disease"], x["with"]), {"kind": "COEXIST", "source": x["source"], "note_ko": x.get("note_ko"), "from": "pack.coexistence"})
        for x in p.get("differential") or []:
            if x.get("coexistence"):
                out.setdefault((p["disease"], x["candidate"]), {"kind": "COEXIST", "source": x["source"], "note_ko": x.get("why_ko"), "from": "pack.differential"})
    return out


def _n_literals(qk_dz, pack):
    """새 질환 N 의 근거 literal(의심 규칙 + 진단 기준) — 질환별 지식에서."""
    s = set()
    for rl in (qk_dz or {}).get("supporting") or []:
        for g in rl["all_of"]:
            s |= set(g if isinstance(g, list) else [g])
    for c in (pack or {}).get("criteria") or []:
        s |= {x.lstrip("-") for x in c["all_of"] if not x.startswith("state:")}
    return s


def _temporal(case, k, lab_codes, T):
    """검사별 새 이상(이전 결과 정상 → 최신 이상) · 관찰 변화(이전 ABSENT → 현재 PRESENT). 결과 가용 시각이 판단 시점 이전인 것만."""
    from datetime import timedelta
    inv = {v: kk for kk, v in lab_codes.items()}
    by = {}
    for it in case["items"]:
        if it.get("kind") != "LAB" or it.get("value") is None or it.get("state") == "PENDING":
            continue
        a = it.get("available_at")
        if a is None or a > T or not it.get("ref"):
            continue
        lo, hi = it["ref"]
        ab = (hi is not None and float(it["value"]) > float(hi)) or (lo is not None and float(it["value"]) < float(lo))
        by.setdefault(inv.get(it["code"], it["code"]), []).append((it["collected_at"], ab))
    new_tests = set()
    for t, xs in by.items():
        xs.sort()
        if xs and xs[-1][1] and any((not ab) and c <= xs[-1][0] - timedelta(hours=48) for c, ab in xs[:-1]):
            new_tests.add(t)
    obs_new = set()
    seen = {}
    for it in sorted((x for x in case["items"] if x.get("kind") == "OBS"), key=lambda x: x["at"]):
        if it["status"] == "ABSENT":
            seen[it["code"]] = "ABSENT"
        elif it["status"] == "PRESENT" and seen.get(it["code"]) == "ABSENT":
            obs_new.add(it["code"])
    lits = set(obs_new)
    for lit, tests in (k.get("literal_tests") or {}).items():
        if new_tests & set(tests):
            lits.add(lit)
    return lits, sorted(new_tests)


def derived_lab(case, k, lab_codes, T):
    """combo_b11.yaml derived_lab_literals(일반 규칙형). 단위·가용 시각 확인된 결과만. 값 없음 = UNKNOWN."""
    from datetime import timedelta
    out = {}
    for d in k.get("derived_lab_literals") or []:
        code = (lab_codes or {}).get(d["test"], d["test"])
        xs = sorted(((it["collected_at"], float(it["value"])) for it in case["items"] if it.get("kind") == "LAB" and it.get("code") == code
                     and it.get("value") is not None and it.get("available_at") is not None and it["available_at"] <= T and it.get("unit")),
                    key=lambda z: z[0])
        if not xs:
            out[d["id"]] = "UNKNOWN"
            continue
        if d["rule"] == "latest_ratio_to_prior_min":
            t1, v1 = xs[-1]
            lo, hi = d["prior_window_days"]
            prior = [v for t, v in xs[:-1] if t1 - timedelta(days=hi) <= t <= t1 - timedelta(days=lo)]
            out[d["id"]] = "UNKNOWN" if not prior else ("PRESENT" if v1 >= d["ratio"] * min(prior) else "ABSENT")
        else:
            raise ValueError(f"알 수 없는 규칙형 {d['rule']}")
    return out


def _any_components():
    """질병 지식 묶음의 ANY 소견(하위 literal 중 하나) — 설명 관계 상속용."""
    out = {}
    for p in R.packs():
        for kk, f in (p.get("findings") or {}).items():
            if f.get("kind") == "ANY":
                out[kk] = list(f["of"])
    return out


def decide(r, case, T, existence, susp, *, known_conditions=(), working_dx=(), lab_codes=None, lit_status=None, ablate=(), info=True,
           susp_fn=None):
    """복합질환 검토 결과. lit_status(lit) → PRESENT/ABSENT/UNKNOWN(엔진 literal + 파생). susp = suspicion_b11.evaluate 결과."""
    k = knowledge()
    ab = set(ablate)
    packs = R.pack_by_concept()
    dl = derived_lab(case, k, lab_codes, T)
    _ls = lit_status
    lit_status = lambda l: dl[l] if l in dl and _ls(l) == "UNKNOWN" else _ls(l)  # noqa: E731
    qk = Q.knowledge()["diseases"]
    rel_all = {} if "relation" in ab else {**_pack_relations(), **{(e, x["with"]): {**x, "from": "combo_b11"} for e, p in k["profiles"].items() for x in p.get("relations") or []}}
    # 1) 기존 질환
    known = {c["concept"]: c for c in known_conditions if c.get("concept")}
    for e, p in k["profiles"].items():
        if e not in known and any(lit_status(l) == "PRESENT" for l in p.get("recognized_by") or []):
            known[e] = {"concept": e, "basis": "HISTORY_LITERAL"}
    existing = sorted(e for e in known if e in k["profiles"] or e in qk)
    exacerb_concepts = {k["profiles"][e].get("exacerbation_concept") for e in existing if e in k["profiles"]} - {None}
    ex_rows, explains = [], {}
    for e in existing:
        p = k["profiles"].get(e) or {}
        base = {l for x in p.get("explains") or [] for l in x["literals"]}
        exl = {l for x in p.get("exacerbation") or [] for l in x["literals"]}
        exac_present = sorted(l for l in exl if lit_status(l) == "PRESENT")
        explains[e] = set() if "scope" in ab else base | (exl if exac_present else set())
        ex_rows.append({"concept": e, "label": (packs.get(e) or {}).get("label_ko") or qk.get(e, {}).get("label_ko") or e, "basis": known[e].get("basis", "KNOWN_CONDITION"),
                        "since": known[e].get("since"), "current_state": "EXACERBATION_SUPPORTED" if exac_present else "BASELINE",
                        "exacerbation_findings": exac_present, "explains_present": sorted(l for l in base | exl if lit_status(l) == "PRESENT"),
                        "profile": "REGISTERED" if e in k["profiles"] else "NO_PROFILE(설명 범위 지식 없음 — 설명 관계 평가 불가)"})
    anyc = _any_components()

    def explained(l, e):
        if l in explains[e]:
            return True
        subs = [x for x in anyc.get(l, []) if lit_status(x) == "PRESENT"]
        return bool(subs) and all(explained(x, e) for x in subs)
    contra_impl = {} if "contra" in ab else {l: set(x.get("implicates") or []) for e in existing for x in (k["profiles"].get(e) or {}).get("course_contradicts") or [] for l in x["literals"]}
    contra_lits = {} if "contra" in ab else {l: e for e in existing for x in (k["profiles"].get(e) or {}).get("course_contradicts") or [] for l in x["literals"]}
    tmp_lits, new_tests = (set(), []) if "temporal" in ab else _temporal(case, k, lab_codes or {}, T)
    # 2)·3) 새 질환 후보
    present_all = set()
    cands, others = [], []
    for n in sorted(qk):
        if n in existing or n in exacerb_concepts:
            continue
        nl = _n_literals(qk.get(n), packs.get(n))
        risk = {x["literal"] for x in (packs.get(n) or {}).get("risk_factors") or []}
        pres = {l for l in nl | risk if lit_status(l) == "PRESENT"} - set(k.get("information_state_literals") or [])
        present_all |= pres
        pres |= {l for l, ns in contra_impl.items() if n in ns and lit_status(l) == "PRESENT"}       # 경과 모순 소견이 N 을 가리킴(지식 implicates)
        expl_by = {l: sorted(e for e in existing if explained(l, e)) for l in pres}
        shared = sorted(l for l in pres - risk if expl_by[l])
        dist = sorted(l for l in pres - risk if not expl_by[l])
        contra = sorted(l for l in pres if l in contra_lits)
        temporal = sorted(l for l in pres if l in tmp_lits)
        risk_p = sorted(pres & risk)
        rels = [{"existing": e, **rel_all[(e, n)]} for e in existing if (e, n) in rel_all]
        s = susp[n]
        b = s["state"]
        refuted = s.get("refuted") and "refute" not in ab
        a = str(existence.get(n) or "")
        if a.startswith(("CRITERIA_MET", "CHRONICITY_CRITERIA_MET")):
            tier, why = "T1", "진단 기준 충족(A)"
        elif refuted:
            tier, why = "REFUTED", "; ".join(x["label"] for x in s["against"] if x["strength"] == "STRONG")
        elif b == "SUPPORTED" and (dist or contra):
            tier, why = "T2", "의심 근거 있음 + 기존 질환으로 설명되지 않는 근거"
        elif b == "SUPPORTED" and shared and not dist and (rels or temporal):
            tier, why = "T3", "의심 근거가 모두 기존 질환과 공유 — 관계·시간 변화가 있어 가려질 수 있음"
        elif b == "INFO_NEEDED" and (dist or contra) and (rels or temporal or risk_p):
            tier, why = "T3", "구별 정보 부족이지만 기존 질환으로 설명되지 않는 소견 + 관계·시간 변화·위험인자"
        elif contra:
            tier, why = "T3", "기존 질환의 예상 경과와 모순되는 소견이 이 질환을 가리킴(의심 규칙 미충족이어도 검토)"
        elif b in ("SUPPORTED", "INFO_NEEDED"):
            tier, why = "INFO_ONLY", "후보 아님 — 근거가 기존 질환으로 설명 가능(공유)하거나 관계·변화 없음"
        else:
            tier, why = "NONE", "근거 없음"
        row = {"concept": n, "label": s["label"], "tier": tier, "tier_ko": TIER_KO[tier], "why": why, "criteria_status": existence.get(n), "suspicion_state": b,
               "distinguishing": dist, "shared": shared, "contradicts_existing": [{"literal": l, "existing": contra_lits[l]} for l in contra],
               "new_or_worsening": temporal, "risk_factors_present": risk_p, "relations": rels,
               "explained_by": {l: v for l, v in expl_by.items() if v}, "supporting_rules": [x for x in s["rules"] if x["status"] in ("SATISFIED", "PARTIAL")],
               "against": s["against"], "missing_for_distinction": s["missing_for_distinction"], "missing_labels": s.get("missing_for_distinction_labels"),
               "safety_acute": (packs.get(n) or {}).get("activity_type") == "ACUTE" or bool((qk.get(n) or {}).get("acute")),
               "actions": s.get("actions"), "safety_actions": s.get("safety_actions"), "dropped_already_available": s.get("dropped_already_available")}
        (cands if tier in TIER_ORDER else others).append(row)
    cands.sort(key=lambda x: (TIER_ORDER[x["tier"]], not x["contradicts_existing"], not x["new_or_worsening"], not x["safety_acute"], x["concept"]))
    for i, c in enumerate(cands, 1):
        c["rank"] = i
    # 소견 관계표
    findings = []
    for l in sorted(present_all | {l for e in ex_rows for l in e["explains_present"]}):
        rel = []
        for e in existing:
            if explained(l, e):
                rel.append(f"EXPLAINED_BY:{e}")
        users = sorted(x["concept"] for x in cands + others if l in x["shared"])
        dist_for = sorted(x["concept"] for x in cands + others if l in x["distinguishing"])
        if users:
            rel.append("SHARED:" + ",".join(users))
        if dist_for:
            rel.append("DISTINGUISHING:" + ",".join(dist_for))
        if existing and not any(explained(l, e) for e in existing):
            rel.append("UNEXPLAINED_BY_EXISTING")
        if l in contra_lits:
            rel.append(f"CONTRADICTS:{contra_lits[l]}")
        if l in tmp_lits:
            rel.append("NEW_OR_WORSENING")
        findings.append({"literal": l, "label": _label(l), "relations": rel,
                         "note": "설명 가능 ≠ 원인 확정" if any(x.startswith("EXPLAINED_BY") for x in rel) else ""})
    not_eval = sorted({l for x in cands + others if x["tier"] in ("T3", "INFO_ONLY") for l in x["missing_for_distinction"]})
    # 4) 가설 비교
    hyps = []
    for e in ex_rows:
        unexpl = sorted({l for x in cands for l in x["distinguishing"]} | {c["literal"] for x in cands for c in x["contradicts_existing"]})
        hyps.append({"id": f"H0:{e['concept']}", "kind": "H0_EXISTING_ONLY", "label": f"{e['label']} 단독(기저 상태)", "explains": e["explains_present"],
                     "unexplained": unexpl, "against": ([f"악화 표지 관측: {', '.join(map(_label, e['exacerbation_findings']))}"] if e["exacerbation_findings"] else []) +
                     ([f"설명되지 않는 근거 {len(unexpl)}개"] if unexpl else []), "status": "SUPPORTED_BY_EXPLAINED" if not unexpl and not e["exacerbation_findings"] else "WEAKENED"})
        hyps.append({"id": f"H1:{e['concept']}", "kind": "H1_EXISTING_EXACERBATION", "label": f"{e['label']} 악화",
                     "support": e["exacerbation_findings"], "unexplained": unexpl,
                     "status": "SUPPORTED" if e["exacerbation_findings"] else ("NOT_APPLICABLE(악화 표지 지식 없음)" if not (k["profiles"].get(e["concept"]) or {}).get("exacerbation") else "NO_SUPPORT_OBSERVED")})
        for c in cands:
            hyps.append({"id": f"H2:{e['concept']}+{c['concept']}", "kind": "H2_COEXISTING_NEW", "label": f"{e['label']} + {c['label']} 공존",
                         "support": c["distinguishing"] + [x["literal"] for x in c["contradicts_existing"]] + c["new_or_worsening"], "shared": c["shared"],
                         "relations": [x for x in c["relations"] if x["existing"] == e["concept"]], "against": [x["label"] for x in c["against"]],
                         "unknown": c["missing_for_distinction"], "status": c["tier"]})
            if c["distinguishing"] and not c["shared"] and not e["explains_present"]:
                hyps.append({"id": f"H3:{c['concept']}", "kind": "H3_OTHER_PRIMARY", "label": f"{c['label']} 이 현재 소견의 주원인일 수 있음",
                             "support": c["distinguishing"], "note": "기존 질환이 설명하는 현재 소견이 없음", "status": c["tier"]})
    out = {"existing": ex_rows, "working_diagnoses": [{"label": w, "use": "검토 대상 — 근거로 쓰지 않음"} for w in working_dx],
           "candidates": cands, "not_candidates": [x for x in others if x["tier"] != "NONE"], "findings": findings, "not_evaluable": not_eval,
           "new_test_abnormalities": new_tests, "hypotheses": hyps, "ablate": sorted(ab),
           "policy": "후보 = T1~T3(결정 규칙). 확률·가중치 없음. 설명 가능 ≠ 원인 확정. 의사 잠정 진단은 근거 아님. 검사 제안은 의료 행위 지시가 아님"}
    if info and susp_fn is not None and existing:
        out["information"] = info_select(out, susp_fn, lit_status)
    return out


def _label(l):
    import engine_b03 as E3
    return Q.Q10.DERIVED_KO.get(l) or E3.CRIT_LABEL.get(l, l)


def info_select(res, susp_fn, lit_status):
    """복합질환 구별 정보: 후보·정보 부족 질환의 미확인 literal 마다 가정 입력으로 tier 변화(확률 없음). susp_fn(override, ablate_info) → decide 재계산 결과의 tier 사전."""
    rows = []
    targets = [x for x in res["candidates"] + res["not_candidates"] if x["tier"] in ("T2", "T3", "INFO_ONLY")]
    base = {x["concept"]: x["tier"] for x in res["candidates"] + res["not_candidates"]}
    lits = sorted({l for x in targets for l in x["missing_for_distinction"]})
    for l in lits:
        if lit_status(l) != "UNKNOWN":
            continue
        out = {}
        for v in ("PRESENT", "ABSENT"):
            t = susp_fn({l: v})
            out[v] = {c: t.get(c, "NONE") for c in sorted({x["concept"] for x in targets})}
        changes = {c: {"now": base.get(c), "if_present": out["PRESENT"][c], "if_absent": out["ABSENT"][c]} for c in out["PRESENT"]
                   if out["PRESENT"][c] != base.get(c) or out["ABSENT"][c] != base.get(c)}
        hyp = []
        for c, ch in changes.items():
            if ch["if_present"] in TIER_ORDER and (ch["now"] not in TIER_ORDER or TIER_ORDER[ch["if_present"]] < TIER_ORDER.get(ch["now"], 9)):
                hyp.append(f"있으면 공존 가설(H2: {c}) 지지 강화")
            if ch["if_absent"] not in TIER_ORDER and ch["now"] in TIER_ORDER:
                hyp.append(f"없으면 {c} 후보 해제 → 기존 질환 단독·악화(H0/H1) 쪽")
        rows.append({"literal": l, "label": _label(l), "for_hypotheses": sorted(c for c in out["PRESENT"] if l in next(x for x in targets if x["concept"] == c)["missing_for_distinction"]),
                     "why_missing": "미확인(기록·결과 없음)", "decision_change": changes, "effect": hyp or ["판단 변화 없음(이 정보만으로는 후보 단계가 바뀌지 않음)"],
                     "changes_decision": bool(changes), "note": "검사·질문 제안 — 의료 행위 지시 아님. 결과 확률을 모르므로 기대 정보 이득은 계산하지 않음"})
    rows.sort(key=lambda x: (not x["changes_decision"], x["literal"]))
    return rows

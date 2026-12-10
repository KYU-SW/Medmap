"""EXP-DO-08 CDSS 계열 비교군(PREREG_08 §6 B1·B2·B3·B6·B7) + MedMap 파생 특징(F6) + Wells·Geneva 범위. 엔진·지식·STEP 4 adi 는 import 만(무수정).

입력 기록: EXP-DO-07 R3b 조건(계산 eGFR 추가 + 값 없는 기록 eGFR 보존 개념 이동)을 그대로 — 07 에서 결과 확인 후 정한 조건이지만 08 에서는 성능 확인 전 고정.
순서 점수: SUPPORTED·CONFLICT 3 / UNKNOWN·NOT_APPLICABLE 2(판단 보류) / WEAKENED 1 / EXCLUDED 0.
B6 M_ADI 소견 역할은 K1 지식 구조에서 기계적으로 도출(adi_kb) — 새 의학 규칙·가중치 없음, mandatory_n 없음.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for p in (EXP / "exp_do04_r1_step3", EXP / "exp_do06_utilization", EXP / "exp_do07_timing_cohort", EXP / "exp_do05_step4"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

STATUS_SCORE = {"SUPPORTED": 3, "CONFLICT": 3, "UNKNOWN": 2, "NOT_APPLICABLE": 2, "WEAKENED": 1, "EXCLUDED": 0}
ADI_SCORE = {"REVIEW_MANDATORY": 5, "REVIEW_DISCRIMINATING_MULTI_SOURCE": 4, "REVIEW_DISCRIMINATING": 3, "REVIEW_SHARED_ONLY": 2, "HOLD_INFO": 1,
             "NO_SIGNAL": 0, "NO_ADDITIONAL_SIGNAL": 0, "NO_REVIEW_REFUTED": 0}
SUPPORT_KINDS = ("rec", "cue", "risk")          # nonspec 결론 전제는 엔진에서도 PE 지지 상태를 만들지 않음 → M_ADI 지지 소견에서 제외(사전 등록 §6 B6)
CHRONIC_MODULES = ("copd", "ckd04a", "t2d04a")
F6_NAMES = ([f"mm_pe_{s}" for s in ("SUPPORTED", "CONFLICT", "UNKNOWN", "WEAKENED", "EXCLUDED", "NOT_APPLICABLE")]
            + [f"mm_{m}_supported" for m in CHRONIC_MODULES]
            + [f"mm_pe_fired_{k}" for k in ("nonspec", "cue", "risk", "weak", "noinfo", "rec", "other")]
            + ["mm_pe_not_fired_unknown", "mm_pe_not_fired_pending", "mm_review_actions", "mm_pe_support_sources",
               "adi_score", "adi_n_shared", "adi_n_discriminating", "adi_n_disc_sources", "adi_n_info_requests"])


def kind_of(conclusion: str) -> str:
    k = conclusion.split(":", 1)[0]
    return k if k in ("nonspec", "cue", "risk", "weak", "noinfo", "rec") else "other"


def adi_kb(kb):
    """K1 → adi.Finding 사전. 개념(MM:·LAB:)별: supports_n = PE 모듈 지지 결론 규칙의 긍정 전제, refutes_n = PE 모듈 weak 결론 규칙의 전제,
    explains = {N} ∪ ({C_STATE} if 만성 모듈 규칙 전제에도 쓰임)."""
    import adi as AD
    sup, ref, chronic, allc = set(), set(), set(), set()
    for r in kb.rules:
        prem = [p for p in tuple(r.premises) + tuple(r.conditions)]
        for p in prem:
            c = p.lstrip("-")
            if not (c.startswith("MM:") or c.startswith("LAB:")):
                continue
            allc.add(c)
            if r.module_id == "pe" and not p.startswith("-") and p in r.premises:
                k = kind_of(r.conclusion)
                if k in SUPPORT_KINDS and "PE" in r.conclusion:
                    sup.add(c)
                elif k == "weak":
                    ref.add(c)
            if r.module_id in CHRONIC_MODULES:
                chronic.add(c)
    out = {}
    for c in sorted(allc):
        ex = {"N"} if (c in sup or c in ref) else set()
        if c in chronic:
            ex.add("C_STATE")
        out[c] = AD.Finding(c, frozenset(ex), supports_n=c in sup, refutes_n=c in ref and c not in sup)
    return out


def _root(e):
    pv = dict(e.provenance or ())
    par = (pv.get("parents") or "").split(",")[0]
    return par or getattr(e, "source_event_key", None) or pv.get("source_row_key") or e.event_id


def adi_obs(rv, fkb):
    import adi as AD
    out = []
    for e in rv.events:
        c = e.concept
        if c in fkb and e.status in ("PRESENT", "ABSENT", "UNCERTAIN", "PENDING", "UNINTERPRETABLE"):
            out.append(AD.Obs(e.event_id, c, e.status, _root(e)))
    return out


def flat_pe_status(fl) -> str:
    cl = fl.claims or {}
    acc = {k.split(":", 1)[0] for k, v in cl.items() if v == "ACCEPTED" and k.endswith(":MM:PE")}
    if acc & {"rec", "cue", "risk"}:
        return "SUPPORTED"
    if "weak" in acc:
        return "WEAKENED"
    return "UNKNOWN"


def support_sources(res, module="pe", kinds=("cue", "risk", "rec"), kb=None) -> int:
    """PE 지지 규칙 근거의 서로 다른 원본 사건 수(evidence 의 원천 키 기준 중복 제거)."""
    concl = {f"{r.module_id}/{r.rule_id}": r.conclusion for r in kb.rules} if kb is not None else {}
    src = set()
    for k, ev in (res.evidence or {}).items():
        if not k.startswith(f"{module}/"):
            continue
        if concl and kind_of(concl.get(k, "")) not in kinds:
            continue
        for item in ev:
            src.add(item[0])
    return len(src)


def record_at(cx, C, T, egfr_events):
    """EXP-DO-07 R3b 와 같은 기록."""
    import run_06 as R6
    import run_07 as R7
    ex = tuple(R7.reconcept_unstructured(e) for e in tuple(C["extra"]) + tuple(egfr_events))
    return R6.interp(cx, R6.pre_record(cx, C["case3"], ex, T, "MAP-04A", False, R6.UNIT_ALIAS))


def evaluate_at(cx, rv, fkb, meta_hr=None, st_scores=None):
    """한 사례·한 시점 → {비교군 점수, 상태, F6 특징, 실패 분석용 관측 특성}."""
    import adi as AD
    import run_04r1_v4 as V4
    import lib_07 as L
    kb, s = cx.K["K1"]
    fk, fs = cx.K["FLAT"]
    b2 = cx.EF.evaluate(kb, s, rv, "04B-B0")[0]
    b1 = V4.independent(cx, rv)
    pk, ps = cx.single["pe"]
    b1pe = cx.EF.evaluate(pk, ps, rv, "04B-B0")[0]
    fl = cx.EF.evaluate(fk, fs, rv, "04B-B0")[0]
    st = {"B1": b1.decisions["pe"].status if "pe" in b1.decisions else "NOT_APPLICABLE",
          "B2": b2.decisions["pe"].status if "pe" in b2.decisions else "NOT_APPLICABLE",
          "B3": flat_pe_status(fl)}
    ctx = AD.Context(c_present=any(b2.decisions.get(m) is not None and b2.decisions[m].status == "SUPPORTED" for m in ("copd", "ckd04a")), exac_hyp=None)
    ad = AD.m_adi(adi_obs(rv, fkb), fkb, ctx)
    b7_src = support_sources(b1pe, kb=pk)
    sc = {k: STATUS_SCORE.get(v, 2) for k, v in st.items()}
    sc["B6"] = ADI_SCORE[ad.review]
    sc["B7"] = sc["B1"] * 1000 + min(b7_src, 999)                  # 1차 상태, 2차 서로 다른 원본 근거 수(사전식 정렬)
    fired = Counter()
    nfu = nfp = 0
    concl = {(r.module_id, r.rule_id): r.conclusion for r in kb.rules}          # rule_evals 키 = (모듈, rule_id) — rule_id 는 이미 '모듈:…'
    for (m, rid), ev in (b2.rule_evals or {}).items():
        if m != "pe":
            continue
        c = concl.get((m, rid), "")
        if ev.firing.startswith("FIRED"):
            fired[kind_of(c)] += 1
        elif ev.firing == "NOT_FIRED_UNKNOWN":
            nfu += 1
        elif ev.firing == "NOT_FIRED_PENDING":
            nfp += 1
    f6 = {f"mm_pe_{s_}": int(st["B2"] == s_) for s_ in ("SUPPORTED", "CONFLICT", "UNKNOWN", "WEAKENED", "EXCLUDED", "NOT_APPLICABLE")}
    for m in CHRONIC_MODULES:
        f6[f"mm_{m}_supported"] = int(b2.decisions.get(m) is not None and b2.decisions[m].status == "SUPPORTED")
    for k in ("nonspec", "cue", "risk", "weak", "noinfo", "rec", "other"):
        f6[f"mm_pe_fired_{k}"] = float(fired[k])
    f6["mm_pe_not_fired_unknown"] = float(nfu)
    f6["mm_pe_not_fired_pending"] = float(nfp)
    f6["mm_review_actions"] = float(sum(v == "REVIEW" for v in (b2.final_actions or {}).values()))
    f6["mm_pe_support_sources"] = float(support_sources(b2, kb=kb))
    f6["adi_score"] = float(sc["B6"])
    f6["adi_n_shared"] = float(len(ad.shared))
    f6["adi_n_discriminating"] = float(len(ad.discriminating))
    f6["adi_n_disc_sources"] = float(ad.n_disc_sources)
    f6["adi_n_info_requests"] = float(len(ad.info_requests))
    assert list(f6) == F6_NAMES
    ddimer_uninterp = any(e.concept.startswith("MM:DDIMER") and e.status == "UNINTERPRETABLE" for e in rv.events)
    obs = {"pe_cue_risk_fired": fired["cue"] + fired["risk"] + fired["rec"], "nonspec_fired": fired["nonspec"], "not_fired_unknown": nfu,
           "ddimer_uninterpretable": int(ddimer_uninterp), "b1_abstain": int(sc["B1"] == 2), "adi_review": ad.review}
    sco = {}
    if st_scores is not None:
        sco = {"geneva": L.geneva_range(st_scores, meta_hr)[1], "wells": L.wells_range(st_scores, meta_hr)[1]}
    return {"score": sc, "status": st, "f6": f6, "obs": obs, "scores_clin": sco}

"""BASE-11 서비스(연구용) — 동결 BASE-10B 서비스(service_b09, 파일 무수정)를 그대로 실행하고
① 의심 질환 검토를 공통 결함 수정판(suspicion_b11)으로 바꿔 넣고 ② 복합질환 검토(combo_b11)를 더한다.
입력 추가: known_conditions = [{label 또는 concept, since?}] — 기록된 기존 확진 질환(의사 잠정 진단 working_diagnoses 와 별개, 근거로 쓰는 것은 '기록된 확진'뿐)."""
from __future__ import annotations

import b11paths  # noqa: F401
import combo_b11 as C
import registry_b09 as R
import service_b09 as S
import suspicion_b10b as Q10
import suspicion_b11 as Q

VERSION = "base11-combo-0.1.0(research) on " + S.VERSION
LAB_CODES = S.LAB_CODES
InputError = S.InputError
NOT_SUPPORTED_NOTE = S.NOT_SUPPORTED_NOTE


def known_conditions(req) -> list:
    names = R.names()
    out = []
    for i, x in enumerate(req.get("known_conditions") or []):
        c = x.get("concept") or names.get(str(x.get("label") or "").strip().lower())
        out.append({"concept": c, "label": x.get("label"), "since": x.get("since"), "basis": "KNOWN_CONDITION(기록된 확진)", "input_index": i,
                    **({} if c else {"status": "NOT_SUPPORTED"})})
    return out


def _existence(v, r):
    ex = {b["concept"]: b["existence"]["status"] for b in v["reviews"]}
    for dz, a in (r["assessment"].get("diseases") or {}).items():
        if dz not in ex and isinstance(a, dict) and isinstance(a.get("assessment"), str):
            ex[dz] = a["assessment"]
    return ex


def analyze(v, r, case, req, *, fix=True, ablate=(), info=True):
    """의심 검토(fix=True: BASE-11 수정판 / False: BASE-10B 원본) + 복합질환 검토. 반환 (susp, combo)."""
    import review_b09 as RV
    T = case["_T"]
    existence = _existence(v, r)
    aki = S.S8._aki_state(r, T)
    dv = Q10.derived(case, T, aki, LAB_CODES.get("SCR"))

    def lit_with(ov):
        def f(l):
            if l in ov:
                return ov[l]
            if l.startswith("DERIVED:"):
                return dv["status"].get(l, "UNKNOWN")
            s = RV.lit_status(r, l)
            return s if s in ("PRESENT", "ABSENT") else "UNKNOWN"
        return f
    kw = dict(aki_state=aki, deps=v.get("_deps"), lab_codes=LAB_CODES)
    if fix:
        susp = Q.evaluate(r, case, T, existence, **kw)
    else:
        susp = Q10.evaluate(r, case, T, existence, **kw)
        for s in susp.values():
            s.setdefault("refuted", False)
            for a in s["against"]:
                a.setdefault("strength", "WEAK")
    kc = [x for x in known_conditions(req) if x.get("concept")]
    wd = [w["label"] for w in (req.get("_physician_working_diagnoses") if "_physician_working_diagnoses" in req else req.get("working_diagnoses")) or []]

    def susp_fn(ov):
        s2 = Q.evaluate(r, case, T, existence, override=ov, **kw) if fix else susp
        d2 = C.decide(r, case, T, existence, s2, known_conditions=kc, lab_codes=LAB_CODES, lit_status=lit_with(ov), ablate=ablate, info=False)
        return {x["concept"]: x["tier"] for x in d2["candidates"] + d2["not_candidates"]}
    combo = C.decide(r, case, T, existence, susp, known_conditions=kc, working_dx=wd, lab_codes=LAB_CODES, lit_status=lit_with({}), ablate=ablate, info=info,
                     susp_fn=susp_fn)
    return susp, combo


def all_labels() -> list:
    """복합질환 검토는 의사 잠정 진단과 무관해야 함 → 엔진에 지원 질환 전체를 검토 대상으로 넣어 계산(가설은 근거가 아님 — BASE-10B 시험). 질환 목록은 지식에서."""
    return sorted({p["label_ko"] for p in R.packs()} | {v["label"] for k, v in S.EXISTING.items() if v.get("level") != "L0"})


def eval_request(req) -> dict:
    T = req["as_of"]
    return {**{k: v for k, v in req.items() if k not in ("previous",)}, "working_diagnoses": [{"label": l, "entered_at": T} for l in all_labels()],
            "_physician_working_diagnoses": req.get("working_diagnoses") or []}


def run(req, *, fix=True, ablate=(), info=True):
    req = eval_request(req)
    case = S.to_case(req)
    v, r, blocked = S._run(case)
    if blocked:
        return None, None, blocked, None
    susp, combo = analyze(v, r, case, req, fix=fix, ablate=ablate, info=info)
    return susp, combo, None, _existence(v, r)


def review(req: dict) -> dict:
    """제품 API: BASE-10B 전체 출력 + 의심 검토(수정판) + combo_review. BASE-10B 의 suspicion_view 를 실행 중에만 수정판으로 대체(파일 무수정)."""
    cur = run(req)
    prev = run(req["previous"]) if req.get("previous") else None
    queue = [cur] + ([prev] if prev else [])
    holder = {"combo": cur[1], "prev_combo": prev[1] if prev else None}

    def sv(v, r, case):                                  # BASE-10B review 가 현재 → 이전 순서로 부름 — 같은 순서로 전체 질환 계산 결과를 돌려줌
        susp, _, _, ex = queue.pop(0) if queue else (None, None, None, None)
        return {"by_disease": susp, "candidates": Q.candidates(susp, ex),
                "policy": "BASE-11 공통 결함 수정판(반박 강도·정보 계기 분리). 의심 상태는 확정 진단 아님. 지원 질환 전체 기준(의사 잠정 진단과 무관)"}
    orig = S.suspicion_view
    S.suspicion_view = sv
    try:
        out = S.review({k: v for k, v in req.items() if k != "known_conditions"} | ({"previous": {kk: vv for kk, vv in req["previous"].items() if kk != "known_conditions"}}
                                                                                    if req.get("previous") else {}))
    finally:
        S.suspicion_view = orig
    out["version"] = VERSION
    out["known_conditions"] = known_conditions(req)
    out["combo_review"] = holder.get("combo")
    if req.get("previous") and holder.get("prev_combo") is not None:
        a, b = holder["prev_combo"], holder["combo"]
        ta = {x["concept"]: x["tier"] for x in a["candidates"] + a["not_candidates"]}
        tb = {x["concept"]: x["tier"] for x in b["candidates"] + b["not_candidates"]}
        out["combo_review"]["changes_from_previous"] = [{"concept": c, "before": ta.get(c, "NONE"), "after": tb.get(c, "NONE")} for c in sorted(set(ta) | set(tb))
                                                        if ta.get(c, "NONE") != tb.get(c, "NONE")]
    return out


def __getattr__(name):
    return getattr(S, name)

"""85회차 공통 채점기(지시 15·18절). 기대 항목 포함 여부만 보는 채점을 쓰지 않는다.
정답(필드별): must(반드시 포함) · allowed(허용 가능한 대체·추가) · forbidden(반드시 포함하지 않음) · complete(정답 범위 완전 정의 여부) · not_evaluable(평가 불가 사유)
                · reasons{항목: 허용 이유 집합}(항목은 맞아도 이유가 틀리면 오답) · sources{항목: 출처 id}(출처 불일치면 오답)
출력 항목: 각 필드 = 집합 또는 {항목: {"reason": ..., "source": ...}}.
판정: PASS / FAIL / NOT_EVALUATED(정답 없음 — 자동 통과 금지).
사례 판정: FULL_PASS(평가 대상 필드 전부 PASS · 금지 없음 · 설명 오류 0 · 계약 위반 0 · NOT_EVALUATED 필드 0)
          EVALUATED_PASS(평가된 필드는 모두 PASS 이나 NOT_EVALUATED 필드 있음 — 전체 기능 검증 아님)
          FAIL(어느 하나라도 실패) · NOT_EVALUATED(평가된 필드 없음)."""
from __future__ import annotations


def _items(x):
    if x is None:
        return {}
    if isinstance(x, dict):
        return x
    return {i: {} for i in x}


def score_field(out, gold):
    if gold is None or gold.get("not_evaluable"):
        return {"result": "NOT_EVALUATED", "why": (gold or {}).get("not_evaluable") or "정답 없음"}
    O = _items(out)
    must, allowed, forb = set(gold.get("must") or []), set(gold.get("allowed") or []), set(gold.get("forbidden") or [])
    errs = []
    miss = sorted(must - set(O))
    if miss:
        errs.append(("MISSING_REQUIRED", miss))
    bad = sorted(forb & set(O))
    if bad:
        errs.append(("FORBIDDEN_PRESENT", bad))
    extra = sorted(set(O) - must - allowed - forb)
    if gold.get("complete") and extra:
        errs.append(("UNEXPECTED_OUTPUT", extra))
    for k, ok_reasons in (gold.get("reasons") or {}).items():
        if k in O and O[k].get("reason") not in set(ok_reasons):
            errs.append(("WRONG_REASON", k, O[k].get("reason")))
    for k, src in (gold.get("sources") or {}).items():
        if k in O and O[k].get("source") is not None and O[k].get("source") != src:
            errs.append(("SOURCE_MISMATCH", k, O[k].get("source")))
    return {"result": "FAIL" if errs else "PASS", "errors": errs, "unverified_extra": [] if gold.get("complete") else extra}


def score_case(outputs, golds, claim_errors=(), contract_violations=(), future_info_used=False):
    F = {f: score_field(outputs.get(f), g) for f, g in golds.items()}
    for f in outputs:
        if f not in F:
            F[f] = {"result": "NOT_EVALUATED", "why": "정답 필드 없음"}
    res = [v["result"] for v in F.values()]
    hard = list(claim_errors) + list(contract_violations) + ([("FUTURE_INFO_USED",)] if future_info_used else [])
    if "FAIL" in res or hard:
        case = "FAIL"
    elif "PASS" not in res:
        case = "NOT_EVALUATED"
    elif "NOT_EVALUATED" in res:
        case = "EVALUATED_PASS"
    else:
        case = "FULL_PASS"
    return {"case": case, "fields": F, "hard_errors": hard,
            "n_fields": len(F), "n_evaluated": sum(1 for r in res if r != "NOT_EVALUATED"), "n_pass": res.count("PASS")}


def summarize(cases):
    """사례 목록 → 평가 범위와 성공률을 함께. 같은 환자 변형은 호출자가 patient 키로 묶어 넘긴다(독립 집계 금지)."""
    from collections import Counter
    c = Counter(x["case"] for x in cases)
    n = len(cases)
    return {"n_cases": n, "FULL_PASS": c["FULL_PASS"], "EVALUATED_PASS": c["EVALUATED_PASS"], "FAIL": c["FAIL"], "NOT_EVALUATED": c["NOT_EVALUATED"],
            "full_pass_rate": (c["FULL_PASS"] / n) if n else None,
            "fields_evaluated": sum(x["n_evaluated"] for x in cases), "fields_total": sum(x["n_fields"] for x in cases)}

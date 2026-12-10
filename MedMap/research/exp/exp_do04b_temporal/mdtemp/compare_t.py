"""비교기(평가 전용): compare_fix + 실제 발화 규칙 + 공통 규칙의 활성 상태 + 제외·미확인 사유(정정·철회·시간 정책).
판단이 같아도 근거(evidence: 시점·출처·파생 부모)·시간 정보가 다르면 불일치."""
from md04bfix import compare_fix as CF


def fired(r):
    return {f"{k[0]}/{k[1]}" for k, e in (r.rule_evals or {}).items() if e.firing.startswith("FIRED")}


def compare(b0, x) -> dict:
    d = CF.compare(b0, x)
    if fired(b0) != fired(x):
        d["fired"] = sorted(fired(b0) ^ fired(x))
    common = set(b0.rule_evals or {}) & set(x.rule_evals or {})
    act = [f"{k[0]}/{k[1]}" for k in common if (b0.rule_evals[k].activation, b0.rule_evals[k].firing) != (x.rule_evals[k].activation, x.rule_evals[k].firing)]
    if act:
        d["activation"] = sorted(act)
    for k in ("excluded_reasons",):
        if getattr(b0, k, None) != getattr(x, k, None):
            d[k] = [getattr(b0, k, None), getattr(x, k, None)]
    return d

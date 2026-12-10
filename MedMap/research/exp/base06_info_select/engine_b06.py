"""BASE-06 실행 경로 = BASE-05 경로(engine_b05.run, 04B-B0 엔진·카탈로그 b05·eGFR 하한 해석) 그대로 + 지식 묶음 K_B06(가설 경로 분리 hyp_guard_b06).
새 추론 엔진 없음. K_B04·K_B05 도 같은 문맥에 남겨 비교·재현에 쓴다."""
from __future__ import annotations

import b06paths  # noqa: F401
import engine_b03 as E3
import engine_b04 as E4
import engine_b05 as E5
import hyp_guard_b05 as HG5
import hyp_guard_b06 as HG6
import kmod_v2 as KM
import labresult_b04 as LR


def context(*, missing_unit_policy: bool | None = None, extra_modules=()):
    from md04a import labs as LB
    E5.use_catalog_b05()
    cx = E3.context()
    d = E4.doc_b04()
    KM.validate(d)
    raw = KM.extend(cx.b03_modules, d) + KM.new_modules(d) + list(extra_modules)
    b04, cx.hyp_state_separation = E4.separate_hypothesis_states(raw)
    b05, cx.hyp_guard_b05 = HG5.guard(raw)
    b06, cx.hyp_guard_b06 = HG6.separate(raw)
    for k, ms in (("K_B04", b04), ("K_B05", b05), ("K_B06", b06)):
        cx.K[k] = cx._kb(ms, {"labs_spec": LB.spec()})
    cx.rules_by_kb = {k: {(r.module_id, r.rule_id): r for m in ms for r in m.rules} for k, ms in (("K_B04", b04), ("K_B05", b05), ("K_B06", b06))}
    cx.b03_rules_orig = dict(cx.b03_rules)
    cx.b03_rules = dict(cx.rules_by_kb["K_B06"])
    cx.raw_modules = raw
    pol = LR.catalog()["concepts"]["EGFR"].get("b05_missing_unit_policy", {})
    cx.b05_missing_unit_policy = bool(pol.get("enabled")) if missing_unit_policy is None else missing_unit_policy
    return cx


def run(cx, *, kb_key="K_B06", **kw):
    r = E5.run(cx, kb_key=kb_key, **kw)
    r["_rules"] = cx.rules_by_kb[kb_key]
    return r


def evidence_view(r) -> dict:
    """객관 근거 보기: @HYP·blocked 가 아닌 발화 규칙과 원 이름 literal 값(가설 사건 제외). 가설만 바꿨을 때 같아야 한다."""
    b, rec = r["_result"], r["_record"]
    fired = sorted(f"{k[0]}:{k[1]}" for k, e in (b.rule_evals or {}).items() if e.firing == "FIRED" and not k[1].endswith(HG6.HYP)
                   and not (r["_rules"].get(k) and (r["_rules"][k].conclusion.endswith(HG6.HYP) or r["_rules"][k].conclusion.startswith("blocked:"))))
    lits = {k: v[0] for k, v in (r["extra_report"].literals.items() if r.get("extra_report") else [])}
    acts = {a: s for a, s in (b.final_actions or {}).items() if not a.endswith(HG6.HYP)}
    dec = dict(r["decisions"])
    return {"fired_evidence_rules": fired, "interp_literals": lits, "actions_evidence": acts, "decisions": dec}


def hypothesis_leaks(cx, r) -> list:
    """BASE-06 검증기: 원 이름(근거) 결론을 낸 발화 규칙 중 의사 가설 사건까지 경로가 닿는 것(직접·혼합·검토 권고 경유 포함). 0 이어야 함."""
    import evidence_deps_b05 as ED
    deps = ED.Deps(cx, r)
    out = []
    for rid, k in deps.fired.items():
        c = deps.rules[k].conclusion
        if c.endswith(HG6.HYP) or c.startswith("blocked:"):
            continue
        if _hyp_reachable(deps, rid):
            out.append({"rule": rid, "conclusion": c})
    return out


def _hyp_reachable(deps, rid) -> bool:
    """정방향 경로에서 '원 이름' literal 만 따라가며(=@HYP 변형으로 넘어가지 않고) 가설 사건에 닿는지. BASE-05 Deps.ancestors 와 같은 간선."""
    seen, stack = set(), [rid]
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        if deps.node_kind.get(x) == "HYPOTHESIS":
            return True
        if x.startswith("lit:"):
            stack += deps.literal_sources(x[4:])
        elif x in deps.fired:
            stack += [f"lit:{i}" for i in deps.rule_inputs(x)]
        elif x in deps.events:
            stack += deps.parents.get(x, [])
    return False

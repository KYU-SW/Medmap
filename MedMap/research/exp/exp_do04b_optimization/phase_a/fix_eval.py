"""PHASE A 평가·후처리 수정(04·04A 코드 무수정, 이 파일만 추가).

1 행동 조합 판정(04 B4 결함: MUTEX 행동 a·b 가 각각 단독 허용이면 둘 다 RECOMMENDED 로 표시됨 — 04 C17 에서 재현)
  최대 실행 가능 조합들(CSP)로 행동별 상태를 다시 매긴다:
    ALLOWED_IN_ALL   모든 최대 조합에 포함(다른 권고와 함께 실행 가능)
    ALTERNATIVE      일부 조합에만 포함(서로 대안 — 동시 권고 아님, 우선순위 근거 없으면 검토 요청)
    FORBIDDEN        어떤 조합에도 없음 / UNDETERMINED 정보 부족
2 검사 활용 지표 L5a~L5e(04A mark_rule_use 는 '규칙 파일에 literal 이 있는가'만 봄 = L5a)
    L5a 실행 가능 규칙이 그 literal 사용  L5b 그 규칙의 적용 조건이 이 환자에서 모두 참  L5c 규칙이 실제 발화(성립)하고 literal 이 전제·조건
    L5d 그 검사 원 사건을 빼고 다시 돌리면 평가 대상 최종 판단(질병 상태·행동 범주)이 달라짐  L5e L5c 인데 L5d 아님(다른 독립 근거로 유지)
3 경고 3단계 평가(기대값을 추론 전에 사례에 고정): A 질병 후보 / B 임상 결론·행동 / C 개별 근거·경고 사유
"""
from __future__ import annotations

from dataclasses import replace

ACTION_COMBO_CATEGORY = {"ALLOWED_IN_ALL": "REC", "ALTERNATIVE": "REVIEW", "UNDETERMINED": "REVIEW"}


def combination_status(csp) -> dict:
    if csp is None or csp.too_large:
        return {}
    sets = [set(s) for s in csp.maximal_feasible]
    out = {}
    for a in csp.actions:
        if csp.action_status.get(a) == "FORBIDDEN":
            out[a] = "FORBIDDEN"
        elif csp.action_status.get(a) == "UNDETERMINED":
            out[a] = "UNDETERMINED"
        elif sets and all(a in s for s in sets):
            out[a] = "ALLOWED_IN_ALL"
        elif any(a in s for s in sets):
            out[a] = "ALTERNATIVE"
        else:
            out[a] = "FORBIDDEN"
    return out


def fixed_action_categories(res) -> dict:
    """md04 action_categories + 조합 판정 보정: CSP 가 있으면 ALTERNATIVE 행동은 REC 가 아니라 REVIEW."""
    from md04.pipeline import action_categories
    cat = action_categories(res.actions)
    combo = combination_status(getattr(res, "csp", None))
    for a, s in combo.items():
        if a in cat and cat[a] == "REC" and s in ACTION_COMBO_CATEGORY:
            cat[a] = ACTION_COMBO_CATEGORY[s]
        elif s == "FORBIDDEN" and a in cat:
            del cat[a]
    return cat


def lab_levels(concept_lits: dict, modules: list, res, record_fn, run_fn, raw_event_ids: dict) -> dict:
    """concept_lits: 검사 개념 → literal 목록. res: 그 환자 결과. run_fn(record) → 결과. record_fn(제외 사건 id 집합) → 재해석 기록."""
    out = {}
    act_rules = [r for m in modules for r in m.rules if r.status == "ACTIVE" and r.kind != "CONTEXT"]
    base = _final(res)
    for c, lits in concept_lits.items():
        L = set(lits)
        users = [r for r in act_rules if {x.lstrip("-") for x in r.premises + r.conditions + r.exceptions} & L]
        l5a = bool(users)
        ev = res.rule_evals
        l5b = any(ev.get((r.module_id, r.rule_id)) is not None and ev[(r.module_id, r.rule_id)].activation == "ACTIVE" for r in users)
        l5c = any(res.established.get(f"{r.module_id}/{r.rule_id}") for r in users)
        l5d = None
        if raw_event_ids.get(c):
            res2 = run_fn(record_fn(set(raw_event_ids[c])))
            l5d = _final(res2) != base
        out[c] = {"L5a": l5a, "L5b": l5b, "L5c": l5c, "L5d": l5d, "L5e": bool(l5c and l5d is False)}
    return out


def _final(res):
    return ({m: d.status for m, d in sorted(res.decisions.items())}, fixed_action_categories(res))


def alert_three_level(expect: dict, res, record, modules=None) -> dict:
    """expect = {'candidates_retained': [...], 'conclusions_kept': [...], 'evidence_shown': [(module, rule)], 'evidence_may_hold': [...]}
    (사례 정의 시점에 고정). 결과: 단위별 유지 여부."""
    from md04.pipeline import action_categories
    shown = {(a[0].split('/')[0], a[0].split('/')[1]) for a in res.alerts if a[3] == "SHOWN"}
    held = {(a[0].split('/')[0], a[0].split('/')[1]) for a in res.alerts if a[3] == "HELD"}
    cand = {m: res.dispositions.get(m) for m in expect.get("candidates_retained", [])}
    concl_ok = {}
    for c in expect.get("conclusions_kept", []):
        if res.claims:
            concl_ok[c] = res.claims.get(c) in ("ACCEPTED", "UNDECIDED")
        else:                                   # 단순 엔진: 그 결론을 내는 규칙이 하나라도 성립(평가 코드 수정 v2 — v1 은 항상 거짓으로 계산)
            concl_ok[c] = any(res.established.get(f"{m.module_id}/{r.rule_id}") for m in (modules or []) for r in m.rules if r.conclusion == c)
    ev = {f"{m}/{r}": ("SHOWN" if (m, r) in shown else "HELD" if (m, r) in held else "ABSENT") for m, r in expect.get("evidence_shown", [])}
    return {"A_candidates": cand, "A_ok": all(v == "RETAINED" for v in cand.values()),
            "B_conclusions": concl_ok, "B_ok": all(concl_ok.values()) if concl_ok else True,
            "C_evidence": ev, "C_ok": all(v == "SHOWN" for v in ev.values())}


def strip_events(record, ids: set):
    from md04.patient import PatientRecord
    return PatientRecord(record.patient_id, record.as_of, tuple(e for e in record.events if e.event_id not in ids))


__all__ = ["combination_status", "fixed_action_categories", "lab_levels", "alert_three_level", "strip_events", "replace"]

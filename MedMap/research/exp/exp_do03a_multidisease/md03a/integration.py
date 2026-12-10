"""M1·M2·M3 통합기. 모든 방법은 같은 입력(같은 PatientKG·같은 모듈 판단 결과)을 받고 '통합 방식'만 다르다.

M1 독립 CDSS 병렬 + 단순 합집합
   - 모듈마다 독립 실행 결과를 그대로 모은다(근거·출처 보존, 공유 근거는 모듈마다 따로 셈).
   - 표시 후보 = 상태 SUPPORTED·CONFLICT 인 질병만(각 독립 CDSS 의 '양성 결과'를 합친 것). 경고 = RAW_PER_FIRING.
M2 M1 + 비배타적 경로 통합
   - 모든 모듈 경로를 동시에 활성(한 경로가 다른 경로를 지우지 않음).
   - 처분: RETAINED(SUPPORTED·CONFLICT) / HELD_UNKNOWN(미확인 — 음성 아님) / HELD_WEAKENED(약화 — 배제 아님) /
           NOT_APPLICABLE(적용 전제 미충족 — 부재 아님) / EXCLUDED_VERIFIED(검증 배제 규칙만) / NO_KNOWLEDGE(판정 지식 없음).
   - 삭제는 EXCLUDED_VERIFIED 뿐. 경고 = RAW_PER_FIRING(경고 정책은 M3 에서만 바꿈 — 변수 분리).
M3 M2 + 환자별 시간 KG + 근거 의존성 통합
   - 판단층 KG(patient_graph), 모듈 간 공유 근거 1 노드화, 근거 분류(기존 질병 설명/새 질병 구별), 충돌 기록, 경고 GROUPED.
   - 기존 질병이 COPD 이고 PE 모듈이 있으면 01B coexistence_audit(무수정)의 잔여 근거 분류를 함께 계산해 대조(재사용·교차 확인).
"""
from __future__ import annotations

import time

from . import _paths  # noqa: F401
from .alert_management import alerts_grouped, alerts_raw
from .conflict_resolution import collect_conflicts
from .core import ROLE_DISCRIMINATING, ROLE_EXPLAINED, ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE, ROLE_RISK, ROLE_SUPPORTS, ROLE_WEAKENS
from .engine import evaluate
from .evidence_fusion import group_items
from .patient_graph import build_integrated_kg

DISPOSITIONS = ("RETAINED", "HELD_UNKNOWN", "HELD_WEAKENED", "NOT_APPLICABLE", "EXCLUDED_VERIFIED", "NO_KNOWLEDGE")


def run_modules(store, mis, kg) -> dict:
    """독립 실행: 모듈마다 같은 KG 를 받아 서로의 결과를 보지 않는다(순서 무관 — 테스트로 확인)."""
    return {mi.module.module_id: evaluate(store, mi, kg) for mi in mis}


def integrate_m1(assess: dict) -> dict:
    shown = sorted(m for m, a in assess.items() if a.assessment_status in ("SUPPORTED", "CONFLICT"))
    union = [(m, i.obs_id, i.concept_id, i.role, i.source_id, i.assertion_ids) for m in sorted(assess)
             for i in assess[m].supporting_evidence + assess[m].contradicting_evidence]
    return {"method": "M1", "dispositions": {m: ("SHOWN" if m in shown else "NOT_SHOWN") for m in assess}, "shown": shown,
            "evidence_union": union, "alerts": alerts_raw(assess, "FIRING")}


def disposition(a) -> str:
    s = a.assessment_status
    if s in ("SUPPORTED", "CONFLICT"):
        return "RETAINED"
    if s == "EXCLUDED":
        return "EXCLUDED_VERIFIED"
    if s == "WEAKENED":
        return "HELD_WEAKENED"
    if s == "NOT_APPLICABLE":
        return "NOT_APPLICABLE"
    if s == "UNKNOWN" and not a.executable:
        return "NO_KNOWLEDGE"
    return "HELD_UNKNOWN"


def integrate_m2(assess: dict) -> dict:
    disp = {m: disposition(a) for m, a in assess.items()}
    paths = {m: [p for p in a.decision_path if p["active"]] for m, a in assess.items()}
    pending = {m: [p for p in a.decision_path if not p["active"] and p.get("unconfirmed")] for m, a in assess.items()}
    return {"method": "M2", "dispositions": disp, "shown": sorted(m for m, d in disp.items() if d != "EXCLUDED_VERIFIED"),
            "active_paths": paths, "pending_paths": pending, "alerts": alerts_raw(assess, "FIRING")}


def classify_evidence(assess: dict) -> dict:
    """obs_id → 분류(§8-4). 기존 질병 설명 범위(활성 상태의 EXPLAINED 근거)와 다른 질병 구별 단서를 구분한다.
    분류: DISCRIMINATING_NOT_EXPLAINED / DISCRIMINATING_ALSO_EXPLAINABLE / DISCRIMINATING_CONFLICT_RECORDED / NONSPECIFIC_EXPLAINED_BY_EXISTING /
          NONSPECIFIC_WITHIN_OWN_SCOPE / NONSPECIFIC_UNEXPLAINED / NOT_INFORMATIVE / RISK_CONTEXT / WEAKENING / DIAGNOSIS_RECORD / EXPLAINED_BY_EXISTING_ONLY"""
    explained = {}
    for m, a in assess.items():
        for i in a.supporting_evidence:
            if i.role == ROLE_EXPLAINED:
                explained.setdefault(i.obs_id, {"concept": i.concept_id, "by": set()})["by"].add(m)
    out = {}
    for m, a in sorted(assess.items()):
        for i in a.supporting_evidence + a.contradicting_evidence:
            if i.role == ROLE_EXPLAINED:
                continue
            ex_all = explained.get(i.obs_id, {"by": set()})["by"]
            by = sorted(ex_all - {m})
            if i.role in (ROLE_DISCRIMINATING, ROLE_SUPPORTS):
                cls = ("DISCRIMINATING_CONFLICT_RECORDED" if "CONFLICT_RECORDED" in i.note else
                       "DISCRIMINATING_ALSO_EXPLAINABLE" if by else "DISCRIMINATING_NOT_EXPLAINED")
            elif i.role == ROLE_NONSPECIFIC:
                cls = ("NONSPECIFIC_EXPLAINED_BY_EXISTING" if by else "NONSPECIFIC_WITHIN_OWN_SCOPE" if m in ex_all
                       else "NONSPECIFIC_UNEXPLAINED")
            elif i.role == ROLE_NOT_INFORMATIVE:
                cls = "NOT_INFORMATIVE"
            elif i.role == ROLE_RISK:
                cls = "RISK_CONTEXT"
            elif i.role == ROLE_WEAKENS:
                cls = "WEAKENING"
            else:
                cls = "DIAGNOSIS_RECORD"
            out.setdefault(i.obs_id, {"concept": i.concept_id, "classes": set(), "modules": set(), "explained_by": set()})
            out[i.obs_id]["classes"].add(f"{m}:{cls}")
            out[i.obs_id]["modules"].add(m)
            out[i.obs_id]["explained_by"] |= set(by)
    for k, v in explained.items():
        if k not in out:
            out[k] = {"concept": v["concept"], "classes": {f"{x}:EXPLAINED_BY_EXISTING_ONLY" for x in v["by"]}, "modules": set(v["by"]),
                      "explained_by": set(v["by"])}
        else:
            out[k]["explained_by"] |= v["by"]
    return {k: {kk: (sorted(vv) if isinstance(vv, set) else vv) for kk, vv in v.items()} for k, v in out.items()}


def patient_units(store, kg, assess: dict) -> dict:
    """환자 수준 독립 근거 단위(모듈 간 공유): 모든 모듈 근거를 한 번에 묶는다. obs_id → 단위 id."""
    import copy
    items = []
    for a in assess.values():
        items.extend(copy.copy(i) for i in a.supporting_evidence + a.contradicting_evidence)
    uniq = {}
    for i in items:
        uniq.setdefault((i.obs_id, i.concept_id), i)
    groups = group_items(store, kg, list(uniq.values()))
    unit = {}
    for g in groups:
        for o in g["obs_ids"]:
            unit[o] = g["group_id"]
    return unit


def residual_01b(store, kg, assess: dict) -> dict | None:
    """기존 질병 COPD 기록 + PE 모듈이 있을 때 01B M3 잔여 근거 분류(무수정 호출)."""
    if not {"copd", "pe"} <= set(assess):
        return None
    import coexistence_audit as M3
    import knowledge_loader as KL
    from ontology.patient_kg import to_m3_inputs
    m = to_m3_inputs(store, kg)
    r = M3.audit(m.asof, m.chronic, KL.load_relations(), extra_items=m.extra_items)
    return {"decision": r.decision, "residual": {k: v for k, v in r.by_class().items() if v}}


def integrate_m3(store, kg, assess: dict, mis, alert_policy: str = "GROUPED") -> dict:
    t0 = time.perf_counter()
    m2 = integrate_m2(assess)
    expl = classify_evidence(assess)
    ik = build_integrated_kg(kg, assess, m2["dispositions"], store)
    conflicts = collect_conflicts(kg, assess, mis)
    if alert_policy == "GROUPED":
        alerts = alerts_grouped(assess, m2["dispositions"], expl)
    else:
        alerts = alerts_raw(assess, "FIRING" if alert_policy == "RAW_PER_FIRING" else "RULE")
    shared = sorted(o for o, v in expl.items() if len(set(v["modules"]) | set(v["explained_by"])) > 1)
    return {"method": "M3", "dispositions": m2["dispositions"], "shown": m2["shown"], "active_paths": m2["active_paths"],
            "pending_paths": m2["pending_paths"], "evidence_classification": expl, "shared_evidence_obs": shared, "integrated_kg": ik,
            "conflicts": conflicts, "alerts": alerts, "alert_policy": alert_policy, "residual_01b": residual_01b(store, kg, assess),
            "integration_seconds": time.perf_counter() - t0}

"""BASE-05 시간에 따른 진단 재검토(요구 §7). 시점마다 같은 입력 전체를 엔진에 넣고(엔진의 R2 시간 정책이 가용 시각·정정·철회를 거름) 검토를 다시 만든다.
변화 설명 = 앞 시점 대비 바뀐 항목 + 그 사이(이전 T, 현재 T]에 가용해진 입력(새 결과·정정·과거값·의사 입력) 중 바뀐 항목의 원본 근거와 정확히 겹치는 것.
미래 정보 소급 금지 확인 = 시점 T 검토(전체 입력) ≡ 시점 T 까지 가용한 입력만 넣은 검토(leakage_check)."""
from __future__ import annotations

from datetime import timedelta

import b05paths  # noqa: F401
import cases_b05 as C
import runner_b05 as RN


def summarize(v: dict) -> dict:
    out = {"active": [], "inactive": sorted(h["id"] for h in v.get("inactive_hypotheses", []))}
    for b in v.get("reviews", []):
        sev = b.get("subtype_severity", {})
        out["active"].append({"hypothesis": b["hypothesis_id"], "concept": b["concept"], "existence": b["existence"]["status"],
                              "aki_stage": (sev.get("severity") or {}).get("stage_at_least") if b["concept"] == "MM:AKI" else None,
                              "gfr_category": sev.get("gfr_category"), "staging_withheld": bool(sev.get("staging_withheld")),
                              "findings": {x["event_id"]: x["category"] for x in b["findings"]},
                              "contradictions": [d["rule"] for d in b["contradicting"]],
                              "differential": [d["candidate"] for d in b["differential"]["candidates"]],
                              "criteria_met": b["criteria_met"], "criteria_unconfirmed": b["criteria_unconfirmed"]})
    return out


def _available_between(case, t0, t1):
    new = []
    for it in case["items"]:
        av = it.get("available_at")
        if av is not None and (t0 is None or av > t0) and av <= t1:
            new.append({"input": f"{it['rid']}:raw", "rid": it["rid"], "kind": "CORRECTION" if it.get("corrects") else "RESULT",
                        "corrects": it.get("corrects"), "collected_at": it["collected_at"].isoformat(), "available_at": av.isoformat(),
                        "past_value_late": bool(t0 is not None and it["collected_at"] < t0)})
    for w in case.get("wd", []):
        if (t0 is None or w["entered_at"] > t0) and w["entered_at"] <= t1:
            new.append({"input": w["input_id"], "kind": f"PHYSICIAN_{w['action']}", "label": w["label"], "supersedes": w.get("supersedes"),
                        "available_at": w["entered_at"].isoformat()})
    return new


def diff(prev: dict | None, cur: dict, new_inputs: list) -> dict:
    if prev is None:
        return {"first": True}
    ch = []
    pa = {a["hypothesis"]: a for a in prev["active"]}
    ca = {a["hypothesis"]: a for a in cur["active"]}
    for h in sorted(set(pa) | set(ca)):
        if h not in ca:
            ch.append({"hypothesis": h, "change": "HYPOTHESIS_NO_LONGER_ACTIVE"})
            continue
        if h not in pa:
            ch.append({"hypothesis": h, "change": "HYPOTHESIS_BECAME_ACTIVE", "concept": ca[h]["concept"]})
            continue
        for k in ("existence", "aki_stage", "gfr_category", "staging_withheld", "contradictions", "differential", "criteria_met", "criteria_unconfirmed"):
            if pa[h][k] != ca[h][k]:
                ch.append({"hypothesis": h, "field": k, "before": pa[h][k], "after": ca[h][k]})
        for eid in sorted(set(pa[h]["findings"]) | set(ca[h]["findings"])):
            b, a = pa[h]["findings"].get(eid), ca[h]["findings"].get(eid)
            if a != b:
                ch.append({"hypothesis": h, "finding": eid, "before": b, "after": a})
    changed_ids = {c.get("finding") for c in ch if c.get("finding")}
    expl = []
    for n in new_inputs:
        hit = n["input"] in changed_ids or (n.get("corrects") and f"{n['corrects']}:raw" in changed_ids)
        expl.append({**n, "linked_to_changed_finding": bool(hit)})
    return {"changes": ch, "new_inputs_in_window": expl,
            "note": "변화 원인 = 구간 안 새 입력 중 바뀐 소견·판단과 정확히 연결된 것(연결 없는 새 입력은 판단 변화 없음으로 표시)"}


def leakage_check(case, T) -> bool:
    """T 이후 가용 입력을 지운 사례로 같은 시점 검토 → 전체 입력 검토와 같아야 함."""
    trunc = dict(case)
    trunc["items"] = [it for it in case["items"] if it.get("available_at") is None or it["available_at"] <= T]
    trunc["wd"] = [w for w in case.get("wd", []) if w["entered_at"] <= T]
    a, _ = RN.run_case(case, T)
    b, _ = RN.run_case(trunc, T)
    return summarize(a) == summarize(b)


def run_timeline(case=None, steps=None):
    case = case or C.timeline_case()
    steps = steps or C.TL_STEPS
    out, prev, prev_t = [], None, None
    for s in steps:
        T = C.T0 + timedelta(hours=s["T_h"])
        v, _ = RN.run_case(case, T)
        cur = summarize(v)
        new = _available_between(case, prev_t, T)
        out.append({"step": s["label"], "T": T.isoformat(), "summary": cur, "diff_vs_previous": diff(prev, cur, new), "no_future_leakage": leakage_check(case, T)})
        prev, prev_t = cur, T
    return out

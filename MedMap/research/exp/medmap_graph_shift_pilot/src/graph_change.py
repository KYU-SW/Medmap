"""2단계: 환자 증거 상태 G(p,t) 와 변화 사건·특징. 같은 원천 사건을 두 경로로 계산한다.

- 그래프 경로: 기존 v4 의 Graph 컨테이너(hybrid4.graphs.Graph)와 v5-2A.1 출처 해석(hybrid521.lineage)을 재사용(읽기 전용 import, 원본 무수정).
- 평면 표 경로: 사전·정렬만 쓰는 독립 구현(그래프 객체 없음).
두 경로는 같은 가시성 함수·같은 특징 정의를 쓰므로, 출력 일치는 "구현 일관성"만 뜻한다(그래프의 정보량 비교가 아님).

원칙
- t 까지 가용(available_at <= t)한 기록만 상태에 넣는다. available_at 이 없으면(None) '가용 시각 모름' — 상태에 넣지 않고 별도 계수(음성 처리 금지).
- 근거 단위 = 원천 사건(source_event: 검체·검사 사건). 같은 사건의 기록이 늘어도 독립 근거 수는 늘지 않는다.
- 정정(corrects)된 기록은 정정본이 가용해진 뒤 SUPERSEDED. 같은 시각이면 정정본을 원본 뒤에 처리(순서 규칙 고정).
- 의학적 방향(지지·약화)은 만들지 않는다. 지식 관계는 검증 상태만 센다(검증된 관계 0 → 'NO_VERIFIED_RELATION', 0·음성으로 쓰지 않음).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

EXP = Path(__file__).resolve().parents[2]
for d in ("hybrid_reassessment_v5_2a1", "hybrid_reassessment_v4"):
    if str(EXP / d) not in sys.path:
        sys.path.insert(0, str(EXP / d))

CHANGE_TYPES = ("ADD", "UPDATE", "CORRECT", "SUPERSEDE", "CONFLICT", "DUPLICATE", "AVAILABILITY")
FEATURES = ("n_records_visible", "n_events_independent", "n_items", "n_abnormal_items_latest", "n_superseded", "max_dup_group", "max_chain_len",
            "n_conflict_events", "n_avail_unknown", "n_source_unknown", "minutes_since_last_available", "n_available_last_60m")
FAULTS = ("LEAK_FUTURE", "DUP_AS_INDEP", "IGNORE_CORRECT", "MIX_ENCOUNTER", "UNKNOWN_AS_NEG", "TIE_UNSTABLE")


@dataclass(frozen=True)
class Ev:
    """원천 기록 1행. 시각은 분 단위 수(합성) 또는 epoch 분(실제)."""
    record_id: str
    patient: str
    encounter: str
    kind: str                      # LAB / RAD
    source_event: str | None       # 검체·검사 사건 ID(없으면 출처 불명)
    item: str                      # 검사 항목·문서 종류
    state: str                     # ABNORMAL / NOT_FLAGGED / TEXT:<범주> / UNKNOWN
    observed_at: float | None
    available_at: float | None
    corrects: str | None = None    # 정정 대상 record_id
    duplicate_of: str | None = None


def _order_key(e: Ev, stable=True):
    # 같은 시각: 정정본은 원본 뒤(1), 그다음 record_id — 순서 고정
    return (e.available_at, 1 if e.corrects else 0, e.record_id) if stable else (e.available_at,)


def visible(events, encounter, t, faults=()):
    out, unknown = [], 0
    for e in events:
        if e.encounter != encounter and "MIX_ENCOUNTER" not in faults:
            continue
        if e.available_at is None:
            unknown += 1
            if "UNKNOWN_AS_NEG" in faults:
                out.append(Ev(**{**e.__dict__, "available_at": e.observed_at, "state": "NOT_FLAGGED"}))
            continue
        lim = e.observed_at if "LEAK_FUTURE" in faults and e.observed_at is not None else e.available_at
        if lim <= t:
            out.append(e)
    return sorted(out, key=lambda e: _order_key(e, "TIE_UNSTABLE" not in faults)), unknown


# ---------------- 평면 표 경로 ----------------
def flat_state(events, encounter, t, faults=()):
    vis, unknown = visible(events, encounter, t, faults)
    ids = {e.record_id for e in vis}
    superseded = set() if "IGNORE_CORRECT" in faults else {e.corrects for e in vis if e.corrects in ids}
    active = [e for e in vis if e.record_id not in superseded]
    by_event, src_unknown = {}, 0
    for e in vis:
        if e.source_event is None:
            src_unknown += 1
            continue
        by_event.setdefault(e.source_event, []).append(e)
    parent = {e.record_id: e.corrects for e in vis if e.corrects in ids}
    chain = 0
    for r in ids:
        n, cur, seen = 0, r, set()
        while cur in parent and cur not in seen:
            seen.add(cur)
            cur, n = parent[cur], n + 1
        chain = max(chain, n)
    conflict = 0
    for evs in by_event.values():
        act = {}
        for e in evs:
            if e.record_id not in superseded:
                act.setdefault(e.item, set()).add(e.state)
        conflict += any(len(s) > 1 for s in act.values())
    latest = {}
    for e in sorted(active, key=lambda e: ((e.observed_at if e.observed_at is not None else e.available_at), e.available_at, e.record_id)):
        latest[e.item] = e.state
    n_indep = (len(vis) if "DUP_AS_INDEP" in faults else len(by_event) + src_unknown)
    last = max((e.available_at for e in vis), default=None)
    feats = {"n_records_visible": len(vis), "n_events_independent": n_indep, "n_items": len(latest),
             "n_abnormal_items_latest": sum(v == "ABNORMAL" for v in latest.values()), "n_superseded": len(superseded),
             "max_dup_group": max((len(v) for v in by_event.values()), default=0), "max_chain_len": chain, "n_conflict_events": conflict,
             "n_avail_unknown": unknown, "n_source_unknown": src_unknown,
             "minutes_since_last_available": None if last is None else t - last, "n_available_last_60m": sum(e.available_at > t - 60 for e in vis)}
    return {"features": feats, "latest": dict(sorted(latest.items())), "active": sorted(e.record_id for e in active), "superseded": sorted(superseded),
            "visible": sorted(ids)}


def flat_changes(events, encounter, t1, t2, faults=()):
    a, b = flat_state(events, encounter, t1, faults), flat_state(events, encounter, t2, faults)
    by = {e.record_id: e for e in events}
    seen_events = {by[r].source_event for r in a["visible"]}
    out = []
    new = set(b["visible"]) - set(a["visible"])
    for r in sorted([e.record_id for e in events if e.record_id in new], key=lambda r: _order_key(by[r], "TIE_UNSTABLE" not in faults)):
        e = by[r]
        out.append(("AVAILABILITY", r))
        if e.corrects and e.corrects in b["visible"] and "IGNORE_CORRECT" not in faults:
            out += [("CORRECT", r), ("SUPERSEDE", e.corrects)]
        elif e.source_event is not None and e.source_event in seen_events:
            out.append(("DUPLICATE", r))
        else:
            out.append(("ADD", r))
        seen_events.add(e.source_event)
    for k, v in b["latest"].items():
        if k in a["latest"] and a["latest"][k] != v:
            out.append(("UPDATE", k))
    if b["features"]["n_conflict_events"] > a["features"]["n_conflict_events"]:
        out.append(("CONFLICT", str(b["features"]["n_conflict_events"])))
    return out


# ---------------- 그래프 경로 ----------------
def build_graph(events, encounter, t, faults=()):
    from hybrid4.graphs import Graph           # 기존 v4 컨테이너(읽기 전용 재사용)
    vis, unknown = visible(events, encounter, t, faults)
    g = Graph(f"evidence_{encounter}@{t}")
    g.node(f"ENC:{encounter}", "ENCOUNTER", n_avail_unknown=unknown)
    for e in vis:
        rid = f"REC:{e.record_id}"
        g.node(rid, "SOURCE_RECORD", rec_kind=e.kind, item=e.item, state=e.state, observed_at=e.observed_at, available_at=e.available_at, ev=e)
        if e.source_event is not None:
            g.node(f"EVT:{e.source_event}", "TEST_EVENT")
            g.edge(f"ENC:{encounter}", "HAS_EVENT", f"EVT:{e.source_event}")
            g.edge(f"EVT:{e.source_event}", "HAS_RECORD", rid)
        else:
            g.edge(f"ENC:{encounter}", "UNRESOLVED_SOURCE", rid)
        g.node(f"ITEM:{e.item}", "ITEM")
        g.edge(rid, "REPORTS", f"ITEM:{e.item}")
    for e in vis:
        if e.corrects and f"REC:{e.corrects}" in g.nodes and "IGNORE_CORRECT" not in faults:
            g.edge(f"REC:{e.record_id}", "CORRECTS", f"REC:{e.corrects}")
    return g


def graph_state(events, encounter, t, faults=()):
    from hybrid521 import lineage as LN        # 기존 v5-2A.1 출처 해석(읽기 전용 재사용)
    g = build_graph(events, encounter, t, faults)
    recs = {n["ev"].record_id: n for n in g.nodes.values() if n["kind"] == "SOURCE_RECORD"}
    superseded = {e["dst"][4:] for r in recs for e in g.outs(f"REC:{r}", "CORRECTS")}
    evt = {n: [e["dst"][4:] for e in g.outs(n, "HAS_RECORD")] for n, v in g.nodes.items() if v["kind"] == "TEST_EVENT"}
    evt_unique = {}
    for n, rs in evt.items():                 # 같은 간선이 여러 번 들어가도 한 번만
        evt_unique[n] = sorted(set(rs))
    src_unknown = len(g.outs(next(iter(g.nodes)), "UNRESOLVED_SOURCE"))
    # 정정 사슬 길이: v5-2A.1 lineage 로 조상 수를 센다(derived_from 선언으로 표현)
    decl = LN.declarations([{"record_key": r, "derived_from": [e["dst"][4:] for e in g.outs(f"REC:{r}", "CORRECTS")]} for r in recs])
    chain = max((len(LN.resolve(r, decl, set(recs))["ancestors"]) for r in recs), default=0)
    conflict = 0
    for rs in evt_unique.values():
        act = {}
        for r in rs:
            if r not in superseded:
                act.setdefault(recs[r]["item"], set()).add(recs[r]["state"])
        conflict += any(len(s) > 1 for s in act.values())
    latest = {}
    act_nodes = [v for r, v in recs.items() if r not in superseded]
    for v in sorted(act_nodes, key=lambda v: ((v["observed_at"] if v["observed_at"] is not None else v["available_at"]), v["available_at"], v["ev"].record_id)):
        latest[v["item"]] = v["state"]
    n_indep = len(recs) if "DUP_AS_INDEP" in faults else len(evt_unique) + src_unknown
    last = max((v["available_at"] for v in recs.values()), default=None)
    feats = {"n_records_visible": len(recs), "n_events_independent": n_indep, "n_items": len(latest),
             "n_abnormal_items_latest": sum(v == "ABNORMAL" for v in latest.values()), "n_superseded": len(superseded),
             "max_dup_group": max((len(v) for v in evt_unique.values()), default=0), "max_chain_len": chain, "n_conflict_events": conflict,
             "n_avail_unknown": g.nodes[f"ENC:{encounter}"]["n_avail_unknown"], "n_source_unknown": src_unknown,
             "minutes_since_last_available": None if last is None else t - last, "n_available_last_60m": sum(v["available_at"] > t - 60 for v in recs.values())}
    return {"features": feats, "latest": dict(sorted(latest.items())), "active": sorted(r for r in recs if r not in superseded), "superseded": sorted(superseded),
            "visible": sorted(recs), "graph_stats": g.stats()}


def graph_changes(events, encounter, t1, t2, faults=()):
    a, b = graph_state(events, encounter, t1, faults), graph_state(events, encounter, t2, faults)
    g2 = build_graph(events, encounter, t2, faults)
    g1 = build_graph(events, encounter, t1, faults)
    out = []
    new = [n for n in g2.nodes if n.startswith("REC:") and n not in g1.nodes]
    known_evt = {n for n in g1.nodes if n.startswith("EVT:")}
    for n in sorted(new, key=lambda n: _order_key(g2.nodes[n]["ev"], "TIE_UNSTABLE" not in faults)):
        r = n[4:]
        out.append(("AVAILABILITY", r))
        cor = g2.outs(n, "CORRECTS")
        par = [e["src"] for e in g2.ins(n, "HAS_RECORD")]
        if cor:
            out += [("CORRECT", r), ("SUPERSEDE", cor[0]["dst"][4:])]
        elif par and par[0] in known_evt:
            out.append(("DUPLICATE", r))
        else:
            out.append(("ADD", r))
        known_evt.update(par)
    for k, v in b["latest"].items():
        if k in a["latest"] and a["latest"][k] != v:
            out.append(("UPDATE", k))
    if b["features"]["n_conflict_events"] > a["features"]["n_conflict_events"]:
        out.append(("CONFLICT", str(b["features"]["n_conflict_events"])))
    return out


def same(events, encounter, times, faults=()):
    """그래프 경로 = 표 경로 ? (상태·특징·변화 사건 전부)"""
    for i, t in enumerate(times):
        a, b = flat_state(events, encounter, t, faults), graph_state(events, encounter, t, faults)
        if any(a[k] != b[k] for k in ("features", "latest", "active", "superseded", "visible")):
            return False
        if i and flat_changes(events, encounter, times[i - 1], t, faults) != graph_changes(events, encounter, times[i - 1], t, faults):
            return False
    return True


# ---------------- 지식 관계 검증 상태(방향 생성 없음) ----------------
def kg_relation_status():
    """기존 그래프 A 의 관계 검증 상태 집계. 전문의 검증 관계가 0 이면 'NO_VERIFIED_RELATION'(0·음성과 구분)."""
    try:
        from hybrid4.graphs import normalized_relations
        rels = normalized_relations()
    except Exception as ex:                    # 기존 코드 import 실패 시 상태를 숨기지 않음
        return {"state": "KG_LOAD_FAILED", "error": repr(ex)[:200]}
    from collections import Counter
    c = Counter(r["verification_status"] for r in rels)
    clin = sum(v for k, v in c.items() if "CLINICIAN" in k.upper() and "NOT" not in k.upper() and "PENDING" not in k.upper())
    return {"n_relations": len(rels), "verification_status": dict(c), "clinician_verified": clin,
            "state": "VERIFIED_RELATIONS_PRESENT" if clin else "NO_VERIFIED_RELATION", "direction_generated": 0}

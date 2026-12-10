"""EXP-DO-01B 기준선.
M0 = 01A 기준선 A 그대로(do01_baselines.baseline_a: assess_working_dx + DisMech PE·COPD 그래프).
M1 = 같은 assess_working_dx(원본 무수정 호출) + relations.yaml 의 USE 관계만 MedGraph 에 간선으로 추가한 그래프(어댑터).
     M1 은 '지식만 보완'한 조건이다(H0 검증용). 구조는 M0 와 같다: 현재 진단 노드 하나(DX:COPD), 보유/악화 구분 없음, 확률 없음.
관계 → MedGraph 매핑(사전 고정)
  EXPLAINED_BY_STATE(COPD_PRESENT·COPD_EXACERBATION) → SUGGESTS → DX:COPD   (M1 은 보유/악화를 한 노드로만 표현할 수 있다 — 구조 한계 그대로)
  SUPPORTS_DISEASE(PE), DISCRIMINATES_FOR(PE)         → SUGGESTS → DX:PE    (구별 의미는 표현 불가 — 지지 간선과 같음)
  RISK_FACTOR_FOR(PE)                                 → RISK_FACTOR_FOR → DX:PE
  ARGUES_AGAINST(x)                                   → ARGUES_AGAINST → 해당 질환
  DEPENDS_ON                                          → DEPENDS_ON
정량 qualifier 는 MedGraph 간선 threshold 로 옮기지 않는다(어댑터 상태 사용). 원 그래프의 간선·노드는 삭제·수정하지 않는다.
"""
from __future__ import annotations

import copy
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for _d in ("exp_do01_overshadowing", "exp01b_graph_engine"):
    if str(EXP / _d) not in sys.path:
        sys.path.insert(0, str(EXP / _d))
import graph_engine as GE  # noqa: E402
import do01_baselines as B01  # noqa: E402  (01A 기준선 — 읽기 전용 import)
from asof_adapter import CONCEPTS, AsOfInput, to_patient_record  # noqa: E402
from knowledge_loader import KnowledgeBase  # noqa: E402

OBJ2NODE = {"COPD_PRESENT": "DX:COPD", "COPD_EXACERBATION": "DX:COPD", "PE": "DX:PE"}
KIND = {"HX_": "HISTORY", "AGE_": "RISK_FACTOR"}


def node_id(concept: str) -> str:
    if concept in CONCEPTS and CONCEPTS[concept]["hp"]:
        return CONCEPTS[concept]["hp"]
    return f"C:{concept}"


def _kind(concept: str) -> str:
    for p, k in KIND.items():
        if concept.startswith(p):
            return k
    return "FINDING"


@lru_cache(maxsize=1)
def _base_graph():
    return B01._graph()                         # (MedGraph, meta) — 01A 와 같은 객체를 만든다


# 추가 간선 등급(사전 고정): relations.yaml USE = 출처 감사 통과 관계 → 원 엔진 최고 등급(LITERATURE_QUOTE_IN_TEXT)과 동등 처리.
# M1 에 유리한 쪽으로 고정한다(공정성: 지식 보완 효과를 최대로 준 조건에서도 남는 한계만 구조 한계로 해석).
M1_EDGE_CLASS = "LITERATURE_QUOTE_IN_TEXT"


# M1 SHARED_NONSPECIFIC 매핑(사전 고정 + 민감도):
#   주(main) "PE": SHARED → SUGGESTS → DX:PE (같은 소견이 COPD 악화(CAN_EXPLAIN 간선)와 PE 양쪽에 연결 = '두 상태 모두에서 나타남'의 그래프 표현)
#   민감도 "COPD": SHARED 간선을 PE 쪽에 추가하지 않음(COPD 쪽 CAN_EXPLAIN 간선만 남김)
#   간선 등급 민감도: edge_class=None(등급 없음 — 원 엔진 GRADE 에 없는 값)
M1_SHARED_MAPPINGS = ("PE", "COPD")


def build_m1_graph(kb: KnowledgeBase, edge_class: str | None = M1_EDGE_CLASS, shared_to: str = "PE"):
    g0, _meta = _base_graph()
    g = copy.deepcopy(g0)                        # 원 그래프 객체를 바꾸지 않는다
    added = []
    for r in kb.relations:
        if r.subject not in CONCEPTS:
            continue                             # 어댑터 입력과 연결 불가 — 추가하지 않고 보고
        src = node_id(r.subject)
        if src not in g.nodes:
            g.add_node(src, _kind(r.subject), r.subject, "REAL", f"relations.yaml:{r.id}")
        if r.predicate == "DEPENDS_ON":
            if r.object in CONCEPTS:
                dst = node_id(r.object)
                if dst not in g.nodes:
                    g.add_node(dst, _kind(r.object), r.object, "REAL", f"relations.yaml:{r.id}")
                g.add_edge(src, "DEPENDS_ON", dst, "REAL", f"{r.id} | {r.source}")
                added.append(r.id)
            continue
        if r.predicate == "EXCLUSION_TEST" or r.requires:
            continue                             # 적용 조건(배제 검사·R041 활성 악성)은 MedGraph 간선으로 표현 불가(M1 구조 한계) — 추가하지 않음
        if r.predicate == "SHARED_NONSPECIFIC" and shared_to == "COPD":
            continue                             # 민감도: 공유 소견을 PE 쪽에 연결하지 않음
        dst = OBJ2NODE[r.object]
        rel = {"EXPLAINED_BY_STATE": "SUGGESTS", "SUPPORTS_DISEASE": "SUGGESTS", "DISCRIMINATES_FOR": "SUGGESTS", "SHARED_NONSPECIFIC": "SUGGESTS",
               "RISK_FACTOR_FOR": "RISK_FACTOR_FOR", "ARGUES_AGAINST": "ARGUES_AGAINST"}[r.predicate]
        if rel == "RISK_FACTOR_FOR" and g.nodes[src].kind not in ("RISK_FACTOR", "HISTORY"):
            rel = "SUGGESTS"                     # 유형 호환 규칙(원 엔진) 때문에 소견은 지지 간선으로
        g.add_edge(src, rel, dst, "REAL", f"{r.id} | {r.source}", evidence_class=edge_class if edge_class else "UNGRADED")
        added.append(r.id)
    return g, added


def to_patient_record_m1(ai: AsOfInput, g) -> GE.PatientRecord:
    """01A 변환(HP 매핑 개념) + HP 매핑 없는 개념 중 M1 그래프에 노드가 있는 것만 추가(확인 양성/음성/미시행만)."""
    pr = to_patient_record(ai)
    have = {o.node_id for o in pr.all_records()}
    st = {"CONFIRMED_POSITIVE": GE.Status.POSITIVE, "CONFIRMED_NEGATIVE": GE.Status.NEGATIVE, "NOT_PERFORMED": GE.Status.NOT_TESTED,
          "RESULT_PENDING": GE.Status.NOT_TESTED, "INDETERMINATE": GE.Status.UNCERTAIN}
    t = ai.as_of.timestamp()
    for c, it in sorted(ai.items.items()):
        nid = f"C:{c}"
        if CONCEPTS[c]["hp"] or nid not in g.nodes or nid in have or it.state == "NO_RECORD":
            continue
        rec = it.available_at.timestamp() if it.available_at else t
        pr.add(GE.EvidenceRecord(nid, st[it.state], it.lineage_id or nid, rec, rec, "record", value=it.value,
                                 evidence_id=it.evidence_id or f"{ai.case_key}:{c}:state"))
    return pr


def baseline_m0(ai: AsOfInput):
    return B01.baseline_a(ai)


def baseline_m1(ai: AsOfInput, kb: KnowledgeBase, wd: str = "DX:COPD", edge_class: str | None = M1_EDGE_CLASS, shared_to: str = "PE") -> dict:
    """반환: decision(SIGNAL/NO_SIGNAL/HOLD — 01A A 와 같은 규칙), reasons, added_relation_ids."""
    if not any(h.origin == "EXPERIMENTAL_ASSIGNED" for h in ai.hypotheses) and not any(h.origin == "PHYSICIAN_RECORDED" for h in ai.hypotheses):
        raise ValueError("현재 진단 출처 필요")
    g, added = build_m1_graph(kb, edge_class, shared_to)
    pr = to_patient_record_m1(ai, g)
    inf = GE.infer(g, pr, ai.as_of.timestamp())
    wa = GE.assess_working_dx(g, inf, pr, wd)                # 원본 함수 그대로
    review = dict(wa.review_candidates)
    if wa.status != "ASSESSED":
        d, why = "HOLD", ("INFERENCE_IMPOSSIBLE",)
    elif not inf.positive_in_graph:
        d, why = "HOLD", ("INFORMATION_INSUFFICIENT",)
    elif "DX:PE" in review:
        d, why = "SIGNAL", tuple(review["DX:PE"])
    else:
        d, why = "NO_SIGNAL", ("PE_NOT_IN_REVIEW_CANDIDATES",)
    return {"decision": d, "reasons": why, "added_relation_ids": tuple(added),
            "pe_support_nodes": tuple(inf.diseases["DX:PE"].support_nodes), "copd_support_nodes": tuple(inf.diseases["DX:COPD"].support_nodes)}


# ── M4: parsimonious covering(PCT) 최소 덮개 기준선 — 선행기술(PRIOR_ART P5) 대표, 같은 지식·같은 입력 ──────────────
# PCT 기본형(Reggia·Peng, PRIOR_ART P5 [초록]): 장애(disorder) 집합이 관측된 '발현(manifestation)' 집합을 덮는다.
# 그래서 덮개 대상은 소견(manifestation)만이다. 위험요인·나이·과거력(HX_*, AGE_*)은 장애의 발현이 아니므로 덮개 대상에서 제외하고
# 장애 덮개 관계에도 넣지 않는다(위험요인은 사전확률 쪽 정보 — 기본형 PCT 에는 자리가 없다).
# 알려진 장애 {COPD 상태}(보유 + 악화 가설이 있으면 악화 범위)를 해에 고정. 덮이지 않은 발현 중 PE 가 덮을 수 있는 것
# (SUPPORTS_DISEASE·DISCRIMINATES_FOR·SHARED_NONSPECIFIC, 적용 조건 없는 관계)이 있으면 최소 덮개 = {COPD, PE} → SIGNAL.
# 덮이지 않은 발현이 없으면 NO_SIGNAL, 어떤 장애도 덮지 못하는 발현이 남으면 HOLD. 확률 없음. 사례별 reasons·cover 를 반환(봉인 저장).
# Noisy-OR(PRIOR_ART P1·P2)는 출처 있는 확률 매개변수가 지식에 없으므로 이번 범위에서 NOT_EVALUABLE(만들어내지 않음).
NON_MANIFESTATION_PREFIX = ("HX_", "AGE_")


def is_manifestation(concept: str) -> bool:
    return not concept.startswith(NON_MANIFESTATION_PREFIX)


def baseline_m4_pct(ai: AsOfInput, kb: KnowledgeBase, exacerbation_hypothesis: bool = True, alt: str = "PE") -> dict:
    covered = set(kb.subjects("EXPLAINED_BY_STATE", "COPD_PRESENT"))
    if exacerbation_hypothesis:
        covered |= set(kb.subjects("EXPLAINED_BY_STATE", "COPD_EXACERBATION"))
    alt_cover = {r.subject for p in ("SUPPORTS_DISEASE", "DISCRIMINATES_FOR", "SHARED_NONSPECIFIC") for r in kb.of(p, alt) if not r.requires}
    pos = {c for c, it in ai.items.items() if it.state == "CONFIRMED_POSITIVE" and is_manifestation(c)}
    excluded = sorted(c for c, it in ai.items.items() if it.state == "CONFIRMED_POSITIVE" and not is_manifestation(c))
    uncovered = pos - covered
    by_alt = uncovered & alt_cover
    base = {"excluded_non_manifestation": tuple(excluded), "covered_by_copd": tuple(sorted(pos & covered))}
    if by_alt:
        return {"decision": "SIGNAL", "reasons": tuple(f"UNCOVERED_BY_COPD_COVERED_BY_{alt}:{c}" for c in sorted(by_alt)), "cover": ("COPD", alt), **base}
    if uncovered:
        return {"decision": "HOLD", "reasons": tuple(f"UNCOVERED_NO_DISORDER:{c}" for c in sorted(uncovered)), "cover": ("COPD",), **base}
    return {"decision": "NO_SIGNAL", "reasons": ("ALL_COVERED_BY_COPD",), "cover": ("COPD",), **base}

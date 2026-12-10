"""EXP-DO-01B M3 coexistence_audit — 만성질환을 고려한 공존 질환 검토(연구용, 임상 성능 주장 없음, 확률·점수 없음).

입력 계약
  - asof   : 01A asof_adapter.AsOfInput(시점 T 정보만, 6상태) — 재사용
  - chronic: ChronicContext — COPD_PRESENT(보유, 이전 기록 근거) 와 COPD_EXACERBATION_HYPOTHESIS(악화 가설: 출처 PHYSICIAN_RECORDED / EXPERIMENTAL_ASSIGNED / 없음)
  - kb     : knowledge_loader.KnowledgeBase(USE 관계만; 실데이터 평가에는 knowledge/relations.yaml 만)
  - alt    : 검토할 추가 질병(이번 범위 "PE")
처리
  1 explanation_scope : 보유 상태가 설명하는 소견 / 악화 가설이 있을 때만 추가로 설명되는 소견(EXPLAINED_BY_STATE 관계)
  2 residual_evidence : 확인 양성 소견과 미확인 구별 소견을 6분류
       EXPLAINED_BY_CHRONIC_STATE / EXPLAINED_BY_EXACERBATION_SCOPE / DISCRIMINATING_FOR_ALT /
       UNEXPLAINED_SUPPORTS_ALT / UNEXPLAINED_NO_KNOWLEDGE / MISSING_DISCRIMINATOR
  3 독립 근거 묶음    : DISCRIMINATING_FOR_ALT 소견을 graph_engine.eval_disease 의 union-find(source_id·DEPENDS_ON·IS_A)로 묶음 — 재사용
  4 coexistence_check : {만성 상태} 와 {만성 상태 + alt} 비교. alt 추가는 '현재 진단 범위 밖의 독립 구별 근거 묶음 ≥ 1'일 때만(추가 페널티).
                        소견 개수·묶음 수의 크기 비교는 하지 않는다.
  5 abstain_or_alert  : COEXISTENCE_REVIEW / NO_ADDITIONAL_SIGNAL / HOLD_INSUFFICIENT_EVIDENCE / HOLD_MISSING_INFORMATION / NOT_APPLICABLE
  6 추적              : 모든 분류에 관계 id·출처·근거(evidence_id)·가설 출처를 남긴다
source_id 규약: 어댑터 lineage_id = '<case>:<concept>:<row_id>' 에서 '<case>:<row_id>' 를 원천 기록 ID 로 쓴다(같은 원천 기록에서 나온 여러 개념 = 1 묶음).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for _d in ("exp_do01_overshadowing", "exp01b_graph_engine"):
    if str(EXP / _d) not in sys.path:
        sys.path.insert(0, str(EXP / _d))
import graph_engine as GE  # noqa: E402  (재사용: MedGraph, EvidenceRecord, eval_disease(union-find), Status)
from asof_adapter import AsOfInput  # noqa: E402
from knowledge_loader import KnowledgeBase  # noqa: E402

DECISIONS = ("COEXISTENCE_REVIEW", "NO_ADDITIONAL_SIGNAL", "HOLD_INSUFFICIENT_EVIDENCE", "HOLD_MISSING_INFORMATION", "NOT_APPLICABLE")
RESIDUAL_CLASSES = ("EXPLAINED_BY_CHRONIC_STATE", "EXPLAINED_BY_EXACERBATION_SCOPE", "DISCRIMINATING_FOR_ALT", "UNEXPLAINED_SUPPORTS_ALT",
                    "UNEXPLAINED_NO_KNOWLEDGE", "MISSING_DISCRIMINATOR")
UNKNOWN_STATES = ("NOT_PERFORMED", "RESULT_PENDING", "NO_RECORD", "INDETERMINATE")
ORIGINS = ("PHYSICIAN_RECORDED", "EXPERIMENTAL_ASSIGNED")


FORBIDDEN_REASON_WORDS = ("\uc601\uc0c1 \ud544\uc694", "\uac80\uc0ac \uad8c\uace0", "CTPA \ud544\uc694")   # 사유 문자열 금지 표현(검사 권고로 읽힐 수 있음)


class ContractError(ValueError):
    pass


@dataclass(frozen=True)
class ChronicContext:
    disease: str = "COPD"
    present: bool = False                      # COPD_PRESENT: 시점 T 이전 이용 가능한 보유 근거가 있을 때만 True
    present_evidence: str | None = None
    exacerbation_origin: str | None = None     # None = 악화 가설 없음
    exacerbation_source_event: str | None = None

    def __post_init__(self):
        if self.disease != "COPD":
            raise ContractError("이번 범위는 COPD 만")
        if self.present and not self.present_evidence:
            raise ContractError("COPD_PRESENT 는 보유 근거(present_evidence)가 필요")
        if self.exacerbation_origin is not None and self.exacerbation_origin not in ORIGINS:
            raise ContractError(f"악화 가설 출처 {self.exacerbation_origin}")
        if self.exacerbation_origin == "PHYSICIAN_RECORDED" and not self.exacerbation_source_event:
            raise ContractError("PHYSICIAN_RECORDED 악화 가설은 근거 기록이 필요 — 실제 의사 판단을 만들어내지 않음")
        if self.exacerbation_origin is not None and not self.present:
            raise ContractError("악화 가설은 COPD_PRESENT 일 때만")


@dataclass
class ResidualItem:
    concept: str
    cls: str
    state: str
    relation_ids: tuple
    sources: tuple
    evidence_id: str | None
    context_relation_ids: tuple = ()           # 같은 개념의 USE_AS_CONTEXT_ONLY 관계(판정 미사용, 별도 집계용)


@dataclass
class AuditResult:
    decision: str
    reasons: tuple
    residual: list = field(default_factory=list)
    alt_groups: tuple = ()                     # 독립 구별 근거 묶음(frozenset 들)
    hypotheses: dict = field(default_factory=dict)
    knowledge_origin: str = ""
    risk_factors: tuple = ()                   # (개념, 관계 id, 적용 조건 충족 여부) — 위험요인은 '설명할 소견'이 아니므로 잔여 분류에서 제외
    review_basis: str = ""                     # SINGLE_SCORE_ITEM_ONLY(R035 객혈 단독 등) / DISCRIMINATING_GROUP / ""

    def __post_init__(self):
        if self.decision not in DECISIONS:
            raise ValueError(self.decision)

    def missing_levels(self) -> dict:
        """MISSING_DISCRIMINATOR 를 계약 수준(입력 계약에 없음·적용 조건 개념 없음 — 모든 사례 동일)과 사례 수준(미시행·대기·기록 없음 등)으로 분리."""
        out = {"CONTRACT": [], "CASE": []}
        for r in self.residual:
            if r.cls == "MISSING_DISCRIMINATOR":
                lvl = "CONTRACT" if ("NOT_IN_INPUT_CONTRACT" in r.state or "APPLICABILITY_UNMET" in r.state) else "CASE"
                out[lvl].append(r.concept)
        return out

    def by_class(self) -> dict:
        out = {c: [] for c in RESIDUAL_CLASSES}
        for r in self.residual:
            out[r.cls].append(r.concept)
        return out


def _qualifier_ok(rel, item) -> bool | None:
    """정량 qualifier 가 있으면 값으로 판정(True/False), 판정 불가면 None. qualifier 없으면 True(상태만 사용)."""
    if not rel.qualifier:
        return True
    op, thr, unit = rel.qualifier
    if item.value is None or item.unit != unit:
        return None
    try:
        v = float(item.value)
    except ValueError:
        return None
    return {">=": v >= thr, ">": v > thr, "<=": v <= thr, "<": v < thr}[op]


def _source_id(item, case_key: str) -> str:
    lin = item.lineage_id or item.evidence_id or item.concept
    parts = lin.split(":")
    return f"{case_key}:{parts[-1]}" if len(parts) >= 3 else lin


def merged_items(asof: AsOfInput, extra_items=None) -> dict:
    """01A 어댑터 개념 + 01B 확장 소견(어댑터에 없는 개념, 예: 흉막성 흉통). 확장 소견도 6상태·시점 규칙을 지킨다:
    이름 충돌 금지, 이용 가능 시각이 T 이후면 거부(누수)."""
    items = dict(asof.items)
    for c, it in (extra_items or {}).items():
        if c in items:
            raise ContractError(f"확장 소견 이름 충돌 {c}")
        if it.state not in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE", "NOT_PERFORMED", "RESULT_PENDING", "NO_RECORD", "INDETERMINATE"):
            raise ContractError(f"확장 소견 상태 {it.state}")
        if it.state in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE") and it.available_at is None:
            raise ContractError(f"확장 소견 {c} 의 확인 상태에 이용 가능 시각이 없음(시점 검증 불가)")
        if it.available_at is not None and it.available_at > asof.as_of:
            raise ContractError(f"확장 소견 {c} 의 이용 가능 시각이 T 이후(누수)")
        items[c] = it
    return items


def _requires_ok(rel, items: dict) -> bool:
    return all(items.get(c) is not None and items[c].state == "CONFIRMED_POSITIVE" for c in rel.requires)


def explanation_scope(chronic: ChronicContext, kb: KnowledgeBase) -> dict:
    """{'COPD_PRESENT': {concept: [rel]}, 'COPD_EXACERBATION': {...}} — 악화 범위는 악화 가설이 있을 때만 활성."""
    scope = {"COPD_PRESENT": kb.subjects("EXPLAINED_BY_STATE", "COPD_PRESENT") if chronic.present else {},
             "COPD_EXACERBATION": kb.subjects("EXPLAINED_BY_STATE", "COPD_EXACERBATION") if chronic.exacerbation_origin else {}}
    return scope


def residual_evidence(asof: AsOfInput, chronic: ChronicContext, kb: KnowledgeBase, alt: str = "PE", extra_items=None) -> list:
    scope = explanation_scope(chronic, kb)
    disc = kb.subjects("DISCRIMINATES_FOR", alt)
    sup = {**kb.subjects("SUPPORTS_DISEASE", alt)}
    for k, v in kb.subjects("SHARED_NONSPECIFIC", alt).items():       # 공유 비특이 소견은 지지일 뿐 구별 근거가 아니다(v1 머리말)
        sup.setdefault(k, []).extend(v)
    risk = kb.subjects("RISK_FACTOR_FOR", alt)                         # 위험요인(과거력·나이)은 소견이 아니다 → 잔여 분류에서 제외(audit 의 risk_factors 로 추적)
    out = []
    items = merged_items(asof, extra_items)
    flags = getattr(kb, "flags", {}) or {}
    excl = kb.subjects("EXCLUSION_TEST", alt)
    subjects = {r.subject for r in kb.relations}
    conditions = {q for r in kb.relations for q in r.requires} - subjects     # 적용 조건 전용 개념(예: 검사 전 확률 기록) — 소견이 아니므로 잔여 분류에서 제외
    for c, it in sorted(items.items()):
        if c in conditions:
            continue
        if c in risk and c not in disc and c not in excl:
            na = [r for r in risk[c] if not _requires_ok(r, items)]
            if na and it.state == "CONFIRMED_POSITIVE":                # 위험요인의 원 조건(예: R041 '활성' 악성)을 확인할 수 없음 → 계약 수준 미확인
                out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", "CONFIRMED_POSITIVE|APPLICABILITY_UNMET", tuple(r.id for r in na),
                                        tuple(sorted({r.source for r in na})), it.evidence_id))
            continue
        if c in excl:                                                 # 배제 검사(R050 형): 적용 조건 확인 + 확인 음성일 때만 배제 방향 사용 가능
            rels_x = excl[c]
            if it.state == "CONFIRMED_POSITIVE" and flags.get("ddimer_positive_not_informative") and c == "DDIMER":
                rid = flags["ddimer_positive_not_informative"]
                out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", f"CONFIRMED_POSITIVE|NOT_COUNTED_AS_PE_EVIDENCE:{rid}",
                                        (rid,), tuple(sorted({r.source for r in rels_x})), it.evidence_id))
                continue
            ok = [r for r in rels_x if _requires_ok(r, items)]
            if not (ok and it.state == "CONFIRMED_NEGATIVE"):
                why = "EXCLUSION_TEST_APPLICABILITY_UNMET" if not ok else "EXCLUSION_TEST_NOT_NEGATIVE"
                out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", f"{it.state}|{why}", tuple(r.id for r in rels_x),
                                        tuple(sorted({r.source for r in rels_x})), it.evidence_id))
            continue
        rels_all = disc.get(c, [])
        rels_d = [r for r in rels_all if _requires_ok(r, items)]          # 원 적용 조건 충족 관계만
        rels_na = [r for r in rels_all if not _requires_ok(r, items)]     # 적용 조건 미충족 → 어느 방향으로도 쓰지 않음(MISSING)
        if rels_na and not rels_d and it.state in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE"):
            out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", it.state + "|APPLICABILITY_UNMET", tuple(r.id for r in rels_na),
                                    tuple(sorted({r.source for r in rels_na})), it.evidence_id))
            continue
        if it.state == "CONFIRMED_POSITIVE":
            d_ok = [r for r in rels_d if _qualifier_ok(r, it) is True]
            d_und = [r for r in rels_d if _qualifier_ok(r, it) is None]
            if d_ok:
                cls, rels = "DISCRIMINATING_FOR_ALT", d_ok
            elif d_und:
                cls, rels = "MISSING_DISCRIMINATOR", d_und            # 정량 조건 판정 불가(값·단위 없음)
            elif c in scope["COPD_PRESENT"]:
                cls, rels = "EXPLAINED_BY_CHRONIC_STATE", scope["COPD_PRESENT"][c]
            elif c in scope["COPD_EXACERBATION"]:
                cls, rels = "EXPLAINED_BY_EXACERBATION_SCOPE", scope["COPD_EXACERBATION"][c]
            elif c in sup:
                cls, rels = "UNEXPLAINED_SUPPORTS_ALT", sup[c]
            else:
                cls, rels = "UNEXPLAINED_NO_KNOWLEDGE", []
            out.append(ResidualItem(c, cls, it.state, tuple(r.id for r in rels), tuple(sorted({r.source for r in rels})), it.evidence_id))
        elif rels_all and it.state in UNKNOWN_STATES:
            out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", it.state, tuple(r.id for r in rels_all), tuple(sorted({r.source for r in rels_all})),
                                    it.evidence_id))
    for c in sorted(set(disc) - set(items)):                          # 지식에는 있으나 입력 계약에 없는 구별 소견(예: 흉막성 흉통, 일측 하지) = 기록 없음
        out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", "NO_RECORD|NOT_IN_INPUT_CONTRACT", tuple(r.id for r in disc[c]),
                                tuple(sorted({r.source for r in disc[c]})), None))
    ctx = getattr(kb, "context_subjects", {}) or {}
    for x in out:
        x.context_relation_ids = tuple(ctx.get(x.concept, ()))
    for c in sorted(set(excl) - set(items)):
        out.append(ResidualItem(c, "MISSING_DISCRIMINATOR", "NO_RECORD|NOT_IN_INPUT_CONTRACT", tuple(r.id for r in excl[c]),
                                tuple(sorted({r.source for r in excl[c]})), None))
    return out


def independent_groups(asof: AsOfInput, kb: KnowledgeBase, concepts: list, extra_items=None) -> tuple:
    """구별 근거 소견을 graph_engine.eval_disease 의 지지 묶음(union-find: 같은 source_id·DEPENDS_ON·IS_A)으로 묶는다 — 재사용."""
    if not concepts:
        return ()
    g = GE.MedGraph("DO01B_GROUPING")
    g.add_node("DX:ALT", "DISEASE", "alt", "TOY", "grouping-only")
    for c in concepts:
        g.add_node(c, "FINDING", c, "TOY", "grouping-only")
        g.add_edge(c, "SUGGESTS", "DX:ALT", "TOY", "grouping-only")
    for r in kb.of("DEPENDS_ON"):
        if r.subject in concepts and r.object in concepts:
            g.add_edge(r.subject, "DEPENDS_ON", r.object, "TOY", r.id)
    view = {}
    for c in concepts:
        it = merged_items(asof, extra_items)[c]
        view[c] = GE.EvidenceRecord(c, GE.Status.POSITIVE, _source_id(it, asof.case_key), 0.0, 0.0, "record", evidence_id=it.evidence_id or c)
    de = GE.eval_disease(g, "DX:ALT", view, {})
    return de.support_groups


def audit(asof: AsOfInput, chronic: ChronicContext, kb: KnowledgeBase, alt: str = "PE", extra_items=None) -> AuditResult:
    r = _audit(asof, chronic, kb, alt, extra_items)
    bad = set(getattr(kb, "forbidden", []) or []) | set(getattr(kb, "context", []) or [])
    used = {rid for x in r.residual for rid in x.relation_ids} | {rid for _c, ids, _ok in r.risk_factors for rid in ids}
    if used & bad:                                    # DO_NOT_USE·CONTEXT 관계가 판정 근거에 쓰이면 즉시 실패
        raise RuntimeError(f"판정 근거에 비허용 관계 사용: {sorted(used & bad)}")
    return r


def _audit(asof: AsOfInput, chronic: ChronicContext, kb: KnowledgeBase, alt: str = "PE", extra_items=None) -> AuditResult:
    hyp = {"COPD_PRESENT": chronic.present, "COPD_EXACERBATION_HYPOTHESIS": chronic.exacerbation_origin,
           "alt": alt, "alt_hypothesis_origin": "AUDIT_CANDIDATE(가설 비교 대상, 진단 아님)"}
    if not chronic.present:
        return AuditResult("NOT_APPLICABLE", ("NO_CHRONIC_DISEASE_PRESENT",), hypotheses=hyp, knowledge_origin=kb.origin)
    if not kb.of("DISCRIMINATES_FOR", alt) and not kb.of("SUPPORTS_DISEASE", alt):
        return AuditResult("NOT_APPLICABLE", ("NO_KNOWLEDGE_FOR_ALT",), hypotheses=hyp, knowledge_origin=kb.origin)
    flags = getattr(kb, "flags", {}) or {}
    if kb.origin == "RELATIONS_YAML" and "coexistence_plausible" not in flags:
        return AuditResult("NOT_APPLICABLE", ("NO_SOURCED_COEXISTENCE_PLAUSIBILITY",), hypotheses=hyp, knowledge_origin=kb.origin)
    res = residual_evidence(asof, chronic, kb, alt, extra_items)
    conflict = "DUPLICATE_EVENT_ID" in (asof.audit.get("rejected_codes") or [])     # 같은 원천 기록에 서로 다른 내용(모순) — 어댑터가 첫 기록만 유지
    disc = [r.concept for r in res if r.cls == "DISCRIMINATING_FOR_ALT"]
    groups = independent_groups(asof, kb, disc, extra_items)
    items_all = merged_items(asof, extra_items)
    rf = tuple((c, tuple(r.id for r in rs), all(_requires_ok(r, items_all) for r in rs))
               for c, rs in sorted(kb.subjects("RISK_FACTOR_FOR", alt).items()) if c in items_all and items_all[c].state == "CONFIRMED_POSITIVE")
    if groups:                                        # 추가 페널티: 독립 구별 근거 묶음이 있어야만 alt 를 공존 가설에 넣는다
        why = tuple(f"DISCRIMINATING_GROUP:{'+'.join(sorted(gp))}" for gp in groups) + (("INPUT_CONFLICT_REJECTED_RECORD",) if conflict else ())
        single = set((flags.get("single_item_review") or []))
        used_ids = {rid for x in res if x.cls == "DISCRIMINATING_FOR_ALT" for rid in x.relation_ids}
        basis = "SINGLE_SCORE_ITEM_ONLY" if used_ids and used_ids <= single else "DISCRIMINATING_GROUP"
        if basis == "SINGLE_SCORE_ITEM_ONLY":
            why = why + (f"REVIEW_BASIS:SINGLE_SCORE_ITEM:{'+'.join(sorted(used_ids))}",)
        return AuditResult("COEXISTENCE_REVIEW", why, res, groups, hyp, kb.origin, rf, basis)
    missing = [r.concept for r in res if r.cls == "MISSING_DISCRIMINATOR"]
    if missing:
        lab = {x.concept: ("APPLICABILITY_UNMET_RISK_FACTOR" if (x.cls == "MISSING_DISCRIMINATOR" and "APPLICABILITY_UNMET" in x.state
                                                                   and any(r.predicate == "RISK_FACTOR_FOR" for r in kb.relations if r.id in x.relation_ids))
                           else "MISSING") for x in res if x.cls == "MISSING_DISCRIMINATOR"}
        return AuditResult("HOLD_MISSING_INFORMATION", tuple(f"{lab[c]}:{c}" for c in missing), res, (), hyp, kb.origin, rf)
    unexplained = [r.concept for r in res if r.cls in ("UNEXPLAINED_SUPPORTS_ALT", "UNEXPLAINED_NO_KNOWLEDGE")]
    if unexplained:
        return AuditResult("HOLD_INSUFFICIENT_EVIDENCE", tuple(f"UNEXPLAINED_WITHOUT_DISCRIMINATION:{c}" for c in unexplained), res, (), hyp,
                           kb.origin, rf)
    # R070 분기: 지식에 배제 검사(R050)가 있으면 이 분기는 실행되지 않는다(배제 검사 미충족은 위의 MISSING 경로가 먼저 처리).
    # relations.yaml v1 에는 R050 이 있으므로 현재 도달 불가 — 지식에서 R050 이 빠질 때를 위한 방어 분기.
    if flags.get("low_prob_cannot_exclude") and not kb.of("EXCLUSION_TEST", alt):
        return AuditResult("HOLD_MISSING_INFORMATION", (f"NO_EXCLUSION_TEST_IN_KNOWLEDGE:{flags['low_prob_cannot_exclude']}",), res, (), hyp,
                           kb.origin, rf)
    if conflict:                                      # 모순 기록이 있으면 '모두 확인 음성'을 확정할 수 없다
        return AuditResult("HOLD_MISSING_INFORMATION", ("INPUT_CONFLICT_REJECTED_RECORD",), res, (), hyp, kb.origin, rf)
    return AuditResult("NO_ADDITIONAL_SIGNAL", ("ALL_POSITIVE_FINDINGS_IN_SCOPE_AND_DISCRIMINATORS_CONFIRMED_NEGATIVE",), res, (), hyp, kb.origin, rf)

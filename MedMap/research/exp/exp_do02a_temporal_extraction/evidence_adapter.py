"""contract.ClinicalEvidence → exp01b graph_engine.EvidenceRecord / PatientRecord 어댑터(산출물 5). 파일 I/O 없음.

변환 규칙(사전 고정)
  1. 시점 T 기준으로 time_availability == AVAILABLE_AS_OF 이고 available_at ≤ T 인 근거만(이중 확인).
  2. permitted_use 가 PROHIBITED_FOR_REASONING / DEPRECATED 이면 제외. REFERENCE_ONLY 도 기본 제외(allow_reference_only=False).
  3. concept_id 가 UNMAPPED:* 이거나 mapping_status 가 allowed_mappings(기본 EXACT_MATCH) 밖이면 제외
     — 일반 흉통의 흉막성 후보(RELATED_MATCH)는 흉통 노드(HP:0100749)로만 들어간다.
  4. experiencer != PATIENT, assertion ∈ {NOT_PATIENT, CONDITIONAL, NOT_MENTIONED, NOT_EVALUABLE} 이면 기록을 만들지 않음
     (NOT_MENTIONED 은 graph_engine 의 NOT_RECORDED 로 남는다 — 음성 아님).
  5. HISTORICAL 은 현재 소견 노드에 넣지 않는다(과거 객혈 ≠ 현재 객혈, 과거 DVT ≠ 현재 DVT). history 목록으로만 보고.
  6. PRESENT → POSITIVE, ABSENT → NEGATIVE, UNCERTAIN → UNCERTAIN.
     악성종양(HP:0002664)은 cancer_status 가 활성 계열일 때만 POSITIVE, 상태 불명이면 UNCERTAIN.
  7. 같은 노드에 근거가 여러 개면 1개 기록만 만든다(독립 근거 수 증가 금지). 서로 모순(POSITIVE·NEGATIVE)이면 UNCERTAIN.
     source_id 는 반복 묶음 ID(없으면 원 source_id) — graph_engine 의 같은 출처 묶음 규칙과 맞춘다.
  8. value 에 좌우·발생 양상 등 속성을 'k=v;' 문자열로 보존(graph_engine 은 수식어 노드가 없음).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import _paths  # noqa: F401
from contract import ClinicalEvidence  # noqa: E402
import graph_engine as GE  # noqa: E402

ADAPTER_VERSION = "do02a-evidence-adapter-0.1.0"
_SKIP_ASSERT = {"NOT_PATIENT", "CONDITIONAL", "NOT_MENTIONED", "NOT_EVALUABLE"}
_CANCER_ACTIVE = {"METASTATIC", "RECURRENT", "ON_TREATMENT", "ACTIVE"}


@dataclass
class AdapterReport:
    used: list = field(default_factory=list)          # (evidence_id, node_id, status)
    skipped: list = field(default_factory=list)       # (evidence_id, reason)
    history: list = field(default_factory=list)       # (evidence_id, concept_id)
    conflicts: list = field(default_factory=list)     # node_id
    collapsed: dict = field(default_factory=dict)     # node_id → [evidence_id...]

    def reasons(self) -> dict:
        out: dict = {}
        for _, r in self.skipped:
            out[r] = out.get(r, 0) + 1
        return out


def _status(e: ClinicalEvidence):
    a = e.assertion_status.value
    if e.concept_id == "HP:0002664" and a == "PRESENT":
        cs = (e.provenance.get("attributes") or {}).get("cancer_status")
        return GE.Status.POSITIVE if cs in _CANCER_ACTIVE else GE.Status.UNCERTAIN
    return {"PRESENT": GE.Status.POSITIVE, "ABSENT": GE.Status.NEGATIVE, "UNCERTAIN": GE.Status.UNCERTAIN}[a]


def _value(e: ClinicalEvidence) -> str | None:
    attrs = e.provenance.get("attributes") or {}
    parts = []
    if e.laterality:
        parts.append(f"laterality={e.laterality}")
    for k in ("onset_pattern", "change", "exertion_context", "aggravation", "cancer_status", "documented_value"):
        if attrs.get(k) is not None:
            parts.append(f"{k}={attrs[k]}")
    return ";".join(parts) or None


def eligible(e: ClinicalEvidence, as_of: datetime, allowed_mappings=("EXACT_MATCH",),
             allow_reference_only: bool = False) -> str | None:
    """사용 불가 사유(문자열) 또는 None(사용 가능)."""
    if e.time_availability.value != "AVAILABLE_AS_OF":
        return f"TIME_{e.time_availability.value}"
    if e.available_at is None or e.available_at > as_of:
        return "AVAILABLE_AT_AFTER_AS_OF"
    if e.permitted_use.value in ("PROHIBITED_FOR_REASONING", "DEPRECATED"):
        return f"USE_{e.permitted_use.value}"
    if e.permitted_use.value == "REFERENCE_ONLY" and not allow_reference_only:
        return "USE_REFERENCE_ONLY"
    if e.concept_id.startswith("UNMAPPED:"):
        return "UNMAPPED_CONCEPT"
    if e.mapping_status.value not in allowed_mappings:
        return f"MAPPING_{e.mapping_status.value}"
    if e.experiencer not in (None, "PATIENT"):
        return f"EXPERIENCER_{e.experiencer}"
    if e.assertion_status.value in _SKIP_ASSERT:
        return f"ASSERTION_{e.assertion_status.value}"
    return None


def to_patient_record(evidences: list[ClinicalEvidence], patient_id: str, as_of: datetime, *,
                      allowed_mappings=("EXACT_MATCH",), allow_reference_only: bool = False
                      ) -> tuple[GE.PatientRecord, AdapterReport]:
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    rep = AdapterReport()
    by_node: dict[str, list[ClinicalEvidence]] = {}
    for e in sorted(evidences, key=lambda x: x.evidence_id):
        pk = e.provenance.get("patient_key")
        if pk is not None and pk != patient_id:
            rep.skipped.append((e.evidence_id, "OTHER_PATIENT"))
            continue
        why = eligible(e, as_of, allowed_mappings, allow_reference_only)
        if why:
            rep.skipped.append((e.evidence_id, why))
            continue
        if e.assertion_status.value == "HISTORICAL":
            rep.history.append((e.evidence_id, e.concept_id))
            rep.skipped.append((e.evidence_id, "HISTORICAL_NOT_CURRENT_NODE"))
            continue
        by_node.setdefault(e.concept_id, []).append(e)
    pr = GE.PatientRecord(patient_id)
    for node in sorted(by_node):
        g = by_node[node]
        stats = {_status(x) for x in g}
        if GE.Status.POSITIVE in stats and GE.Status.NEGATIVE in stats:
            st = GE.Status.UNCERTAIN
            rep.conflicts.append(node)
        elif len(stats) == 1:
            st = next(iter(stats))
        else:                                   # POSITIVE+UNCERTAIN 또는 NEGATIVE+UNCERTAIN → 확정 쪽(가장 최근 근거) 대신 보수적으로 UNCERTAIN
            st = GE.Status.UNCERTAIN
            rep.conflicts.append(node)
        rep_e = max(g, key=lambda x: (x.available_at, x.evidence_id))
        groups = {x.provenance.get("repeat_group") or x.source_id for x in g}
        src = sorted(groups)[0] if len(groups) == 1 else "multi:" + "|".join(sorted(groups))
        rec_t = rep_e.available_at.timestamp()
        obs_t = rep_e.observed_at.timestamp() if rep_e.observed_at and rep_e.observed_at <= rep_e.available_at else rec_t
        pr.add(GE.EvidenceRecord(node, st, src, obs_t, rec_t, "record", value=_value(rep_e),
                                 evidence_id=f"{ADAPTER_VERSION}:{rep_e.evidence_id}",
                                 provenance=f"do02a:{rep_e.provenance.get('rule_id')}|n={len(g)}"))
        rep.used.append((rep_e.evidence_id, node, st.value))
        if len(g) > 1:
            rep.collapsed[node] = sorted(x.evidence_id for x in g)
    return pr, rep

"""여러 입력 경로의 통합 근거 모으기 — 환자·방문 검증, 같은 사건 중복, 반복 측정, 정정, 충돌 보존. 새 추론 없음(엔진 FactState 가 CONFLICT 를 계산).

규칙
  1 환자 키가 다른 근거가 하나라도 있으면 중단(PatientMixError). 다른 방문 현재 소견은 기존 link_guard 가 차단(브리지에서).
  2 같은 실제 사건 = 같은 clinical_event_key + 같은 개념 + 같은 값·단위·단언 → 첫 근거 하나만 유지, 나머지는 merged(원 출처 목록 보존).
     같은 사건 키인데 값·단언이 다르면 덮어쓰지 않고 둘 다 유지 + 충돌 기록(SAME_EVENT_DIVERGENT).
  3 같은 개념·다른 사건 키 = 반복 측정·다른 시점 → 모두 유지(합치지 않음).
  4 정정: provenance['corrects'] = 이전 evidence_id → 이전 근거는 permitted_use DEPRECATED(삭제 아님), 정정 근거 활성. 늦게 들어왔다는 이유만으로 덮어쓰지 않는다.
  5 충돌: 같은 개념에 PRESENT 와 ABSENT 가 서로 다른 출처에서 → 둘 다 유지, 출처 쌍 기록(SOURCE_DISAGREEMENT) — 엔진이 CONFLICT 로 판단.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import datetime

import b02paths  # noqa: F401
from contract import AssertionStatus as AS, PermittedUse as PU


class PatientMixError(ValueError):
    pass


def _sig(e):
    return (e.concept_id, e.numeric_value, e.measurement_unit, e.assertion_status.value, tuple(e.provenance.get("values", [])))


def known_at(e):
    """BASE-03 D2: 근거가 알려진 시각 = max(available_at, provenance documented_at). 없으면 None(시각 불명)."""
    ts = [e.available_at]
    d = (e.provenance or {}).get("documented_at")
    if d:
        ts.append(datetime.fromisoformat(d) if isinstance(d, str) else d)
    ts = [t for t in ts if t is not None]
    return max(ts) if ts else None


def assemble(patient_key: str, evidences: list, as_of: datetime | None = None) -> tuple[list, dict]:
    """as_of(BASE-03 D2 수정): 주어지면 정정은 정정 근거가 as_of 에 알려졌을 때만 적용한다(미래 정정 무시, 정정 시각 불명 → 대상 미확인).
    as_of 없음 = BASE-02 동작(시점 무관 적용) — 기존 시험·재현용으로 유지."""
    rep = {"merged_duplicates": [], "same_event_divergent": [], "repeated_measurements": [], "corrections": [], "source_disagreements": [], "n_in": len(evidences),
           "as_of": as_of.isoformat() if as_of else None}
    bad = sorted({e.patient_key for e in evidences if e.patient_key != patient_key})
    if bad:
        raise PatientMixError(f"다른 환자 근거 {len(bad)}개 키 — 중단")
    ids = [e.evidence_id for e in evidences]
    if len(ids) != len(set(ids)):
        raise ValueError("중복 evidence_id — 어댑터 규칙 위반")
    kept, seen = [], {}
    for e in evidences:
        k = (e.clinical_event_key, e.concept_id)
        if e.clinical_event_key and k in seen:
            first = seen[k]
            if _sig(first) == _sig(e):
                rep["merged_duplicates"].append((first.evidence_id, e.evidence_id, e.source_type))
                i = kept.index(first)
                also = list(first.provenance.get("also_from", [])) + [{"evidence_id": e.evidence_id, "source_type": e.source_type}]
                kept[i] = seen[k] = replace(first, provenance={**first.provenance, "also_from": also})
                continue
            rep["same_event_divergent"].append((first.evidence_id, e.evidence_id))
        seen.setdefault(k, e)
        kept.append(e)
    by_id = {e.evidence_id: i for i, e in enumerate(kept)}
    for i, e in enumerate(list(kept)):
        tgt = e.provenance.get("corrects")
        if tgt:
            if tgt not in by_id:
                rep["corrections"].append((tgt, e.evidence_id, "TARGET_NOT_FOUND_KEPT_BOTH"))
                continue
            j = by_id[tgt]
            if as_of is not None:
                k = known_at(e)
                if k is None:
                    kept[j] = replace(kept[j], provenance={**kept[j].provenance, "correction_time_unknown_by": e.evidence_id, "engine_hold": "CORRECTION_TIME_UNKNOWN"})
                    rep["corrections"].append((tgt, e.evidence_id, "CORRECTION_TIME_UNKNOWN_TARGET_HELD"))
                    continue
                if k > as_of:
                    rep["corrections"].append((tgt, e.evidence_id, "CORRECTION_AFTER_AS_OF_IGNORED"))
                    continue
            kept[j] = replace(kept[j], permitted_use=PU.DEPRECATED, provenance={**kept[j].provenance, "corrected_by": e.evidence_id})
            rep["corrections"].append((tgt, e.evidence_id, "PREVIOUS_DEPRECATED_NOT_DELETED"))
    by_c = defaultdict(list)
    for e in kept:
        if e.permitted_use is not PU.DEPRECATED:
            by_c[e.concept_id].append(e)
    for c, es in by_c.items():
        keys = {e.clinical_event_key for e in es}
        if len(keys) > 1 and any(e.numeric_value is not None for e in es):
            rep["repeated_measurements"].append((c, len(keys)))
        pos = [e for e in es if e.assertion_status is AS.PRESENT]
        neg = [e for e in es if e.assertion_status is AS.ABSENT]
        if pos and neg:
            rep["source_disagreements"].append((c, sorted({e.source_type for e in pos}), sorted({e.source_type for e in neg})))
    rep["n_out"] = len(kept)
    return kept, rep


def active_for_engine(evidences: list) -> list:
    """엔진에 넘길 근거: DEPRECATED(정정된 이전 값) 제외. 원본은 assemble 결과에 그대로 남는다."""
    return [e for e in evidences if e.permitted_use is not PU.DEPRECATED and not (e.provenance or {}).get("engine_hold")]

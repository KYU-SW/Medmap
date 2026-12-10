"""04B-TEMPORAL 기록 계층(FixRecord 호환 확장, 04B-FIX 무수정).

A 원본·설명 계층: 원 사건 전 필드(시각은 UTC 정규화), 정정·철회 관계, 출처 — evidence_view(FIX 그대로)
B 추론 의미 계층: 판단 시점 T 에서 유효한 사건 집합과 그 사실 상태 — effective_signature(개념) 는 T 를 포함하지 않는다.
  → 판단 시점만 바뀌고 유효 사건·사실 상태가 같으면 서명이 같다(시간 정보 검사는 유효 사건 선택 단계에서 그대로 수행).

FIX 대비 시간 정책 변경(TIME_POLICY_VERSION):
  1 가용 시점 = max(available_at, documented_at, corrected_at). 셋 다 없으면 observed_at. **모두 없으면 TIME_UNCERTAIN**
    (FIX 는 md04 기존 정책대로 포함 — 이번 사양 §3 '시각이 전혀 없는 기록은 무조건 가용하다고 처리하지 않는다').
    예외: 실험 설계가 판단 시점에 부여한 가설(HYPOTHESIS·EXPERIMENTAL)은 가용(01A·03A-R1 의 H1 정의).
  2 시간대 없는 시각·형식 오류 = TIME_INVALID(→ 미확인). 시간대가 달라도 같은 순간이면 같은 내용(UTC 정규화).
  3 철회: retracted_at ≤ T 일 때만 철회 적용, 철회 시각 없음 = 철회 시점 불명 → 그 사건을 미확인(UNCERTAIN)으로 보존
    (FIX 는 시각 없는 철회를 즉시 적용 — 과거 판단에 미래 철회가 섞일 수 있음).
  4 정정: 정정 사건이 T 에 가용하면 대상 제외(SUPERSEDED), 정정 사건의 시각이 불명이면 대상도 미확인, 미래 정정은 무시.
미확인 처리 = 사건을 지우지 않고 상태만 UNCERTAIN 인 자리표시 사건으로 색인(사실 값 UNKNOWN, 사유 UNCERTAIN). 원 사건은 events 에 그대로 보존.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone

import _paths  # noqa: F401
from md04bfix.record_fix import FixRecord, _prov

TIME_POLICY_VERSION = "time_policy_t1@2026-11-26"
LOGIC_FIELDS = ("concept", "status", "kind", "temporality", "observed_at", "hyp_origin", "source_event_key")


def parse_dt(v):
    """None / aware datetime / 'INVALID'."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo is not None else "INVALID"
    try:
        d = datetime.fromisoformat(str(v))
    except ValueError:
        return "INVALID"
    return d if d.tzinfo is not None else "INVALID"


def utc(v):
    d = parse_dt(v)
    return d.astimezone(timezone.utc).isoformat() if isinstance(d, datetime) else d


def availability(e):
    """정보 가용 시점(aware datetime) / None(시각 없음) / 'INVALID'."""
    p = _prov(e)
    ts = [parse_dt(e.available_at), parse_dt(p.get("documented_at")), parse_dt(p.get("corrected_at"))]
    if "INVALID" in ts:
        return "INVALID"
    ts = [t for t in ts if t is not None]
    if ts:
        return max(ts)
    o = parse_dt(e.observed_at)
    return o


def is_future(t, as_of) -> bool:
    return t > as_of


def correction_known(t, as_of) -> bool:
    return isinstance(t, datetime) and t <= as_of


def retraction_applies(ra, as_of) -> bool:
    return ra <= as_of


def _canon(v):
    if isinstance(v, datetime):
        return utc(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, (tuple, list)):
        return [_canon(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _canon(x) for k, x in sorted(v.items())}
    return v if v is None or isinstance(v, (str, int, bool)) else repr(v)


TIME_KEYS = ("documented_at", "corrected_at", "retracted_at", "ref_valid_from", "ref_valid_to")


def full_content(e) -> list:
    """원본 계층: 전 필드(시각 UTC 정규화, provenance 시각도 정규화)."""
    p = {k: (utc(v) if k in TIME_KEYS else v) for k, v in _prov(e).items()}
    return [_canon(getattr(e, f)) for f in ("event_id", "patient_id", "concept", "status", "kind", "temporality", "observed_at", "available_at",
                                            "source_doc", "source_event_key", "value", "unit", "method", "ref_low", "ref_high", "hyp_origin")] + \
        [type(e.value).__name__, type(e.ref_high).__name__, _canon(sorted(p.items()))]


def logic_content(e) -> list:
    """의미 계층(사실 계산이 실제로 읽는 필드만 — md04 PatientRecord.fact: 상태·종류·시간성·관측 시각(같은 시각 충돌)·중복 키·가설 출처)."""
    return [_canon(getattr(e, f)) for f in LOGIC_FIELDS] + [str(_prov(e).get("why", ""))]


def _h(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()


class TemporalRecord(FixRecord):
    def _build(self):
        self.excluded_reasons, self.uncertain_reasons = {}, {}
        prov = {e.event_id: _prov(e) for e in self.events}
        by_id = {e.event_id: e for e in self.events}

        def avail(e):
            if e.kind == "HYPOTHESIS" and e.hyp_origin == "EXPERIMENTAL" and availability(e) is None:
                return self.as_of                              # 실험 설계 가설: 판단 시점에 부여
            return availability(e)

        def known(e):
            return correction_known(avail(e), self.as_of)

        unc, excl = {}, {}
        for e in self.events:
            t = avail(e)
            if t == "INVALID":
                unc[e.event_id] = "TIME_INVALID"
            elif t is None:
                unc[e.event_id] = "TIME_UNCERTAIN"
            elif is_future(t, self.as_of):
                excl[e.event_id] = "AVAILABLE_AFTER_AS_OF"
        for eid, p in prov.items():
            if eid in excl or eid in unc:
                continue
            if str(p.get("retracted", "")).lower() == "true":
                ra = parse_dt(p.get("retracted_at"))
                if ra is None or ra == "INVALID":
                    unc[eid] = "RETRACTION_TIME_UNCERTAIN"
                elif retraction_applies(ra, self.as_of):
                    excl[eid] = "RETRACTED"
        for eid, p in prov.items():
            tgt = p.get("supersedes")
            if not tgt or tgt not in by_id or eid in excl:
                continue
            c = by_id[eid]
            if eid in unc:
                if unc[eid] in ("TIME_UNCERTAIN", "TIME_INVALID") and tgt not in excl:
                    unc[tgt] = "CORRECTION_TIME_UNCERTAIN"
            elif known(c) and tgt not in excl:
                excl[tgt] = "SUPERSEDED"
                unc.pop(tgt, None)
        self._index, self.merged_duplicates, self.excluded_after_as_of = {}, [], []
        seen_key = {}
        for e in sorted(self.events, key=lambda x: x.event_id):
            if e.event_id in excl:
                self.excluded_reasons[e.event_id] = excl[e.event_id]
                if excl[e.event_id] == "AVAILABLE_AFTER_AS_OF":
                    self.excluded_after_as_of.append(e.event_id)
                continue
            if e.kind in ("DISCHARGE_DX", "FINAL_DX"):
                self.excluded_after_as_of.append(e.event_id)
                self.excluded_reasons[e.event_id] = "POST_HOC_DIAGNOSIS"
                continue
            if e.event_id in unc:
                self.uncertain_reasons[e.event_id] = unc[e.event_id]
                e = replace(e, status="UNCERTAIN", available_at=None, observed_at=None, source_event_key=None,
                            provenance=tuple(e.provenance) + (("why", unc[e.event_id]),))
            if e.source_event_key:
                k = (e.source_event_key, e.concept, e.status)
                if k in seen_key:
                    self.merged_duplicates.append((seen_key[k], e.event_id))
                    continue
                seen_key[k] = e.event_id
            self._index.setdefault(e.concept, []).append(e)
        # FIX concept_hash(원본 계층, T 포함)와의 호환
        self._by_concept_all = {}
        for e in self.events:
            self._by_concept_all.setdefault(e.concept, []).append(e)
        directives = sorted((eid, str(p.get("supersedes", "")), str(p.get("retracted", "")), str(utc(p.get("retracted_at"))))
                            for eid, p in prov.items() if p.get("supersedes") or p.get("retracted"))
        self._directives_hash = _h(directives)
        self._chash, self._sig = {}, {}
        self._orig = by_id

    def effective_signature(self, concept: str, logic_only: bool = False) -> str:
        """판단 시점 T 를 포함하지 않는 의미 서명: 유효 사건 내용(보수: 전 필드 / logic_only: 사실 계산 필드) + 사실 상태."""
        k = (concept, logic_only)
        s = self._sig.get(k)
        if s is None:
            evs = self._index.get(concept, ())
            f = self.fact(concept)
            if logic_only:
                body = sorted(json.dumps(logic_content(e), default=str) for e in evs)
                facts = [f.value, f.reason, len(f.events)]
            else:
                body = sorted(json.dumps(full_content(self._orig.get(e.event_id, e)) + [e.status], default=str) for e in evs)
                facts = [f.value, f.reason, list(f.events)]
            s = _h([TIME_POLICY_VERSION, self.patient_id, concept, facts, body])
            self._sig[k] = s
        return s

    def time_points(self):
        """시간 작업 목록 재료: (시각, 개념) — 이 시각을 지나면 그 개념의 유효 상태가 바뀔 수 있다."""
        out = []
        by_id = {e.event_id: e for e in self.events}
        for e in self.events:
            t = availability(e)
            if isinstance(t, datetime):
                out.append((t, e.concept))
            p = _prov(e)
            ra = parse_dt(p.get("retracted_at"))
            if isinstance(ra, datetime):
                out.append((ra, e.concept))
            tgt = by_id.get(p.get("supersedes"))
            if tgt is not None and isinstance(t, datetime):
                out.append((t, tgt.concept))
        return out


def as_temporal(record) -> TemporalRecord:
    if type(record) is TemporalRecord:
        return record
    return TemporalRecord(record.patient_id, record.as_of, tuple(record.events))

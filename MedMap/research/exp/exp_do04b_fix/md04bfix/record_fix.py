"""04B-FIX 기록 계층(호환 확장 — md04 PatientRecord 무수정, 하위 클래스).

수정 전 재현(repro_before_*_v2):
  - documented_at(작성 시점)이 판단 시점 이후여도 사용(C03) — md04 는 available_at 또는 observed_at 만 봄
  - 검사 외 기록의 철회(retracted=true)·정정(supersedes)을 무시(C10) — labs_v2 는 LAB/VITAL 만 처리
  - 사실 캐시 지문 = (사건 id, 개념, 상태) — 시점·temporality·종류·중복 키·값·단위·출처 변경을 못 봄(C01·C02·C13)
수정:
  1 가용 시점 = max(available_at, documented_at) (둘 다 없으면 observed_at, 셋 다 없으면 md04 기존 정책 그대로 포함 — 한계로 기록).
    시간 순서(observed_at)와 정보 가용 시점(available_at·documented_at)은 구분해 보존한다.
  2 retracted=true 사건과 supersedes 대상 사건은 모든 종류에서 제외(제외 사유 기록, 원 사건은 events 에 그대로 남음 — 과거 기록 덮어쓰기 없음)
  3 개념별 불변 내용 해시(방법 A): 그 개념의 모든 사건(판단 시점 이후 사건 포함)의 전 필드 + 전체 정정·철회 지시 + 기록 정책 버전.
    사실 캐시 키 = (환자, 판단 시점, 개념, 개념 내용 해시). 의미 동일 기록(관련 없는 개념의 사건 추가 등)은 재사용, 판단 영향 정보 변경 시 재계산.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from md04.patient import PatientRecord

RECORD_POLICY_VERSION = "record_fix@2026-11-25"


def _prov(e) -> dict:
    return dict(e.provenance or ())


def _parse_dt(v):
    if v is None or isinstance(v, datetime):
        return v
    try:
        d = datetime.fromisoformat(str(v))
    except ValueError:
        return "INVALID"
    return d if d.tzinfo is not None else "INVALID"        # 시간대 없는 시각은 추정하지 않는다


def availability_time(e):
    """정보 가용 시점. documented_at 형식 오류는 'INVALID'(→ 보수적으로 사용 안 함)."""
    doc = _parse_dt(_prov(e).get("documented_at"))
    if doc == "INVALID":
        return "INVALID"
    ts = [x for x in (e.available_at, doc) if x is not None]
    if ts:
        return max(ts)
    return e.observed_at


def _canon(v):
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, float):
        return repr(v)                     # nan·inf 구분 보존
    if isinstance(v, (tuple, list)):
        return [_canon(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _canon(x) for k, x in sorted(v.items())}
    return v if v is None or isinstance(v, (str, int, bool)) else repr(v)


def event_content(e) -> list:
    """사건의 모든 의미 필드(관측·작성·가용 시점, 값·단위·방법·기준값, 상태·종류·시간성, 출처·원 기록 키·provenance 전체)."""
    return [_canon(getattr(e, f)) for f in ("event_id", "patient_id", "concept", "status", "kind", "temporality", "observed_at", "available_at",
                                            "source_doc", "source_event_key", "value", "unit", "method", "ref_low", "ref_high", "hyp_origin")] + \
        [type(e.value).__name__, type(e.ref_high).__name__, _canon(sorted(_prov(e).items()))]


class FixRecord(PatientRecord):
    def _build(self):
        self.excluded_reasons = {}
        prov = {e.event_id: _prov(e) for e in self.events}

        def known(e):                                       # 판단 시점에 이미 알려진 기록인가(사후 정정의 시간 누수 차단, v2)
            t = availability_time(e)
            return t != "INVALID" and (t is None or t <= self.as_of)

        def is_retracted(p):                                # retracted_at 이 판단 시점 이후면 아직 철회 전, 시각 없으면 보수적으로 철회 적용
            if str(p.get("retracted", "")).lower() != "true":
                return False
            ra = _parse_dt(p.get("retracted_at"))
            return not isinstance(ra, datetime) or ra <= self.as_of
        retracted = {eid for eid, p in prov.items() if is_retracted(p)}
        superseded = {prov[e.event_id]["supersedes"] for e in self.events
                      if prov[e.event_id].get("supersedes") and e.event_id not in retracted and known(e)}
        self._index, self.merged_duplicates, self.excluded_after_as_of = {}, [], []
        seen_key = {}
        for e in sorted(self.events, key=lambda x: x.event_id):
            t = availability_time(e)
            if t == "INVALID":
                self.excluded_after_as_of.append(e.event_id)
                self.excluded_reasons[e.event_id] = "DOCUMENTED_AT_INVALID"
                continue
            if t is not None and t > self.as_of:
                self.excluded_after_as_of.append(e.event_id)
                self.excluded_reasons[e.event_id] = "AVAILABLE_AFTER_AS_OF"
                continue
            if e.kind in ("DISCHARGE_DX", "FINAL_DX"):
                self.excluded_after_as_of.append(e.event_id)
                self.excluded_reasons[e.event_id] = "POST_HOC_DIAGNOSIS"
                continue
            if e.event_id in retracted:
                self.excluded_reasons[e.event_id] = "RETRACTED"
                continue
            if e.event_id in superseded:
                self.excluded_reasons[e.event_id] = "SUPERSEDED"
                continue
            if e.source_event_key:
                k = (e.source_event_key, e.concept, e.status)
                if k in seen_key:
                    self.merged_duplicates.append((seen_key[k], e.event_id))
                    continue
                seen_key[k] = e.event_id
            self._index.setdefault(e.concept, []).append(e)
        # 개념별 내용 해시 재료(판단 시점 이후·제외 사건 포함 — 제외 여부 자체가 내용에 의존)
        self._by_concept_all = {}
        for e in self.events:
            self._by_concept_all.setdefault(e.concept, []).append(e)
        directives = sorted((eid, str(p.get("supersedes", "")), str(p.get("retracted", "")), str(p.get("retracted_at", ""))) for eid, p in prov.items()
                            if p.get("supersedes") or p.get("retracted"))
        self._directives_hash = hashlib.sha256(json.dumps(directives, default=str).encode()).hexdigest()
        self._chash = {}

    def concept_hash(self, concept: str) -> str:
        h = self._chash.get(concept)
        if h is None:
            evs = sorted((event_content(e) for e in self._by_concept_all.get(concept, ())), key=lambda x: json.dumps(x, default=str))
            payload = [RECORD_POLICY_VERSION, self.patient_id, _canon(self.as_of), concept, self._directives_hash, evs]
            h = hashlib.sha256(json.dumps(payload, default=str, sort_keys=True).encode()).hexdigest()
            self._chash[concept] = h
        return h

    def evidence_view(self, event_ids) -> tuple:
        """설명 정보(출처·시점): 근거 사건별 (id, 관측, 가용, 작성, 문서, 파생 부모). 매 평가마다 새로 만든다."""
        by = {e.event_id: e for e in self.events}
        out = []
        for i in sorted(event_ids):
            e = by.get(i)
            if e is None:
                out.append((i, None, None, None, None, None))
                continue
            p = _prov(e)
            out.append((i, _canon(e.observed_at), _canon(e.available_at), p.get("documented_at"), e.source_doc, p.get("parents")))
        return tuple(out)


def as_fix(record) -> FixRecord:
    return record if isinstance(record, FixRecord) else FixRecord(record.patient_id, record.as_of, tuple(record.events))


class FixCountingRecord(FixRecord):
    """사실 조회 계측 + 내용 해시 키 캐시. 키 = (환자, 판단 시점, 개념, 개념 내용 해시) — 다른 환자·시점·내용 재사용 불가."""

    def __init__(self, rec, cache: dict | None = None):
        super().__init__(rec.patient_id, rec.as_of, tuple(rec.events))
        self.calls = 0
        self.hits = 0
        self.misses = 0
        self._cache = cache

    def fact(self, concept):
        self.calls += 1
        if self._cache is not None:
            k = (self.patient_id, self.as_of, concept, self.concept_hash(concept))
            v = self._cache.get(k)
            if v is not None:
                self.hits += 1
                return v
            self.misses += 1
            v = super().fact(concept)
            self._cache[k] = v
            return v
        return super().fact(concept)

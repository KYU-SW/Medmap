"""L1 실제 환자 기록 계층. 불변(frozen) — L3 추론 결과를 여기에 쓰는 API 는 없다(write_inference 는 항상 거부).

사건(Event) 과 개념(concept) 구분: 같은 개념(예: 호흡곤란)이라도 시점·원천 사건이 다르면 다른 사건이다.
같은 사건의 중복 기록(source_event_key 동일)만 하나로 합치고, 원천 문서 목록은 provenance 로 남긴다.
같은 문서에 있는 서로 다른 두 관측은 합치지 않는다(SAME_SOURCE_DOC 의존 표시만).

사실 상태(3값 + 충돌): TRUE / FALSE / UNKNOWN(사유) / CONFLICT
  - 미기록·대기·미시행·해석 불가는 모두 UNKNOWN 이며 사유를 구분한다(음성으로 바꾸지 않는다).
가설 출처: H0(가설 없음, 과거 진단 기록만) / H1(EXPERIMENTAL — 실험 부여) / H2(PHYSICIAN — 판단 시점 이전 의사 잠정 진단 기록).
  퇴원 진단·사후 확정 진단(kind=DISCHARGE_DX·FINAL_DX)은 H2 로 쓸 수 없다.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

EVENT_STATUS = ("PRESENT", "ABSENT", "PENDING", "NOT_PERFORMED", "NOT_RECORDED", "UNINTERPRETABLE", "UNCERTAIN")
EVENT_KINDS = ("FINDING", "LAB", "VITAL", "DIAGNOSIS", "HISTORY", "MEDICATION", "PROCEDURE", "HYPOTHESIS", "DISCHARGE_DX", "FINAL_DX",
               "DEMOGRAPHIC")
HYP_ORIGINS = ("EXPERIMENTAL", "PHYSICIAN")
CURRENT_ONLY_KINDS = ("FINDING", "LAB", "VITAL")      # 과거 시점 관측은 현재 소견으로 쓰지 않는다


class PatientMixError(ValueError):
    pass


class LayerViolation(RuntimeError):
    pass


@dataclass(frozen=True)
class Event:
    event_id: str
    patient_id: str
    concept: str
    status: str
    kind: str = "FINDING"
    temporality: str = "CURRENT"          # CURRENT / HISTORICAL
    observed_at: datetime | None = None
    available_at: datetime | None = None
    source_doc: str | None = None
    source_event_key: str | None = None   # 원천 사건 식별자(같은 사건 중복 판별)
    value: object = None
    unit: str | None = None
    method: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    hyp_origin: str | None = None         # HYPOTHESIS 일 때 EXPERIMENTAL / PHYSICIAN
    provenance: tuple = ()

    def __post_init__(self):
        if self.status not in EVENT_STATUS:
            raise ValueError(f"{self.event_id}: status {self.status}")
        if self.kind not in EVENT_KINDS:
            raise ValueError(f"{self.event_id}: kind {self.kind}")
        if self.kind == "HYPOTHESIS" and self.hyp_origin not in HYP_ORIGINS:
            raise ValueError(f"{self.event_id}: 가설 출처 필수(H1 EXPERIMENTAL / H2 PHYSICIAN)")


@dataclass(frozen=True)
class FactState:
    value: str            # TRUE / FALSE / UNKNOWN / CONFLICT
    reason: str = ""
    events: tuple = ()    # 근거 사건 id


@dataclass
class PatientRecord:
    patient_id: str
    as_of: datetime
    events: tuple = ()
    _index: dict = field(default_factory=dict, repr=False)
    merged_duplicates: list = field(default_factory=list, repr=False)
    excluded_after_as_of: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        self.events = tuple(self.events)
        for e in self.events:
            if e.patient_id != self.patient_id:
                raise PatientMixError(f"{e.event_id}: patient {e.patient_id} ≠ {self.patient_id}")
        self._build()

    # ── 색인 ────────────────────────────────────────────────────────────────
    def _build(self):
        self._index, self.merged_duplicates, self.excluded_after_as_of = {}, [], []
        seen_key = {}
        for e in sorted(self.events, key=lambda x: x.event_id):
            t = e.available_at or e.observed_at
            if t is not None and t > self.as_of:
                self.excluded_after_as_of.append(e.event_id)
                continue
            if e.kind in ("DISCHARGE_DX", "FINAL_DX"):
                self.excluded_after_as_of.append(e.event_id)       # 사후 진단은 판단 입력 아님(참조 전용)
                continue
            if e.source_event_key:
                k = (e.source_event_key, e.concept, e.status)
                if k in seen_key:
                    self.merged_duplicates.append((seen_key[k], e.event_id))
                    continue
                seen_key[k] = e.event_id
            self._index.setdefault(e.concept, []).append(e)

    def usable(self) -> list:
        return [e for v in self._index.values() for e in v]

    def with_events(self, new_events) -> "PatientRecord":
        """새 정보 도착 → 새 레코드(이전 레코드는 그대로 — 이력 보존)."""
        return PatientRecord(self.patient_id, self.as_of, tuple(self.events) + tuple(new_events))

    def at(self, as_of: datetime) -> "PatientRecord":
        return PatientRecord(self.patient_id, as_of, self.events)

    def write_inference(self, *_a, **_k):
        raise LayerViolation("L3 추론 결과를 L1 실제 관측으로 쓸 수 없다(순환 추론 방지)")

    # ── 사실 상태 ───────────────────────────────────────────────────────────
    def fact(self, concept: str) -> FactState:
        evs = self._index.get(concept, [])
        cur = [e for e in evs if not (e.kind in CURRENT_ONLY_KINDS and e.temporality == "HISTORICAL")]
        hist_only = bool(evs) and not cur
        pos = [e for e in cur if e.status == "PRESENT"]
        negs = [e for e in cur if e.status == "ABSENT"]
        if pos and negs:
            same_time = {e.observed_at for e in pos} & {e.observed_at for e in negs}
            return FactState("CONFLICT", "PRESENT_AND_ABSENT" + ("_SAME_TIME" if same_time else ""), tuple(e.event_id for e in pos + negs))
        if pos:
            return FactState("TRUE", "", tuple(e.event_id for e in pos))
        if negs:
            return FactState("FALSE", "RECORDED_ABSENT", tuple(e.event_id for e in negs))
        if hist_only:
            return FactState("UNKNOWN", "HISTORICAL_NOT_CURRENT", tuple(e.event_id for e in evs))
        other = sorted({e.status for e in cur})
        if other:
            return FactState("UNKNOWN", "|".join(other), tuple(e.event_id for e in cur))
        return FactState("UNKNOWN", "NOT_IN_RECORD")

    def hypotheses(self) -> dict:
        out = {}
        for e in self._index.values():
            for x in e:
                if x.kind == "HYPOTHESIS" and x.status == "PRESENT":
                    out.setdefault(x.concept, set()).add(x.hyp_origin)
        return out

    def concepts(self) -> set:
        return set(self._index)

    def fingerprint(self, concepts=None) -> tuple:
        cs = sorted(self._index) if concepts is None else sorted(concepts)
        return tuple((c, self.fact(c).value, self.fact(c).reason) for c in cs)


def ev(pid, eid, concept, status="PRESENT", **kw) -> Event:
    return Event(event_id=eid, patient_id=pid, concept=concept, status=status, **kw)


def hyp(pid, eid, concept, origin, **kw) -> Event:
    return Event(event_id=eid, patient_id=pid, concept=concept, status="PRESENT", kind="HYPOTHESIS", hyp_origin=origin, **kw)


def strip_hypotheses(rec: PatientRecord, keep_origins=()) -> PatientRecord:
    """H0 변형: 가설 사건 제거(keep_origins 에 있는 출처만 유지)."""
    evs = [e for e in rec.events if not (e.kind == "HYPOTHESIS" and e.hyp_origin not in keep_origins)]
    return PatientRecord(rec.patient_id, rec.as_of, tuple(evs))


__all__ = ["Event", "PatientRecord", "FactState", "PatientMixError", "LayerViolation", "ev", "hyp", "strip_hypotheses", "replace"]
